"""Tests for BellosData v0.2 Brand Assets, Live Hero Preview, and BigQuery Lakehouse Analytics Sink."""

from unittest.mock import AsyncMock

from fastapi.testclient import TestClient

from uk_smb_risk_mcp.analytics import LakehouseAnalyticsSink, detect_device_type
from uk_smb_risk_mcp.config import Settings
from uk_smb_risk_mcp.models import CompanyRiskDossier
from uk_smb_risk_mcp.server import create_asgi_app
from uk_smb_risk_mcp.tiers import TelemetryAndTierStore


class _FakeBqClient:
    def __init__(self) -> None:
        self.rows: list[tuple[str, list[dict]]] = []

    def insert_rows_json(self, table_ref: str, rows: list[dict]):
        self.rows.append((table_ref, rows))
        return []


def test_brand_assets_and_cookieless_lakehouse_tracking(tmp_path):
    fake_bq = _FakeBqClient()
    settings = Settings(enable_bigquery_analytics=True, bigquery_project_id="bellosdata-mcp")
    sink = LakehouseAnalyticsSink(settings=settings, bq_client=fake_bq)
    store = TelemetryAndTierStore(db_path=tmp_path / "ux.db")
    app = create_asgi_app(tier_store=store, settings=settings, analytics=sink)

    with TestClient(app) as client:
        # 1. Brand SVG & JPEG icon assets served cleanly
        assert client.get("/favicon.svg").status_code == 200
        assert client.get("/brand/logo.svg").status_code == 200
        assert client.get("/brand/icon.jpg").status_code == 200

        # 2. Cookieless POST /t beacon logs cleanly to bellosdata_bronze.raw_web_events
        r = client.post(
            "/t",
            json={
                "event_name": "cta_click",
                "path": "/get-skill",
                "source_ref": "tiktok",
                "button_id": "start_pro_trial",
                "experiment_variant": "v2_light_gbp19_livepreview",
            },
            headers={"User-Agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) Mobile"},
        )
        assert r.status_code == 202
        assert len(fake_bq.rows) == 1
        table_ref, rows = fake_bq.rows[0]
        assert table_ref == "bellosdata-mcp.bellosdata_bronze.raw_web_events"
        assert rows[0]["event_name"] == "cta_click"
        assert rows[0]["source_ref"] == "tiktok"
        assert rows[0]["button_id"] == "start_pro_trial"
        assert rows[0]["device_type"] == "mobile"
        assert rows[0]["session_hash"] is not None


def test_wise_style_live_preview_and_daily_rate_limit(tmp_path):
    fake_bq = _FakeBqClient()
    settings = Settings(
        enable_bigquery_analytics=True,
        bigquery_project_id="bellosdata-mcp",
        live_preview_daily_limit=2,
    )
    sink = LakehouseAnalyticsSink(settings=settings, bq_client=fake_bq)
    store = TelemetryAndTierStore(db_path=tmp_path / "preview.db")

    mock_svc = AsyncMock()
    mock_svc.vet_uk_company.return_value = CompanyRiskDossier(
        company_number="13070944",
        company_name="CSB GROUNDWORKS LTD",
        company_status="active",
        outstanding_charges_count=1,
        risk_score=95,
        risk_band="CRITICAL",
        trigger_flags=["WINDING_UP_PETITION", "OVERDUE_ACCOUNTS"],
        checked_at_utc="2026-12-17T12:00:00+00:00",
    )
    mock_svc.aclose.return_value = None

    app = create_asgi_app(service=mock_svc, tier_store=store, settings=settings, analytics=sink)
    with TestClient(app) as client:
        r1 = client.post("/api/preview-check", json={"query": "13070944", "source_ref": "reddit"})
        assert r1.status_code == 200
        body = r1.json()
        assert body["company_name"] == "CSB GROUNDWORKS LTD"
        assert body["risk_score"] == 95
        assert body["risk_band"] == "CRITICAL"
        assert "High Court winding-up petition" in body["plain_reasons"][0]
        assert "DO NOT PAY" in body["plain_verdict"]

        # 2nd preview allowed; 3rd hits 429 daily rate limit cleanly
        assert client.post("/api/preview-check", json={"query": "Tesco"}).status_code == 200
        r3 = client.post("/api/preview-check", json={"query": "Tesco"})
        assert r3.status_code == 429
        assert "instant homepage previews" in r3.json()["detail"]


def test_device_type_classifier():
    assert detect_device_type("Mozilla/5.0 (compatible; OAI-SearchBot/1.0)") == "bot"
    assert detect_device_type("Mozilla/5.0 (iPhone; CPU iPhone OS 18_0) Mobile") == "mobile"
    assert detect_device_type("Mozilla/5.0 (Windows NT 10.0; Win64; x64)") == "desktop"
