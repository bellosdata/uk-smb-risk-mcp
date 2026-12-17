"""Serverless £0/mo BigQuery Curated Data Pipeline (Data P1): UK Sanctions (FCDO) + Gazette Insolvency.

Designed for zero-lock-in portability:
- Runs via GitHub Actions (£0/mo) or Cloud Run Jobs (£0 free tier) today
- Can be wrapped in Cloud Workflows or Airflow/Dagster later with zero rewrite
- Uses BigQuery REST API multipart batch LOAD jobs (100% free in BigQuery) + mandatory `datacloud:antigravity` labels
"""

import csv
from datetime import datetime, timezone
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import time
from typing import Any
import uuid

import httpx

from uk_smb_risk_mcp.clients.gazette import CORPORATE_INSOLVENCY_CATEGORY, GazetteClient

PROJECT_ID = os.environ.get("BIGQUERY_PROJECT_ID", "bellosdata-mcp")
LOCATION = "EU"
USER_AGENT = "BellosData-UK-Company-Risk/0.2.0 (+https://bellosdata.co.uk; timi@bellosdata.co.uk)"
FCDO_CSV_URL = "https://sanctionslist.fcdo.gov.uk/docs/UK-Sanctions-List.csv"
SQL_PATH = Path(__file__).resolve().parent.parent / "sql" / "curated" / "01_uk_silver_gold_refresh.sql"


def get_gcp_access_token() -> str:
    env = os.environ.copy()
    env["CLOUDSDK_METRICS_ENVIRONMENT"] = "datacloud.antigravity"
    return subprocess.check_output(
        "gcloud auth print-access-token", shell=True, text=True, env=env
    ).strip()


def extract_fcdo_uk_sanctions(now_iso: str) -> list[dict[str, Any]]:
    print(f"Downloading UK Sanctions List (FCDO) from {FCDO_CSV_URL} ...")
    resp = httpx.get(
        FCDO_CSV_URL,
        headers={"User-Agent": USER_AGENT},
        follow_redirects=True,
        timeout=90.0,
    )
    resp.raise_for_status()
    text = resp.content.decode("utf-8-sig", errors="replace")
    lines = text.splitlines()
    if len(lines) < 3:
        raise RuntimeError("FCDO UK Sanctions CSV unexpectedly empty")

    # Line 0 is 'Report Date: ...'; Line 1 is the actual CSV header row
    reader = csv.DictReader(lines[1:])
    dedup: dict[tuple[str, str], dict[str, Any]] = {}
    for row in reader:
        uid = (row.get("Unique ID") or "").strip()
        parts = [
            (row.get(k) or "").strip()
            for k in ("Name 1", "Name 2", "Name 3", "Name 4", "Name 5", "Name 6")
        ]
        full_name = " ".join(p for p in parts if p).strip()
        if not uid or not full_name:
            continue
        key = (uid, full_name.upper())
        name_type = (row.get("Name type") or "").strip()
        if key in dedup and dedup[key]["name_type"] == "Primary Name":
            continue
        dedup[key] = {
            "unique_id": uid,
            "ofsi_group_id": (row.get("OFSI Group ID") or "").strip(),
            "un_reference_number": (row.get("UN Reference Number") or "").strip(),
            "full_name": full_name,
            "name_type": name_type,
            "designation_type": (row.get("Designation Type") or "").strip(),
            "entity_type": (row.get("Type of entity") or "").strip(),
            "regime_name": (row.get("Regime Name") or "").strip(),
            "sanctions_imposed": (row.get("Sanctions Imposed") or "").strip(),
            "business_reg_numbers": (row.get("Business registration number (s)") or "").strip(),
            "parent_company": (row.get("Parent company") or "").strip(),
            "subsidiaries": (row.get("Subsidiaries") or "").strip(),
            "address_postcode": (row.get("Address Postal Code") or "").strip(),
            "address_country": (row.get("Address Country") or "").strip(),
            "date_designated": (row.get("Date Designated") or "").strip(),
            "last_updated": (row.get("Last Updated") or "").strip(),
            "ingested_at_utc": now_iso,
        }
    rows = list(dedup.values())
    print(f"Extracted {len(rows)} deduplicated UK Sanctions records (from {len(resp.content):,} bytes CSV)")
    return rows


def extract_gazette_insolvency(now_iso: str, max_pages: int = 4) -> list[dict[str, Any]]:
    print(f"Fetching up to {max_pages * 100} UK Gazette corporate insolvency notices (Fair Use throttled)...")
    seen: dict[str, dict[str, Any]] = {}
    with httpx.Client(
        base_url="https://www.thegazette.co.uk",
        headers={"Accept": "application/json", "User-Agent": USER_AGENT},
        timeout=25.0,
        follow_redirects=True,
    ) as client:
        for page in range(1, max_pages + 1):
            r = client.get(
                "/insolvency/notice/data.json",
                params={
                    "categorycode": CORPORATE_INSOLVENCY_CATEGORY,
                    "results-page-size": 100,
                    "results-page": page,
                    "sort-by": "latest-date",
                },
            )
            r.raise_for_status()
            entries = r.json().get("entry", [])
            if isinstance(entries, dict):
                entries = [entries]
            if not entries:
                break
            for e in entries:
                if not isinstance(e, dict):
                    continue
                s = GazetteClient._parse_entry(e)
                d = s.model_dump()
                d["ingested_at_utc"] = now_iso
                seen[s.notice_id] = d
            if page < max_pages:
                time.sleep(2.5)
    rows = list(seen.values())
    print(f"Extracted {len(rows)} deduplicated Gazette corporate insolvency notices")
    return rows


def bq_load_ndjson(
    token: str,
    dataset_id: str,
    table_id: str,
    rows: list[dict[str, Any]],
    schema_fields: list[dict[str, str]],
) -> None:
    """Free batch LOAD job via BigQuery REST multipart upload with datacloud:antigravity label."""
    ndjson_bytes = ("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n").encode("utf-8")
    job_metadata = {
        "configuration": {
            "labels": {"datacloud": "antigravity"},
            "load": {
                "destinationTable": {
                    "projectId": PROJECT_ID,
                    "datasetId": dataset_id,
                    "tableId": table_id,
                },
                "schema": {"fields": schema_fields},
                "sourceFormat": "NEWLINE_DELIMITED_JSON",
                "writeDisposition": "WRITE_TRUNCATE",
                "createDisposition": "CREATE_IF_NEEDED",
            },
        },
        "jobReference": {
            "projectId": PROJECT_ID,
            "location": LOCATION,
            "jobId": f"bellosdata_load_{table_id}_{uuid.uuid4().hex[:10]}",
        },
    }

    boundary = f"bellosdata_{uuid.uuid4().hex}"
    body = (
        f"--{boundary}\r\n"
        "Content-Type: application/json; charset=UTF-8\r\n\r\n"
        f"{json.dumps(job_metadata)}\r\n"
        f"--{boundary}\r\n"
        "Content-Type: application/octet-stream\r\n\r\n"
    ).encode("utf-8") + ndjson_bytes + f"\r\n--{boundary}--\r\n".encode("utf-8")

    url = f"https://bigquery.googleapis.com/upload/bigquery/v2/projects/{PROJECT_ID}/jobs?uploadType=multipart"
    resp = httpx.post(
        url,
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": f"multipart/related; boundary={boundary}",
        },
        content=body,
        timeout=120.0,
    )
    resp.raise_for_status()
    job = resp.json()
    job_id = job["jobReference"]["jobId"]
    _wait_for_bq_job(token, job_id)
    print(f"Loaded {len(rows):,} rows -> {PROJECT_ID}.{dataset_id}.{table_id}")


def bq_run_query(token: str, sql: str) -> dict[str, Any]:
    job_payload = {
        "configuration": {
            "labels": {"datacloud": "antigravity"},
            "query": {
                "query": sql,
                "useLegacySql": False,
            },
        },
        "jobReference": {
            "projectId": PROJECT_ID,
            "location": LOCATION,
            "jobId": f"bellosdata_sql_{uuid.uuid4().hex[:10]}",
        },
    }
    resp = httpx.post(
        f"https://bigquery.googleapis.com/bigquery/v2/projects/{PROJECT_ID}/jobs",
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
        json=job_payload,
        timeout=60.0,
    )
    resp.raise_for_status()
    job_id = resp.json()["jobReference"]["jobId"]
    return _wait_for_bq_job(token, job_id)


def _wait_for_bq_job(token: str, job_id: str) -> dict[str, Any]:
    url = f"https://bigquery.googleapis.com/bigquery/v2/projects/{PROJECT_ID}/jobs/{job_id}?location={LOCATION}"
    for _ in range(90):
        r = httpx.get(url, headers={"Authorization": f"Bearer {token}"}, timeout=30.0)
        r.raise_for_status()
        data = r.json()
        if data.get("status", {}).get("state") == "DONE":
            err = data.get("status", {}).get("errorResult")
            if err:
                raise RuntimeError(f"BigQuery job {job_id} failed: {err}")
            return data
        time.sleep(1.5)
    raise TimeoutError(f"BigQuery job {job_id} timed out")


def main() -> None:
    now_iso = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
    token = get_gcp_access_token()

    sanctions_rows = extract_fcdo_uk_sanctions(now_iso)
    sanctions_schema = [
        {"name": col, "type": "STRING"}
        for col in (
            "unique_id", "ofsi_group_id", "un_reference_number", "full_name",
            "name_type", "designation_type", "entity_type", "regime_name",
            "sanctions_imposed", "business_reg_numbers", "parent_company",
            "subsidiaries", "address_postcode", "address_country",
            "date_designated", "last_updated", "ingested_at_utc",
        )
    ]
    bq_load_ndjson(token, "bellosdata_curated_bronze", "raw_uk_sanctions", sanctions_rows, sanctions_schema)

    gazette_rows = extract_gazette_insolvency(now_iso)
    gazette_schema = [
        {"name": col, "type": "STRING"}
        for col in (
            "notice_id", "notice_type", "title", "published_date",
            "company_number", "url", "ingested_at_utc",
        )
    ]
    bq_load_ndjson(token, "bellosdata_curated_bronze", "raw_uk_gazette_insolvency", gazette_rows, gazette_schema)

    print(f"Running Silver & Gold SQL refresh ({SQL_PATH.name})...")
    sql = SQL_PATH.read_text(encoding="utf-8")
    bq_run_query(token, sql)

    # Verify Gold row counts
    verify_sql = """
    SELECT signal_source, COUNT(*) AS row_count
    FROM `bellosdata-mcp.bellosdata_curated_gold.gold_uk_entity_risk_signals`
    GROUP BY signal_source
    ORDER BY signal_source
    """
    verify_job = bq_run_query(token, verify_sql)
    job_id = verify_job["jobReference"]["jobId"]
    res = httpx.get(
        f"https://bigquery.googleapis.com/bigquery/v2/projects/{PROJECT_ID}/queries/{job_id}?location={LOCATION}",
        headers={"Authorization": f"Bearer {token}"},
        timeout=30.0,
    ).json()
    print("=== GOLD CURATED RISK SIGNALS VERIFIED ===")
    for row in res.get("rows", []):
        vals = [f["v"] for f in row["f"]]
        print(f"  {vals[0]}: {int(vals[1]):,} rows")


if __name__ == "__main__":
    main()
