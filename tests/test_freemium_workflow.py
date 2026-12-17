"""Tests for Agent Plugin manifest, Freemium Soft-Stop gates, OAuth 2.1 PKCE, and install telemetry."""

import base64
import hashlib
import json
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from fastapi.testclient import TestClient

from uk_smb_risk_mcp.config import Settings
from uk_smb_risk_mcp.server import create_asgi_app
from uk_smb_risk_mcp.tiers import CallerContext, TelemetryAndTierStore, check_freemium_gate, current_caller

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def test_plugin_manifest_and_skill_files_valid():
    manifest_path = PROJECT_ROOT / "plugin.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert manifest["schema_version"] == "1.0"
    assert manifest["name"] == "bellosdata-uk-smb-risk"
    assert len(manifest["skills"]) == 2

    for skill in manifest["skills"]:
        skill_file = PROJECT_ROOT / skill["path"]
        assert skill_file.exists(), f"Missing skill file: {skill_file}"
        text = skill_file.read_text(encoding="utf-8")
        assert text.startswith("---"), "SKILL.md must include YAML frontmatter"


def test_freemium_quota_and_pro_feature_soft_stops(tmp_path):
    store = TelemetryAndTierStore(db_path=tmp_path / "telemetry.db")
    settings = Settings(enforce_freemium_gates=True, free_monthly_vet_limit=2)

    token = current_caller.set(CallerContext(user_id="usr_free_1", tier="free", channel="oauth"))
    try:
        # First 2 calls to vet_uk_company allowed
        assert check_freemium_gate(tool_name="vet_uk_company", store=store, settings=settings) is None
        assert check_freemium_gate(tool_name="vet_uk_company", store=store, settings=settings) is None

        # 3rd call hits TIER_LIMIT_REACHED Soft Stop
        soft_stop = check_freemium_gate(tool_name="vet_uk_company", store=store, settings=settings)
        assert soft_stop is not None
        assert soft_stop["error_code"] == "TIER_LIMIT_REACHED"
        assert soft_stop["free_checks_used"] == 2
        assert soft_stop["free_checks_limit"] == 2
        assert "upgrade_url" in soft_stop

        # Pro-only tool returns PRO_FEATURE_REQUIRED Soft Stop
        pro_stop = check_freemium_gate(tool_name="scan_distressed_smbs", store=store, settings=settings)
        assert pro_stop is not None
        assert pro_stop["error_code"] == "PRO_FEATURE_REQUIRED"
        assert "upgrade_url" in pro_stop
    finally:
        current_caller.reset(token)

    # Pro caller bypasses all gates
    pro_token = current_caller.set(CallerContext(user_id="usr_pro_1", tier="pro", channel="oauth"))
    try:
        assert check_freemium_gate(tool_name="scan_distressed_smbs", store=store, settings=settings) is None
        assert check_freemium_gate(tool_name="batch_vet_uk_companies", store=store, settings=settings) is None
    finally:
        current_caller.reset(pro_token)


def test_hosted_oauth_pkce_flow_and_tier_upgrade(tmp_path):
    store = TelemetryAndTierStore(db_path=tmp_path / "oauth.db")
    app = create_asgi_app(tier_store=store)

    verifier = "super-secret-pkce-verifier-string-1234567890"
    challenge = (
        base64.urlsafe_b64encode(hashlib.sha256(verifier.encode("ascii")).digest())
        .rstrip(b"=")
        .decode("ascii")
    )

    with TestClient(app) as client:
        # 1. Discovery metadata exists for Claude / ChatGPT Connectors
        meta = client.get("/.well-known/oauth-authorization-server")
        assert meta.status_code == 200
        assert meta.json()["token_endpoint"].endswith("/oauth/token")

        res_meta = client.get("/.well-known/oauth-protected-resource")
        assert res_meta.status_code == 200
        assert res_meta.json()["resource"].endswith("/mcp")

        # 2. Hosted consent form redirects with single-use authorization code
        auth_resp = client.post(
            "/authorize",
            data={
                "email": "owner@smallbuilder.co.uk",
                "redirect_uri": "https://claude.ai/api/mcp/auth_callback",
                "state": "xyz123",
                "code_challenge": challenge,
                "code_challenge_method": "S256",
                "ref": "tiktok",
            },
            follow_redirects=False,
        )
        assert auth_resp.status_code == 302
        parsed = urlparse(auth_resp.headers["location"])
        qs = parse_qs(parsed.query)
        assert qs["state"] == ["xyz123"]
        code = qs["code"][0]

        # 3. Token exchange verifies PKCE S256 and returns Bearer token
        tok_resp = client.post(
            "/oauth/token",
            data={
                "grant_type": "authorization_code",
                "code": code,
                "redirect_uri": "https://claude.ai/api/mcp/auth_callback",
                "code_verifier": verifier,
            },
        )
        assert tok_resp.status_code == 200
        bearer = tok_resp.json()["access_token"]
        assert bearer.startswith("bd_live_")

        # 4. Token starts on free tier -> calling Pro tool via HTTP MCP returns Soft Stop JSON
        caller = store.resolve_bearer_token(bearer)
        assert caller is not None and caller.tier == "free"

        mcp_resp = client.post(
            "/mcp/",
            json={
                "jsonrpc": "2.0",
                "id": 2,
                "method": "tools/call",
                "params": {"name": "scan_distressed_smbs", "arguments": {"days_back": 7}},
            },
            headers={
                "Accept": "application/json, text/event-stream",
                "Authorization": f"Bearer {bearer}",
            },
        )
        assert mcp_resp.status_code == 200
        raw_text = json.dumps(mcp_resp.json())
        assert "PRO_FEATURE_REQUIRED" in raw_text

        # 5. Upgrading user externally flips entitlement to Pro immediately
        assert store.set_user_tier("owner@smallbuilder.co.uk", "pro") is True
        upgraded_caller = store.resolve_bearer_token(bearer)
        assert upgraded_caller is not None and upgraded_caller.tier == "pro"


def test_social_funnel_skill_download_and_analytics(tmp_path):
    store = TelemetryAndTierStore(db_path=tmp_path / "funnel.db")
    app = create_asgi_app(tier_store=store)

    with TestClient(app) as client:
        landing = client.get("/get-skill?ref=tiktok")
        assert landing.status_code == 200
        assert "Download for Claude" in landing.text
        assert "ref=tiktok" in landing.text

        dl1 = client.get("/download/skill/free?ref=tiktok&client=claude")
        assert dl1.status_code == 200
        assert "uk-supplier-kyb-check" in dl1.text

        dl2 = client.get("/download/skill/free?ref=instagram&client=chatgpt")
        assert dl2.status_code == 200

        dl3 = client.get("/download/skill/free?ref=tiktok&client=gemini")
        assert dl3.status_code == 200

        summary = client.get("/analytics/summary")
        assert summary.status_code == 200
        data = summary.json()
        assert data["total_skill_installs"] == 3
        assert data["installs_by_social_source"] == {"tiktok": 2, "instagram": 1}
        assert data["installs_by_ai_client"] == {"claude": 1, "chatgpt": 1, "gemini": 1}


def test_geo_and_agent_discovery_endpoints(tmp_path):
    store = TelemetryAndTierStore(db_path=tmp_path / "geo.db")
    app = create_asgi_app(tier_store=store)

    with TestClient(app) as client:
        robots = client.get("/robots.txt")
        assert robots.status_code == 200
        assert "OAI-SearchBot" in robots.text
        assert "PerplexityBot" in robots.text
        assert "Claude-SearchBot" in robots.text
        assert "Disallow: /analytics/" in robots.text

        sitemap = client.get("/sitemap.xml")
        assert sitemap.status_code == 200
        assert "<urlset" in sitemap.text
        assert "/llms.txt" in sitemap.text

        llms = client.get("/llms.txt")
        assert llms.status_code == 200
        assert "vet_uk_company" in llms.text
        assert "BellosData Pro" in llms.text

        card = client.get("/.well-known/mcp.json")
        assert card.status_code == 200
        card_data = card.json()
        assert card_data["transport"]["stateless"] is True
        assert len(card_data["capabilities"]["tools"]) == 4

        landing = client.get("/get-skill")
        assert landing.status_code == 200
        assert '"@type":"SoftwareApplication"' in landing.text
        assert '"@type":"FAQPage"' in landing.text
        assert "Upgrade to BellosData Pro" in landing.text
        assert "Copy MCP URL" in landing.text

        # Browser hitting root `/` gets full SaaS landing page; API clients still get JSON
        root_html = client.get("/", headers={"Accept": "text/html,application/xhtml+xml"})
        assert root_html.status_code == 200
        assert "Vet Any UK Company in 5 Seconds Inside Your AI" in root_html.text

        root_json = client.get("/", headers={"Accept": "application/json"})
        assert root_json.status_code == 200
        assert root_json.json()["status"] == "ready"

        assert client.get("/privacy").status_code == 200
        assert client.get("/terms").status_code == 200
