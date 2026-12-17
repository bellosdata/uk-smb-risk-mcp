"""Mocked HTTP tests verifying Companies House, FSA FHRS, and Gazette client compliance."""

import httpx
import pytest
import respx

from uk_smb_risk_mcp.clients import CompaniesHouseClient, FhrsClient, GazetteClient
from uk_smb_risk_mcp.config import Settings


@pytest.mark.asyncio
async def test_fhrs_sends_mandatory_v2_header():
    with respx.mock(base_url="https://api.ratings.food.gov.uk") as mock:
        route = mock.get("/Establishments").mock(
            return_value=httpx.Response(
                200,
                json={"establishments": [{"FHRSID": 101, "BusinessName": "Test Cafe", "RatingValue": "1"}]},
            )
        )
        client = FhrsClient(settings=Settings())
        rows = await client.search_establishments(address="Manchester", rating_key="2")
        await client.aclose()

        assert len(rows) == 1
        assert route.called
        req_headers = route.calls[0].request.headers
        assert req_headers.get("x-api-version") == "2"


@pytest.mark.asyncio
async def test_gazette_never_combines_categorycode_and_noticetype():
    """Verify the critical Gazette OR-logic guard: only ONE filter parameter is ever sent."""
    with respx.mock(base_url="https://www.thegazette.co.uk") as mock:
        route = mock.get("/insolvency/notice/data.json").mock(
            return_value=httpx.Response(
                200,
                json={
                    "entry": [
                        {
                            "id": "https://www.thegazette.co.uk/notice/4812345",
                            "title": "ACME CONSTRUCT LTD",
                            "content": "Company Number: 11223344 Winding-up petition",
                            "published": "2026-12-10T09:00:00Z",
                            "category": {"@term": "Winding-up Petitions"},
                        }
                    ]
                },
            )
        )
        client = GazetteClient(settings=Settings())

        # Case 1: specific notice_type -> ONLY noticetype, NO categorycode
        notices = await client.search_insolvency_notices(notice_type_filter="winding_up_petition")
        assert len(notices) == 1
        assert notices[0].company_number == "11223344"
        params_1 = dict(route.calls[0].request.url.params)
        assert params_1.get("noticetype") == "2450"
        assert "categorycode" not in params_1

        # Case 2: all_corporate -> ONLY categorycode, NO noticetype
        await client.search_insolvency_notices(notice_type_filter="all_corporate")
        params_2 = dict(route.calls[1].request.url.params)
        assert params_2.get("categorycode") == "24"
        assert "noticetype" not in params_2

        await client.aclose()


@pytest.mark.asyncio
async def test_companies_house_uses_basic_auth_and_caches():
    with respx.mock(base_url="https://api.company-information.service.gov.uk") as mock:
        route = mock.get("/company/01234567").mock(
            return_value=httpx.Response(
                200,
                json={"company_number": "01234567", "company_name": "DEMO LTD", "company_status": "active"},
            )
        )
        client = CompaniesHouseClient(settings=Settings(companies_house_api_key="test-key-123"))

        first = await client.get_company_profile("1234567")  # verifies zero-padding
        second = await client.get_company_profile("01234567")  # hits TTL cache
        await client.aclose()

        assert first is not None and first["company_name"] == "DEMO LTD"
        assert second == first
        assert route.call_count == 1
        assert route.calls[0].request.headers.get("authorization", "").startswith("Basic ")
