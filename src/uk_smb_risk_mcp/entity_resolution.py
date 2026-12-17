"""Deterministic entity resolution between UK trading names, postcodes, and Companies House entities."""

import re
from uk_smb_risk_mcp.models import MatchConfidence

_LEGAL_SUFFIX_RE = re.compile(
    r"\b(LIMITED|LTD|PLC|LLP|LP|INC|CORP|CORPORATION|CO|COMPANY|UK|GROUP|HOLDINGS|TRADING|T/A)\b",
    re.IGNORECASE,
)
_NON_ALNUM_RE = re.compile(r"[^A-Z0-9\s]")
_WHITESPACE_RE = re.compile(r"\s+")
_EXPLICIT_COMPANY_NUMBER_RE = re.compile(
    r"company\s+(?:registration\s+)?(?:number|no\.?)[:\s#]*([A-Z]{0,2}\d{6,8})\b",
    re.IGNORECASE,
)
_PREFIXED_COMPANY_NUMBER_RE = re.compile(
    r"(?<![A-Z0-9-])((?:SC|NI|OC|SO|NC|R0|IP|SP|RS|FC|BR|GE|LP|SL|NL|ES|SF|SE|IC|SI|AC|SA|ZC)\d{6})(?![A-Z0-9-])",
    re.IGNORECASE,
)


def normalize_postcode(postcode: str | None) -> str:
    """Return compact uppercase UK postcode without spaces (e.g., 'M1 1AE' -> 'M11AE')."""
    if not postcode:
        return ""
    return re.sub(r"\s+", "", postcode.strip().upper())


def outward_postcode(postcode: str | None) -> str:
    """Return UK outward postcode prefix (e.g., 'SW1A 1AA' -> 'SW1A', 'M1 1AE' -> 'M1')."""
    compact = normalize_postcode(postcode)
    if len(compact) <= 3:
        return compact
    return compact[:-3]


def normalize_business_name(name: str | None) -> str:
    """Normalize a UK trading or legal name by removing punctuation and legal suffixes."""
    if not name:
        return ""
    upper = name.upper().replace("&", " AND ")
    cleaned = _NON_ALNUM_RE.sub(" ", upper)
    without_suffix = _LEGAL_SUFFIX_RE.sub(" ", cleaned)
    return _WHITESPACE_RE.sub(" ", without_suffix).strip()


def token_overlap_score(name_a: str | None, name_b: str | None) -> float:
    """Compute Jaccard/containment blended token overlap between two normalized business names."""
    norm_a = normalize_business_name(name_a)
    norm_b = normalize_business_name(name_b)
    if not norm_a or not norm_b:
        return 0.0
    if norm_a == norm_b:
        return 1.0

    tokens_a = set(norm_a.split())
    tokens_b = set(norm_b.split())
    if not tokens_a or not tokens_b:
        return 0.0

    intersection = len(tokens_a & tokens_b)
    if intersection == 0:
        return 0.0

    jaccard = intersection / len(tokens_a | tokens_b)
    containment = intersection / min(len(tokens_a), len(tokens_b))
    # Weight containment slightly when trading name is a subset of legal name (e.g., "Kebab King" vs "Kebab King Manchester Ltd")
    return round(0.6 * jaccard + 0.4 * containment, 4)


def score_entity_match(
    name_a: str | None,
    postcode_a: str | None,
    name_b: str | None,
    postcode_b: str | None,
) -> tuple[MatchConfidence, float]:
    """Classify match confidence between two UK business records without hallucinating weak joins.

    Rules:
    - Exact full postcode + token overlap >= 0.60 -> HIGH
    - Exact outward postcode + exact normalized name (overlap == 1.0) -> MEDIUM
    - Exact outward postcode + strong overlap >= 0.75 (and >= 2 shared tokens) -> MEDIUM
    - Otherwise -> UNMATCHED
    """
    overlap = token_overlap_score(name_a, name_b)
    pc_a = normalize_postcode(postcode_a)
    pc_b = normalize_postcode(postcode_b)

    if pc_a and pc_b and pc_a == pc_b and overlap >= 0.60:
        return "HIGH", overlap

    out_a = outward_postcode(postcode_a)
    out_b = outward_postcode(postcode_b)
    if out_a and out_b and out_a == out_b:
        if overlap >= 1.0:
            return "MEDIUM", overlap
        tokens_a = set(normalize_business_name(name_a).split())
        tokens_b = set(normalize_business_name(name_b).split())
        if overlap >= 0.75 and len(tokens_a & tokens_b) >= 2:
            return "MEDIUM", overlap

    return "UNMATCHED", overlap


def extract_uk_company_number(text: str | None) -> str | None:
    """Extract an 8-character zero-padded UK Companies House number from statutory notice text.

    Deliberately avoids false positives from High Court case numbers (e.g., `CR-2026-LIV-000357`
    or `No 008368 of 2026`) by requiring either an explicit `Company Number` label or a valid
    2-letter UK Companies House prefix (e.g., `SC123456`, `NI654321`, `OC301234`).
    """
    if not text:
        return None
    explicit = _EXPLICIT_COMPANY_NUMBER_RE.search(text)
    raw = explicit.group(1) if explicit else None
    if raw is None:
        prefixed = _PREFIXED_COMPANY_NUMBER_RE.search(text)
        raw = prefixed.group(1) if prefixed else None
    if not raw:
        return None

    raw = raw.upper().strip()
    if raw.isdigit():
        return raw.zfill(8)
    prefix = raw[:2]
    digits = raw[2:]
    return f"{prefix}{digits.zfill(6)}"
