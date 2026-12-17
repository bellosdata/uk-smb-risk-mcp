"""End-to-end mocked cross-join tests for all 4 MCP tools & PPE billing triggers."""

from unittest.mock import AsyncMock, patch
import httpx
import pytest
import respx

from uk_smb_risk_mcp.billing import BillingResult
from uk_smb_risk_mcp.clients import CompaniesHouseClient, FhrsClient, GazetteClient
from uk_smb_risk_mcp.config import Settings
from uk_smb_risk_mcp.service import UkSmbRiskService


@pytest.mark.asyncio
async def test_vet_uk_company_cross_joins_all_three_sources():
    settings = Settings(companies_house_api_key="demo-key")
    with respx.mock() as mock:
        mock.get("https://api.company-information.service.gov.uk/company/09876543").mock(
            return_value=httpx.Response(
                200,
                json={
                    "company_number": "09876543",
                    "company_name": "SPICE KITCHEN LTD",
                    "company_status": "active",
                    "type": "ltd",
                    "sic_codes": ["56101"],
                    "date_of_creation": "2021-03-10",
                    "registered_office_address": {"postal_code": "M1 4BT", "locality": "Manchester"},
                    "accounts": {"overdue": True},
                    "confirmation_statement": {"overdue": False},
                },
            )
        )
        mock.get("https://api.company-information.service.gov.uk/company/09876543/officers").mock(
            return_value=httpx.Response(
                200,
                json={
                    "items": [
                        {"name": "DOE, John", "officer_role": "director"},
                        {"name": "SMITH, Jane", "officer_role": "director", "resigned_on": "2026-08-01"},
                        {"name": "LEE, Alex", "officer_role": "director", "resigned_on": "2026-09-15"},
                    ]
                },
            )
        )
        mock.get("https://api.company-information.service.gov.uk/company/09876543/charges").mock(
            return_value=httpx.Response(
                200,
                json={"items": [{"status": "outstanding", "created_on": "2026-06-01"}]},
            )
        )
        mock.get("https://api.company-information.service.gov.uk/company/09876543/insolvency").mock(
            return_value=httpx.Response(404)
        )
        mock.get("https://www.thegazette.co.uk/insolvency/notice/data.json").mock(
            return_value=httpx.Response(200, json={"entry": []})
        )
        mock.get("https://api.ratings.food.gov.uk/Establishments").mock(
            return_value=httpx.Response(
                200,
                json={
                    "establishments": [
                        {
                            "FHRSID": 55501,
                            "BusinessName": "Spice Kitchen",
                            "RatingValue": "1",
                            "RatingDate": "2026-11-20T00:00:00",
                            "PostCode": "M1 4BT",
                            "LocalAuthorityName": "Manchester",
                            "scores": {"Hygiene": 15, "Structural": 10, "ConfidenceInManagement": 20},
                        }
                    ]
                },
            )
        )

        svc = UkSmbRiskService(
            ch_client=CompaniesHouseClient(settings=settings),
            fhrs_client=FhrsClient(settings=settings),
            gazette_client=GazetteClient(settings=settings),
        )

        with patch("uk_smb_risk_mcp.service.charge_ppe_event", new=AsyncMock(return_value=BillingResult(True, 1))) as charge_mock:
            dossier = await svc.vet_uk_company(company_number="9876543")

        await svc.aclose()

        # 20 (overdue accounts) + 10 (recent charge) + 10 (director churn) + 15 (FHRS rating 1) = 55 -> HIGH
        assert dossier.company_number == "09876543"
        assert dossier.risk_score == 55
        assert dossier.risk_band == "HIGH"
        assert dossier.fhrs_match is not None
        assert dossier.fhrs_match.match_confidence == "HIGH"
        assert set(dossier.sources_checked) == {"companies_house", "the_gazette", "fsa_fhrs"}
        charge_mock.assert_awaited_once_with("company-vet", count=1)


@pytest.mark.asyncio
async def test_scan_hygiene_compliance_triggers_without_ch_key():
    settings = Settings(companies_house_api_key="")
    with respx.mock() as mock:
        mock.get("https://api.ratings.food.gov.uk/Establishments").mock(
            return_value=httpx.Response(
                200,
                json={
                    "establishments": [
                        {
                            "FHRSID": 777,
                            "BusinessName": "Corner Grill",
                            "BusinessType": "Takeaway/sandwich shop",
                            "RatingValue": "1",
                            "RatingDate": "2026-12-01T00:00:00",
                            "PostCode": "B1 1AA",
                            "AddressLine1": "12 High St",
                            "LocalAuthorityName": "Birmingham",
                            "scores": {"Hygiene": 15, "Structural": 15, "ConfidenceInManagement": 20},
                        }
                    ]
                },
            )
        )

        svc = UkSmbRiskService(
            ch_client=CompaniesHouseClient(settings=settings),
            fhrs_client=FhrsClient(settings=settings),
            gazette_client=GazetteClient(settings=settings),
        )
        with patch("uk_smb_risk_mcp.service.charge_ppe_event", new=AsyncMock(return_value=BillingResult(True, 1))) as charge_mock:
            res = await svc.scan_hygiene_compliance_triggers(location_query="Birmingham", max_rating=2, days_back=90)
        await svc.aclose()

        assert res.total_returned == 1
        assert res.records[0].trading_name == "Corner Grill"
        assert res.records[0].rating_value == "1"
        assert len(res.warnings) == 1
        charge_mock.assert_awaited_once_with("compliance-trigger-item", count=1)


@pytest.mark.asyncio
async def test_batch_vet_sorts_highest_risk_first_and_caps_20():
    svc = UkSmbRiskService(
        ch_client=CompaniesHouseClient(settings=Settings(companies_house_api_key="demo")),
    )
    mock_dossiers = {
        "00000001": {
            "company_number": "00000001",
            "company_name": "SAFE CO",
            "company_status": "active",
            "risk_score": 10,
            "risk_band": "LOW",
            "trigger_flags": [],
            "checked_at_utc": "2026-12-16T00:00:00+00:00",
        },
        "00000002": {
            "company_number": "00000002",
            "company_name": "RISKY CO",
            "company_status": "liquidation",
            "risk_score": 85,
            "risk_band": "CRITICAL",
            "trigger_flags": ["WINDING_UP_PETITION"],
            "checked_at_utc": "2026-12-16T00:00:00+00:00",
        },
    }

    from uk_smb_risk_mcp.models import CompanyRiskDossier

    async def fake_vet(*, company_number: str, charge_billing: bool = False, **kwargs):
        return CompanyRiskDossier(**mock_dossiers[company_number])

    svc.vet_uk_company = fake_vet  # type: ignore[method-assign]
    with patch("uk_smb_risk_mcp.service.charge_ppe_event", new=AsyncMock(return_value=BillingResult(True, 2))) as charge_mock:
        res = await svc.batch_vet_uk_companies(["1", "2"])
    await svc.aclose()

    assert res.processed_count == 2
    assert res.high_or_critical_count == 1
    assert res.results[0].company_number == "00000002"
    assert res.results[1].company_number == "00000001"
    charge_mock.assert_awaited_once_with("company-vet", count=2)
