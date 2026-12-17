"""Tests for the deterministic 0-100 UK SMB Risk Scoring Engine."""

from uk_smb_risk_mcp.models import FhrsMatchSummary, GazetteNoticeSummary
from uk_smb_risk_mcp.risk_engine import calculate_risk_score


def test_clean_company_scores_low():
    res = calculate_risk_score(company_status="active")
    assert res.risk_score == 0
    assert res.risk_band == "LOW"
    assert res.trigger_flags == []


def test_moderate_overdue_and_charges():
    res = calculate_risk_score(
        company_status="active",
        accounts_overdue=True,
        confirmation_overdue=True,
        outstanding_charges_count=2,
        recent_charges_12m=1,
    )
    assert res.risk_score == 40
    assert res.risk_band == "MODERATE"
    assert set(res.trigger_flags) == {
        "OVERDUE_ACCOUNTS",
        "OVERDUE_CONFIRMATION_STATEMENT",
        "RECENT_CHARGE_REGISTERED",
    }


def test_critical_winding_up_and_severe_hygiene_capped_at_100():
    notice = GazetteNoticeSummary(
        notice_id="4800123",
        notice_type="Winding-up Petitions",
        title="ACME FOOD LTD - Winding-up Petition",
        company_number="01234567",
    )
    fhrs = FhrsMatchSummary(
        business_name="Acme Food",
        rating_value="1",
        match_confidence="HIGH",
    )
    res = calculate_risk_score(
        company_status="liquidation",
        accounts_overdue=True,
        recent_director_resignations_12m=3,
        gazette_notices=[notice],
        fhrs_match=fhrs,
    )
    assert res.risk_score == 100
    assert res.risk_band == "CRITICAL"
    assert "WINDING_UP_PETITION" in res.trigger_flags
    assert "ADVERSE_COMPANY_STATUS" in res.trigger_flags
    assert "LOW_HYGIENE_RATING_SEVERE" in res.trigger_flags
    assert "HIGH_DIRECTOR_CHURN" in res.trigger_flags


def test_unmatched_fhrs_does_not_penalize_score():
    fhrs = FhrsMatchSummary(
        business_name="Unrelated Shop",
        rating_value="0",
        match_confidence="UNMATCHED",
    )
    res = calculate_risk_score(company_status="active", fhrs_match=fhrs)
    assert res.risk_score == 0
    assert res.trigger_flags == []
