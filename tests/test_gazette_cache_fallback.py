"""Tests for Fair Use Gazette User-Agent and 403 fallback to cached snapshot."""

import httpx
import pytest
import respx

from uk_smb_risk_mcp.clients.gazette import GazetteClient
from uk_smb_risk_mcp.config import Settings
from uk_smb_risk_mcp.models import GazetteNoticeSummary


@pytest.mark.asyncio
@respx.mock
async def test_gazette_falls_back_to_snapshot_on_403():
    respx.get("https://www.thegazette.co.uk/insolvency/notice/data.json").mock(
        return_value=httpx.Response(403, text="Forbidden")
    )
    snapshot = [
        GazetteNoticeSummary(
            notice_id="4999001",
            notice_type="2450 Winding-up Petition",
            title="ACME BUILDERS LTD",
            published_date="2026-12-16",
            company_number="01234567",
            url="https://www.thegazette.co.uk/notice/4999001",
        ),
        GazetteNoticeSummary(
            notice_id="4999002",
            notice_type="2410 Administration",
            title="OTHER CORP PLC",
            published_date="2026-12-15",
            company_number="09999999",
            url="https://www.thegazette.co.uk/notice/4999002",
        ),
    ]
    client = GazetteClient(
        settings=Settings(storage_backend="sqlite"),
        snapshot_loader=lambda: snapshot,
    )
    try:
        matches = await client.search_insolvency_notices(
            text="ACME BUILDERS", notice_type_filter="winding_up_petition"
        )
        assert len(matches) == 1
        assert matches[0].notice_id == "4999001"
        assert matches[0].company_number == "01234567"
    finally:
        await client.aclose()


def test_default_user_agent_meets_gazette_fair_use():
    s = Settings()
    assert "bellosdata.co.uk" in s.user_agent
    assert "@" in s.user_agent
