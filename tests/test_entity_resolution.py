"""Tests for deterministic UK entity resolution & company number extraction."""

from uk_smb_risk_mcp.entity_resolution import (
    extract_uk_company_number,
    normalize_business_name,
    normalize_postcode,
    outward_postcode,
    score_entity_match,
)


def test_postcode_helpers():
    assert normalize_postcode(" m1 1ae ") == "M11AE"
    assert outward_postcode("SW1A 1AA") == "SW1A"
    assert outward_postcode("M1 1AE") == "M1"


def test_business_name_normalization():
    assert normalize_business_name("Acme Builders (UK) Limited") == "ACME BUILDERS"
    assert normalize_business_name("Smith & Sons Ltd.") == "SMITH AND SONS"


def test_entity_match_confidence_levels():
    # Exact full postcode + strong token overlap -> HIGH
    conf, overlap = score_entity_match(
        "Golden Wok Express", "M1 4BT", "GOLDEN WOK EXPRESS LTD", "M14BT"
    )
    assert conf == "HIGH"
    assert overlap == 1.0

    # Same outward postcode + exact normalized name -> MEDIUM
    conf, overlap = score_entity_match(
        "Apex Plumbing", "SW1A 1AA", "APEX PLUMBING LIMITED", "SW1A 2BB"
    )
    assert conf == "MEDIUM"
    assert overlap == 1.0

    # Different postcodes -> UNMATCHED (never hallucinate weak joins)
    conf, _ = score_entity_match("Apex Plumbing", "M1 1AE", "APEX PLUMBING LTD", "E1 6AN")
    assert conf == "UNMATCHED"


def test_extract_uk_company_number():
    assert extract_uk_company_number("Company Number: 12345678 - Winding up") == "12345678"
    assert extract_uk_company_number("Company No. 456789 (In Liquidation)") == "00456789"
    assert extract_uk_company_number("Scottish firm SC654321 notice") == "SC654321"
    assert extract_uk_company_number("No number here") is None
    # Regression: never misclassify High Court case references as Companies House numbers
    assert (
        extract_uk_company_number(
            "In the High Court of Justice CR-2026-LIV-000357 In the matter of ECA TOTAL SERVICES LTD"
        )
        is None
    )
    assert extract_uk_company_number("In the High Court Of Justice No 008368 of 2026") is None
