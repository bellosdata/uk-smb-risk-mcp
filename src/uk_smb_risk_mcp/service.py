"""Core orchestration service for all 4 UK SMB Risk & Compliance MCP tools."""

import asyncio
from datetime import date, datetime, timedelta, timezone
import logging
from typing import Any

from uk_smb_risk_mcp.billing import charge_ppe_event
from uk_smb_risk_mcp.clients import CompaniesHouseClient, FhrsClient, GazetteClient
from uk_smb_risk_mcp.clients.companies_house import CompaniesHouseError
from uk_smb_risk_mcp.entity_resolution import normalize_postcode, score_entity_match
from uk_smb_risk_mcp.models import (
    BatchVetItem,
    BatchVetResponse,
    CompanyRiskDossier,
    DistressedScanResponse,
    DistressedSmbRecord,
    FhrsMatchSummary,
    GazetteNoticeSummary,
    HygieneTriggerRecord,
    HygieneTriggerScanResponse,
    NoticeTypeFilter,
)
from uk_smb_risk_mcp.risk_engine import calculate_risk_score

logger = logging.getLogger(__name__)

# UK SIC prefixes typically associated with food/hospitality/care where FHRS applies
_FOOD_HOSPITALITY_SIC_PREFIXES = ("56", "55", "10", "11", "47", "87", "88")


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _parse_iso_date(raw: str | None) -> date | None:
    if not raw:
        return None
    try:
        return date.fromisoformat(str(raw)[:10])
    except ValueError:
        return None


def _count_recent_resignations(officers: list[dict[str, Any]], cutoff: date) -> tuple[int, int]:
    active_directors = 0
    recent_resignations = 0
    for officer in officers:
        role = str(officer.get("officer_role", "")).lower()
        resigned_on = _parse_iso_date(officer.get("resigned_on"))
        if resigned_on is None:
            if "director" in role or "member" in role:
                active_directors += 1
        elif resigned_on >= cutoff:
            if "director" in role or "member" in role:
                recent_resignations += 1
    return active_directors, recent_resignations


def _count_charges(charges_payload: dict[str, Any], cutoff: date) -> tuple[int, int]:
    items = charges_payload.get("items", [])
    outstanding = 0
    recent_12m = 0
    for item in items:
        status = str(item.get("status", "")).lower()
        if status in {"outstanding", "part-satisfied"}:
            outstanding += 1
            created_on = _parse_iso_date(item.get("created_on") or item.get("delivered_on"))
            if created_on and created_on >= cutoff:
                recent_12m += 1
    return outstanding, recent_12m


def _active_director_names(officers: list[dict[str, Any]], max_names: int = 5) -> list[str]:
    names: list[str] = []
    for officer in officers:
        if officer.get("resigned_on"):
            continue
        role = str(officer.get("officer_role", "")).lower()
        if "director" in role or "member" in role:
            name = str(officer.get("name", "")).strip()
            if name:
                names.append(name)
        if len(names) >= max_names:
            break
    return names


def _parse_int(value: Any) -> int | None:
    try:
        return int(value) if value is not None else None
    except (TypeError, ValueError):
        return None


def _select_best_fhrs_match(
    company_name: str,
    postcode: str | None,
    establishments: list[dict[str, Any]],
) -> FhrsMatchSummary | None:
    best: tuple[int, float, dict[str, Any], str] | None = None
    rank_map = {"HIGH": 2, "MEDIUM": 1, "UNMATCHED": 0}

    for est in establishments:
        est_name = str(est.get("BusinessName", "")).strip()
        est_pc = est.get("PostCode")
        confidence, overlap = score_entity_match(company_name, postcode, est_name, est_pc)
        if confidence == "UNMATCHED":
            continue
        candidate = (rank_map[confidence], overlap, est, confidence)
        if best is None or (candidate[0], candidate[1]) > (best[0], best[1]):
            best = candidate

    if best is None:
        return None

    _, _, est, confidence = best
    scores = est.get("scores") or {}
    return FhrsMatchSummary(
        fhrs_id=_parse_int(est.get("FHRSID")),
        business_name=str(est.get("BusinessName", "")).strip(),
        rating_value=str(est.get("RatingValue", "")).strip(),
        rating_date=str(est.get("RatingDate", ""))[:10] or None,
        postcode=est.get("PostCode"),
        local_authority=est.get("LocalAuthorityName"),
        hygiene_score=_parse_int(scores.get("Hygiene")),
        structural_score=_parse_int(scores.get("Structural")),
        confidence_in_management_score=_parse_int(scores.get("ConfidenceInManagement")),
        match_confidence=confidence,  # type: ignore[arg-type]
    )


class UkSmbRiskService:
    """High-level orchestration layer cross-joining UK Companies House, The Gazette, and FSA FHRS."""

    def __init__(
        self,
        ch_client: CompaniesHouseClient | None = None,
        fhrs_client: FhrsClient | None = None,
        gazette_client: GazetteClient | None = None,
    ) -> None:
        self.ch = ch_client or CompaniesHouseClient()
        self.fhrs = fhrs_client or FhrsClient()
        self.gazette = gazette_client or GazetteClient()

    async def aclose(self) -> None:
        await asyncio.gather(
            self.ch.aclose(),
            self.fhrs.aclose(),
            self.gazette.aclose(),
            return_exceptions=True,
        )

    async def vet_uk_company(
        self,
        *,
        company_number: str | None = None,
        company_name: str | None = None,
        postcode: str | None = None,
        charge_billing: bool = True,
    ) -> CompanyRiskDossier:
        """Tool 1: Full deterministic KYB, insolvency, and hygiene risk dossier for one UK business."""
        if not company_number and not company_name:
            raise ValueError("Provide either `company_number` or `company_name`.")

        warnings: list[str] = []
        sources_checked: list[str] = []

        resolved_number = company_number.strip().upper() if company_number else None
        if resolved_number and resolved_number.isdigit():
            resolved_number = resolved_number.zfill(8)

        # Resolve company number from name + optional postcode if needed
        if not resolved_number and company_name:
            search_results = await self.ch.search_companies(company_name, items_per_page=8)
            if not search_results:
                raise LookupError(f"No UK Companies House record found for '{company_name}'.")
            resolved_number = self._pick_best_ch_candidate(company_name, postcode, search_results)

        assert resolved_number is not None
        profile = await self.ch.get_company_profile(resolved_number)
        if not profile:
            raise LookupError(f"UK company number '{resolved_number}' not found on Companies House.")

        sources_checked.append("companies_house")
        official_name = str(profile.get("company_name", "")).strip()
        reg_address = profile.get("registered_office_address") or {}
        official_postcode = reg_address.get("postal_code") or postcode
        sic_codes = [str(s) for s in (profile.get("sic_codes") or [])]

        # Concurrent enrichment across CH sub-endpoints, Gazette, and FHRS
        should_check_fhrs = bool(official_postcode) or any(
            s.startswith(_FOOD_HOSPITALITY_SIC_PREFIXES) for s in sic_codes
        )

        async def _safe_fhrs() -> list[dict[str, Any]]:
            if not should_check_fhrs:
                return []
            return await self.fhrs.search_establishments(
                name=official_name,
                address=official_postcode,
                page_size=15,
            )

        results = await asyncio.gather(
            self.ch.get_officers(resolved_number),
            self.ch.get_charges(resolved_number),
            self.ch.get_insolvency(resolved_number),
            self.gazette.search_insolvency_notices(
                text=resolved_number,
                notice_type_filter="all_corporate",
                page_size=5,
            ),
            _safe_fhrs(),
            return_exceptions=True,
        )

        officers: list[dict[str, Any]] = []
        if isinstance(results[0], Exception):
            warnings.append(f"officers_unavailable: {results[0]}")
        else:
            officers = results[0]

        charges_payload: dict[str, Any] = {"items": []}
        if isinstance(results[1], Exception):
            warnings.append(f"charges_unavailable: {results[1]}")
        else:
            charges_payload = results[1]

        insolvency_payload: dict[str, Any] | None = None
        if isinstance(results[2], Exception):
            warnings.append(f"ch_insolvency_unavailable: {results[2]}")
        else:
            insolvency_payload = results[2]

        gazette_notices: list[GazetteNoticeSummary] = []
        if isinstance(results[3], Exception):
            warnings.append(f"gazette_unavailable: {results[3]}")
        else:
            sources_checked.append("the_gazette")
            gazette_notices = results[3][:3]

        fhrs_match: FhrsMatchSummary | None = None
        if isinstance(results[4], Exception):
            warnings.append(f"fhrs_unavailable: {results[4]}")
        elif should_check_fhrs:
            sources_checked.append("fsa_fhrs")
            fhrs_match = _select_best_fhrs_match(official_name, official_postcode, results[4])

        cutoff_12m = date.today() - timedelta(days=365)
        active_directors, recent_resignations = _count_recent_resignations(officers, cutoff_12m)
        outstanding_charges, recent_charges = _count_charges(charges_payload, cutoff_12m)

        accounts_info = profile.get("accounts") or {}
        confirmation_info = profile.get("confirmation_statement") or {}
        accounts_overdue = bool(accounts_info.get("overdue", False))
        confirmation_overdue = bool(confirmation_info.get("overdue", False))
        has_ch_insolvency = bool(
            profile.get("has_insolvency_history")
            or (insolvency_payload and insolvency_payload.get("cases"))
        )

        company_status = str(profile.get("company_status", "unknown"))
        breakdown = calculate_risk_score(
            company_status=company_status,
            accounts_overdue=accounts_overdue,
            confirmation_overdue=confirmation_overdue,
            outstanding_charges_count=outstanding_charges,
            recent_charges_12m=recent_charges,
            recent_director_resignations_12m=recent_resignations,
            has_ch_insolvency_history=has_ch_insolvency,
            gazette_notices=gazette_notices,
            fhrs_match=fhrs_match,
        )

        if charge_billing:
            await charge_ppe_event("company-vet", count=1)

        return CompanyRiskDossier(
            company_number=resolved_number,
            company_name=official_name,
            company_status=company_status,
            company_type=profile.get("type"),
            sic_codes=sic_codes,
            postcode=official_postcode,
            registered_locality=reg_address.get("locality"),
            incorporated_on=profile.get("date_of_creation"),
            risk_score=breakdown.risk_score,
            risk_band=breakdown.risk_band,
            trigger_flags=breakdown.trigger_flags,
            score_components=breakdown.score_components,
            accounts_overdue=accounts_overdue,
            confirmation_overdue=confirmation_overdue,
            outstanding_charges_count=outstanding_charges,
            recent_charges_12m=recent_charges,
            active_directors_count=active_directors,
            recent_director_resignations_12m=recent_resignations,
            has_ch_insolvency_history=has_ch_insolvency,
            gazette_insolvency_notices=gazette_notices,
            fhrs_match=fhrs_match,
            checked_at_utc=_utc_now_iso(),
            sources_checked=sources_checked,
            warnings=warnings,
        )

    async def scan_distressed_smbs(
        self,
        *,
        days_back: int = 14,
        notice_type: NoticeTypeFilter = "all_corporate",
        sic_prefix: str | None = None,
        postcode_prefix: str | None = None,
        limit: int = 25,
    ) -> DistressedScanResponse:
        """Tool 2: Scan recent Gazette insolvency notices enriched with Companies House firmographics."""
        clamped_days = min(max(1, days_back), 90)
        clamped_limit = min(max(1, limit), 50)
        warnings: list[str] = []

        # Over-fetch slightly when filtering by SIC or postcode
        fetch_size = min(100, clamped_limit * 3) if (sic_prefix or postcode_prefix) else clamped_limit
        notices = await self.gazette.search_insolvency_notices(
            notice_type_filter=notice_type,
            days_back=clamped_days,
            page_size=fetch_size,
        )

        ch_enabled = self.ch.is_configured
        if not ch_enabled:
            warnings.append(
                "COMPANIES_HOUSE_API_KEY not set; returning Gazette insolvency notices without Companies House enrichment."
            )

        sem = asyncio.Semaphore(5)

        async def _enrich_notice(notice: GazetteNoticeSummary) -> DistressedSmbRecord:
            rec = DistressedSmbRecord(
                notice_id=notice.notice_id,
                notice_type=notice.notice_type,
                published_date=notice.published_date,
                notice_title=notice.title,
                notice_url=notice.url,
                company_number=notice.company_number,
            )
            if not ch_enabled:
                return rec

            target_number = notice.company_number
            async with sem:
                # Fallback: if truncated Gazette snippet omitted the company number, resolve exact title on CH
                if not target_number and notice.title and notice.title != "Untitled Insolvency Notice":
                    try:
                        candidates = await self.ch.search_companies(notice.title, items_per_page=3)
                        for cand in candidates:
                            if (
                                cand.get("company_number")
                                and str(cand.get("title", "")).strip().upper() == notice.title.strip().upper()
                            ):
                                target_number = str(cand["company_number"]).strip().upper()
                                rec.company_number = target_number
                                break
                    except CompaniesHouseError:
                        return rec

                if not target_number:
                    return rec

                try:
                    profile, officers, charges = await asyncio.gather(
                        self.ch.get_company_profile(target_number),
                        self.ch.get_officers(target_number),
                        self.ch.get_charges(target_number),
                    )
                except CompaniesHouseError as exc:
                    warnings.append(f"ch_enrichment_failed({target_number}): {exc}")
                    return rec

            if profile:
                reg_addr = profile.get("registered_office_address") or {}
                rec.company_name = profile.get("company_name")
                rec.company_status = profile.get("company_status")
                rec.sic_codes = [str(s) for s in (profile.get("sic_codes") or [])]
                rec.postcode = reg_addr.get("postal_code")
                rec.accounts_overdue = bool((profile.get("accounts") or {}).get("overdue", False))
                outstanding, _ = _count_charges(charges, date.today() - timedelta(days=365))
                rec.outstanding_charges_count = outstanding
                rec.active_directors = _active_director_names(officers, max_names=4)
            return rec

        enriched = await asyncio.gather(*(_enrich_notice(n) for n in notices))

        filtered: list[DistressedSmbRecord] = []
        norm_pc_prefix = normalize_postcode(postcode_prefix) if postcode_prefix else ""
        clean_sic = sic_prefix.strip() if sic_prefix else ""

        for rec in enriched:
            if clean_sic and not any(code.startswith(clean_sic) for code in rec.sic_codes):
                continue
            if norm_pc_prefix and not normalize_postcode(rec.postcode).startswith(norm_pc_prefix):
                continue
            filtered.append(rec)
            if len(filtered) >= clamped_limit:
                break

        if filtered:
            await charge_ppe_event("distress-scan-item", count=len(filtered))

        return DistressedScanResponse(
            query_days_back=clamped_days,
            notice_type_filter=notice_type,
            total_returned=len(filtered),
            records=filtered,
            checked_at_utc=_utc_now_iso(),
            warnings=warnings[:5],
        )

    async def scan_hygiene_compliance_triggers(
        self,
        *,
        location_query: str,
        max_rating: int = 2,
        days_back: int = 60,
        enrich_companies_house: bool = True,
        limit: int = 25,
    ) -> HygieneTriggerScanResponse:
        """Tool 3: Find UK food/hospitality/care venues with recent low hygiene scores (0-2) + parent company info."""
        if not location_query.strip():
            raise ValueError("`location_query` (postcode, town, or local authority) is required.")

        clamped_rating = min(max(0, max_rating), 4)
        clamped_days = min(max(1, days_back), 365)
        clamped_limit = min(max(1, limit), 50)
        warnings: list[str] = []

        establishments = await self.fhrs.search_establishments(
            address=location_query.strip(),
            rating_key=str(clamped_rating),
            rating_operator_key="LessThanOrEqual",
            sort_option_key="rating",
            page_size=min(200, clamped_limit * 4),
        )

        cutoff = date.today() - timedelta(days=clamped_days)
        candidates: list[dict[str, Any]] = []
        for est in establishments:
            rating_raw = str(est.get("RatingValue", "")).strip()
            rating_num = _parse_int(rating_raw)
            if rating_num is None or rating_num > clamped_rating:
                continue
            rating_dt = _parse_iso_date(est.get("RatingDate"))
            if rating_dt and rating_dt < cutoff:
                continue
            candidates.append(est)
            if len(candidates) >= clamped_limit:
                break

        ch_enabled = enrich_companies_house and self.ch.is_configured
        if enrich_companies_house and not self.ch.is_configured:
            warnings.append(
                "COMPANIES_HOUSE_API_KEY not set; returning FSA FHRS records without Companies House matching."
            )

        sem = asyncio.Semaphore(5)

        async def _build_trigger_record(est: dict[str, Any]) -> HygieneTriggerRecord:
            scores = est.get("scores") or {}
            trading_name = str(est.get("BusinessName", "")).strip()
            est_postcode = est.get("PostCode")
            addr_parts = [
                est.get("AddressLine1"),
                est.get("AddressLine2"),
                est.get("AddressLine3"),
            ]
            address_line = ", ".join(str(p).strip() for p in addr_parts if p and str(p).strip()) or None

            record = HygieneTriggerRecord(
                fhrs_id=_parse_int(est.get("FHRSID")),
                trading_name=trading_name,
                business_type=est.get("BusinessType"),
                rating_value=str(est.get("RatingValue", "")).strip(),
                rating_date=str(est.get("RatingDate", ""))[:10] or None,
                postcode=est_postcode,
                address_line=address_line,
                local_authority=est.get("LocalAuthorityName"),
                hygiene_score=_parse_int(scores.get("Hygiene")),
                structural_score=_parse_int(scores.get("Structural")),
                confidence_in_management_score=_parse_int(scores.get("ConfidenceInManagement")),
            )

            if not ch_enabled or not trading_name:
                return record

            async with sem:
                try:
                    search_items = await self.ch.search_companies(trading_name, items_per_page=5)
                except CompaniesHouseError as exc:
                    warnings.append(f"ch_search_failed({trading_name}): {exc}")
                    return record

                best_match: tuple[int, float, dict[str, Any], str] | None = None
                rank_map = {"HIGH": 2, "MEDIUM": 1, "UNMATCHED": 0}
                for item in search_items:
                    cand_name = str(item.get("title", "")).strip()
                    cand_pc = (item.get("address") or {}).get("postal_code")
                    conf, overlap = score_entity_match(trading_name, est_postcode, cand_name, cand_pc)
                    if conf == "UNMATCHED":
                        continue
                    tup = (rank_map[conf], overlap, item, conf)
                    if best_match is None or (tup[0], tup[1]) > (best_match[0], best_match[1]):
                        best_match = tup

                if best_match is None:
                    return record

                _, _, matched_item, confidence = best_match
                company_num = str(matched_item.get("company_number", "")).strip()
                record.match_confidence = confidence  # type: ignore[assignment]
                record.company_number = company_num
                record.legal_company_name = matched_item.get("title")
                record.company_status = matched_item.get("company_status")

                if company_num:
                    try:
                        profile, officers = await asyncio.gather(
                            self.ch.get_company_profile(company_num),
                            self.ch.get_officers(company_num),
                        )
                        if profile:
                            record.accounts_overdue = bool(
                                (profile.get("accounts") or {}).get("overdue", False)
                            )
                        record.active_directors = _active_director_names(officers, max_names=3)
                    except CompaniesHouseError:
                        pass

            return record

        records = await asyncio.gather(*(_build_trigger_record(e) for e in candidates))

        if records:
            await charge_ppe_event("compliance-trigger-item", count=len(records))

        return HygieneTriggerScanResponse(
            location_query=location_query.strip(),
            max_rating=clamped_rating,
            days_back=clamped_days,
            total_returned=len(records),
            records=records,
            checked_at_utc=_utc_now_iso(),
            warnings=warnings[:5],
        )

    async def batch_vet_uk_companies(self, company_numbers: list[str]) -> BatchVetResponse:
        """Tool 4: Concurrent, rate-limit-safe batch risk screening of up to 20 UK company numbers."""
        cleaned = []
        seen: set[str] = set()
        for raw in company_numbers:
            num = raw.strip().upper()
            if num.isdigit():
                num = num.zfill(8)
            if num and num not in seen:
                seen.add(num)
                cleaned.append(num)
            if len(cleaned) >= 20:
                break

        warnings: list[str] = []
        if len(company_numbers) > 20:
            warnings.append("Input capped at 20 unique company numbers per batch call.")

        sem = asyncio.Semaphore(4)
        results: list[BatchVetItem] = []

        async def _vet_one(num: str) -> BatchVetItem:
            async with sem:
                try:
                    dossier = await self.vet_uk_company(company_number=num, charge_billing=False)
                    return BatchVetItem(
                        company_number=dossier.company_number,
                        company_name=dossier.company_name,
                        company_status=dossier.company_status,
                        risk_score=dossier.risk_score,
                        risk_band=dossier.risk_band,
                        trigger_flags=dossier.trigger_flags,
                    )
                except Exception as exc:
                    return BatchVetItem(company_number=num, error=str(exc))

        raw_items = await asyncio.gather(*(_vet_one(n) for n in cleaned))
        succeeded_count = sum(1 for item in raw_items if item.error is None)

        if succeeded_count > 0:
            billing = await charge_ppe_event("company-vet", count=succeeded_count)
            if billing.limit_reached:
                warnings.append("Apify event charge budget limit reached during batch run.")

        # Sort highest risk first; errors last
        results = sorted(
            raw_items,
            key=lambda x: (x.risk_score is not None, x.risk_score or -1),
            reverse=True,
        )
        high_or_crit = sum(1 for r in results if r.risk_band in {"HIGH", "CRITICAL"})

        return BatchVetResponse(
            requested_count=len(cleaned),
            processed_count=succeeded_count,
            high_or_critical_count=high_or_crit,
            results=results,
            checked_at_utc=_utc_now_iso(),
            warnings=warnings,
        )

    @staticmethod
    def _pick_best_ch_candidate(
        company_name: str,
        postcode: str | None,
        items: list[dict[str, Any]],
    ) -> str:
        best_num = str(items[0].get("company_number", "")).strip()
        best_rank = (-1, -1.0)
        rank_map = {"HIGH": 2, "MEDIUM": 1, "UNMATCHED": 0}

        for item in items:
            cand_name = str(item.get("title", "")).strip()
            cand_pc = (item.get("address") or {}).get("postal_code")
            conf, overlap = score_entity_match(company_name, postcode, cand_name, cand_pc)
            score_tuple = (rank_map[conf], overlap)
            if score_tuple > best_rank and item.get("company_number"):
                best_rank = score_tuple
                best_num = str(item["company_number"]).strip()

        return best_num.zfill(8) if best_num.isdigit() else best_num.upper()
