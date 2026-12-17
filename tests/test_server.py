"""Tests for FastAPI Apify Standby wrapper, readiness probe, and stateless MCP HTTP endpoint."""

from fastapi.testclient import TestClient
import pytest

from uk_smb_risk_mcp.server import create_asgi_app, create_mcp_server


def test_apify_readiness_probe_and_health():
    app = create_asgi_app()
    with TestClient(app) as client:
        resp = client.get("/", headers={"x-apify-container-server-readiness-probe": "1"})
        assert resp.status_code == 200
        assert resp.json()["status"] == "ready"

        health = client.get("/health")
        assert health.status_code == 200
        assert health.json() == {"status": "ok"}


@pytest.mark.asyncio
async def test_mcp_registers_exact_four_tools():
    mcp = create_mcp_server()
    tools = await mcp.list_tools()
    names = {t.name for t in tools}

    assert names == {
        "vet_uk_company",
        "scan_distressed_smbs",
        "scan_hygiene_compliance_triggers",
        "batch_vet_uk_companies",
    }


def test_stateless_mcp_http_tools_list():
    """Verify live stateless JSON-RPC tools/list over Streamable HTTP at /mcp."""
    app = create_asgi_app()
    with TestClient(app) as client:
        payload = {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/list",
            "params": {},
        }
        resp = client.post(
            "/mcp/",
            json=payload,
            headers={
                "Accept": "application/json, text/event-stream",
                "Content-Type": "application/json",
                "X-Actor-Request-ID": "test-req-42",
            },
        )
        assert resp.status_code == 200, resp.text
        data = resp.json()
        tool_names = {t["name"] for t in data["result"]["tools"]}
        assert tool_names == {
            "vet_uk_company",
            "scan_distressed_smbs",
            "scan_hygiene_compliance_triggers",
            "batch_vet_uk_companies",
        }
