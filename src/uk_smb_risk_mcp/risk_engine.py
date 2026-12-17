"""Deterministic, auditable 0-100 UK SMB Risk & Compliance Scoring Engine."""

from uk_smb_risk_mcp.models import FhrsMatchSummary, GazetteNoticeSummary, RiskBand, RiskScoreBreakdown

ADVERSE_STATUSES = frozenset(
    {
        "liquidation",
        "receivership",
        "administration",
        "voluntary-arrangement",
        "insolvency-proceedings",
        "dissolved",
        "converted-closed",
    }
)


def classify_risk_band(score: int) -> RiskBand:
    if score >= 75:
        return "CRITICAL"
    if score >= 50:
        return "HIGH"
    if score >= 25:
        return "MODERATE"
    return "LOW"


def calculate_risk_score(
    *,
    company_status: str,
    accounts_overdue: bool = False,
    confirmation_overdue: bool = False,
    outstanding_charges_count: int = 0,
    recent_charges_12m: int = 0,
    recent_director_resignations_12m: int = 0,
    has_ch_insolvency_history: bool = False,
    gazette_notices: list[GazetteNoticeSummary] | None = None,
    fhrs_match: FhrsMatchSummary | None = None,
) -> RiskScoreBreakdown:
    """Compute a deterministic, transparent 0-100 risk score and trigger flags."""
    components: dict[str, int] = {}
    flags: list[str] = []

    gazette_notices = gazette_notices or []
    status_norm = (company_status or "").strip().lower()

    # 1. Statutory insolvency notices (The Gazette or CH Insolvency history)
    if gazette_notices:
        has_winding_up = any("winding" in (n.notice_type + " " + n.title).lower() for n in gazette_notices)
        flag = "WINDING_UP_PETITION" if has_winding_up else "INSOLVENCY_NOTICE"
        flags.append(flag)
        components[flag] = 55
    elif has_ch_insolvency_history:
        flags.append("CH_INSOLVENCY_HISTORY")
        components["CH_INSOLVENCY_HISTORY"] = 55

    # 2. Adverse Companies House status
    if status_norm in ADVERSE_STATUSES:
        flags.append("ADVERSE_COMPANY_STATUS")
        components["ADVERSE_COMPANY_STATUS"] = 50

    # 3. Overdue statutory filings
    if accounts_overdue:
        flags.append("OVERDUE_ACCOUNTS")
        components["OVERDUE_ACCOUNTS"] = 20

    if confirmation_overdue:
        flags.append("OVERDUE_CONFIRMATION_STATEMENT")
        components["OVERDUE_CONFIRMATION_STATEMENT"] = 10

    # 4. Registered charges / debentures
    if outstanding_charges_count > 0:
        flag = "RECENT_CHARGE_REGISTERED" if recent_charges_12m > 0 else "ACTIVE_CHARGES"
        flags.append(flag)
        components[flag] = 10

    # 5. Director churn
    if recent_director_resignations_12m >= 2:
        flags.append("HIGH_DIRECTOR_CHURN")
        components["HIGH_DIRECTOR_CHURN"] = 10

    # 6. FSA Food Hygiene low rating (only when matched with HIGH or MEDIUM confidence)
    if fhrs_match is not None and fhrs_match.match_confidence in {"HIGH", "MEDIUM"}:
        rating_str = str(fhrs_match.rating_value).strip()
        if rating_str in {"0", "1"} or rating_str.lower() == "improvement required":
            flags.append("LOW_HYGIENE_RATING_SEVERE")
            components["LOW_HYGIENE_RATING_SEVERE"] = 15
        elif rating_str == "2":
            flags.append("LOW_HYGIENE_RATING")
            components["LOW_HYGIENE_RATING"] = 8

    total_score = min(100, sum(components.values()))
    return RiskScoreBreakdown(
        risk_score=total_score,
        risk_band=classify_risk_band(total_score),
        trigger_flags=flags,
        score_components=components,
    )
