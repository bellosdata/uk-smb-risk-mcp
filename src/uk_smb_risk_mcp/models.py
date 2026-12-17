"""Compact, low-token Pydantic schemas designed for LLM consumption."""

from typing import Literal
from pydantic import BaseModel, Field

RiskBand = Literal["LOW", "MODERATE", "HIGH", "CRITICAL"]
MatchConfidence = Literal["HIGH", "MEDIUM", "UNMATCHED"]
NoticeTypeFilter = Literal[
    "winding_up_petition",
    "administration",
    "liquidation",
    "all_corporate",
]


class GazetteNoticeSummary(BaseModel):
    notice_id: str
    notice_type: str
    title: str
    published_date: str | None = None
    company_number: str | None = None
    url: str | None = None


class FhrsMatchSummary(BaseModel):
    fhrs_id: int | None = None
    business_name: str
    rating_value: str
    rating_date: str | None = None
    postcode: str | None = None
    local_authority: str | None = None
    hygiene_score: int | None = None
    structural_score: int | None = None
    confidence_in_management_score: int | None = None
    match_confidence: MatchConfidence


class RiskScoreBreakdown(BaseModel):
    risk_score: int = Field(ge=0, le=100)
    risk_band: RiskBand
    trigger_flags: list[str] = Field(default_factory=list)
    score_components: dict[str, int] = Field(default_factory=dict)


class CompanyRiskDossier(BaseModel):
    """Primary low-token (~250-350 token) risk & compliance dossier for one UK business."""

    company_number: str
    company_name: str
    company_status: str
    company_type: str | None = None
    sic_codes: list[str] = Field(default_factory=list)
    postcode: str | None = None
    registered_locality: str | None = None
    incorporated_on: str | None = None

    risk_score: int = Field(ge=0, le=100)
    risk_band: RiskBand
    trigger_flags: list[str] = Field(default_factory=list)
    score_components: dict[str, int] = Field(default_factory=dict)

    accounts_overdue: bool = False
    confirmation_overdue: bool = False
    outstanding_charges_count: int = 0
    recent_charges_12m: int = 0
    active_directors_count: int = 0
    recent_director_resignations_12m: int = 0
    has_ch_insolvency_history: bool = False

    gazette_insolvency_notices: list[GazetteNoticeSummary] = Field(default_factory=list)
    fhrs_match: FhrsMatchSummary | None = None

    checked_at_utc: str
    sources_checked: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


class DistressedSmbRecord(BaseModel):
    """Enriched record returned by scan_distressed_smbs."""

    notice_id: str
    notice_type: str
    published_date: str | None = None
    notice_title: str
    notice_url: str | None = None
    company_number: str | None = None
    company_name: str | None = None
    company_status: str | None = None
    sic_codes: list[str] = Field(default_factory=list)
    postcode: str | None = None
    outstanding_charges_count: int | None = None
    accounts_overdue: bool | None = None
    active_directors: list[str] = Field(default_factory=list)


class DistressedScanResponse(BaseModel):
    query_days_back: int
    notice_type_filter: NoticeTypeFilter
    total_returned: int
    records: list[DistressedSmbRecord] = Field(default_factory=list)
    checked_at_utc: str
    warnings: list[str] = Field(default_factory=list)


class HygieneTriggerRecord(BaseModel):
    """Enriched record returned by scan_hygiene_compliance_triggers."""

    fhrs_id: int | None = None
    trading_name: str
    business_type: str | None = None
    rating_value: str
    rating_date: str | None = None
    postcode: str | None = None
    address_line: str | None = None
    local_authority: str | None = None
    hygiene_score: int | None = None
    structural_score: int | None = None
    confidence_in_management_score: int | None = None

    match_confidence: MatchConfidence = "UNMATCHED"
    company_number: str | None = None
    legal_company_name: str | None = None
    company_status: str | None = None
    accounts_overdue: bool | None = None
    active_directors: list[str] = Field(default_factory=list)


class HygieneTriggerScanResponse(BaseModel):
    location_query: str
    max_rating: int
    days_back: int
    total_returned: int
    records: list[HygieneTriggerRecord] = Field(default_factory=list)
    checked_at_utc: str
    warnings: list[str] = Field(default_factory=list)


class BatchVetItem(BaseModel):
    company_number: str
    company_name: str | None = None
    company_status: str | None = None
    risk_score: int | None = None
    risk_band: RiskBand | None = None
    trigger_flags: list[str] = Field(default_factory=list)
    error: str | None = None


class BatchVetResponse(BaseModel):
    requested_count: int
    processed_count: int
    high_or_critical_count: int
    results: list[BatchVetItem] = Field(default_factory=list)
    checked_at_utc: str
    warnings: list[str] = Field(default_factory=list)
