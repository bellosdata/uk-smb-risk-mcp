"""Nightly Fair-Use-compliant sync of UK Corporate Insolvency notices from The Gazette into Firestore.

Follows https://www.thegazette.co.uk/fair-use-policy:
- Runs off-peak at 02:00 UTC (inside 9pm-7am UK window)
- Sends identifiable User-Agent with website URL & contact email
- Throttles to <= 1 request every 2.5 seconds (well below 5 req / 10s limit)
- Stores compact snapshot in Firestore `gazette_cache/latest_corporate_insolvency` (1 write/night, £0/mo Free Tier)
"""

from datetime import datetime, timezone
import json
import os
import subprocess
import sys
import time
from typing import Any

import httpx

from uk_smb_risk_mcp.clients.gazette import (
    CORPORATE_INSOLVENCY_CATEGORY,
    GAZETTE_FIRESTORE_COLLECTION,
    GAZETTE_FIRESTORE_DOC,
    GazetteClient,
)

USER_AGENT = "BellosData-UK-Company-Risk/0.2.0 (+https://bellosdata.co.uk; timi@bellosdata.co.uk)"
PROJECT_ID = os.environ.get("FIRESTORE_PROJECT_ID", "bellosdata-mcp")
MAX_PAGES = int(os.environ.get("GAZETTE_SYNC_PAGES", "4"))
PAGE_SIZE = 100


def fetch_latest_corporate_notices(max_pages: int = MAX_PAGES) -> list[dict[str, Any]]:
    seen: dict[str, dict[str, Any]] = {}
    with httpx.Client(
        base_url="https://www.thegazette.co.uk",
        headers={"Accept": "application/json", "User-Agent": USER_AGENT},
        timeout=25.0,
        follow_redirects=True,
    ) as client:
        for page in range(1, max_pages + 1):
            resp = client.get(
                "/insolvency/notice/data.json",
                params={
                    "categorycode": CORPORATE_INSOLVENCY_CATEGORY,
                    "results-page-size": PAGE_SIZE,
                    "results-page": page,
                    "sort-by": "latest-date",
                },
            )
            resp.raise_for_status()
            entries = resp.json().get("entry", [])
            if isinstance(entries, dict):
                entries = [entries]
            if not entries:
                break
            for entry in entries:
                if not isinstance(entry, dict):
                    continue
                summary = GazetteClient._parse_entry(entry)
                seen[summary.notice_id] = summary.model_dump()
            if page < max_pages:
                time.sleep(2.5)  # Strict Fair Use rate limit (<= 5 req / 10s)

    # Sort newest first
    notices = sorted(seen.values(), key=lambda x: x.get("published_date") or "", reverse=True)
    return notices


def _to_firestore_value(val: Any) -> dict[str, Any]:
    if val is None:
        return {"nullValue": None}
    if isinstance(val, bool):
        return {"booleanValue": val}
    if isinstance(val, int):
        return {"integerValue": str(val)}
    if isinstance(val, float):
        return {"doubleValue": val}
    if isinstance(val, str):
        return {"stringValue": val}
    if isinstance(val, list):
        return {"arrayValue": {"values": [_to_firestore_value(v) for v in val]}}
    if isinstance(val, dict):
        return {"mapValue": {"fields": {k: _to_firestore_value(v) for k, v in val.items()}}}
    return {"stringValue": str(val)}


def write_to_firestore(notices: list[dict[str, Any]], project_id: str = PROJECT_ID) -> None:
    payload = {
        "updated_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
        "source": "https://www.thegazette.co.uk/insolvency/notice/data.json",
        "licence": "Open Government Licence v3.0",
        "count": len(notices),
        "notices": notices,
    }

    # Try official google-cloud-firestore ADC first (Cloud Run / GitHub Actions with GCP auth)
    try:
        from google.cloud import firestore

        db = firestore.Client(project=project_id)
        db.collection(GAZETTE_FIRESTORE_COLLECTION).document(GAZETTE_FIRESTORE_DOC).set(payload)
        print(f"Wrote {len(notices)} notices via Firestore SDK -> {project_id}/{GAZETTE_FIRESTORE_COLLECTION}/{GAZETTE_FIRESTORE_DOC}")
        return
    except Exception as sdk_err:
        print(f"Firestore SDK ADC unavailable ({sdk_err}); falling back to gcloud access token REST API...")

    # Fallback: Firestore REST API via active gcloud user token
    env = os.environ.copy()
    env["CLOUDSDK_METRICS_ENVIRONMENT"] = "datacloud.antigravity"
    token = subprocess.check_output(
        "gcloud auth print-access-token", shell=True, text=True, env=env
    ).strip()
    url = (
        f"https://firestore.googleapis.com/v1/projects/{project_id}/databases/(default)/documents/"
        f"{GAZETTE_FIRESTORE_COLLECTION}/{GAZETTE_FIRESTORE_DOC}"
    )
    doc = {"fields": {k: _to_firestore_value(v) for k, v in payload.items()}}
    r = httpx.patch(
        url,
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
        content=json.dumps(doc),
        timeout=30.0,
    )
    r.raise_for_status()
    print(f"Wrote {len(notices)} notices via Firestore REST API -> {project_id}/{GAZETTE_FIRESTORE_COLLECTION}/{GAZETTE_FIRESTORE_DOC}")


def main() -> None:
    notices = fetch_latest_corporate_notices()
    if not notices:
        sys.exit("No Gazette corporate insolvency notices fetched.")
    write_to_firestore(notices)


if __name__ == "__main__":
    main()
