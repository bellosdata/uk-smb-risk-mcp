"""Async client for The Gazette Official Public Record Insolvency JSON Feed.

Endpoint: https://www.thegazette.co.uk/insolvency/notice/data.json
Auth: None required (Open Government Licence v3.0).
Fair Use Policy: Identifiable User-Agent with contact URL/email, <= 5 req/10s,
and off-peak (9pm-7am UK) nightly snapshot caching into Firestore to avoid
datacenter-IP 403/WAF blocks on Cloud Run.
CRITICAL API QUIRK: `categorycode` and `noticetype` are evaluated with OR logic, NOT AND.
This client strictly enforces passing ONLY ONE of them per request.
"""

from collections.abc import Callable
from datetime import date, timedelta
import logging
from typing import Any

import httpx

from uk_smb_risk_mcp.cache import AsyncTTLCache
from uk_smb_risk_mcp.config import Settings, get_settings
from uk_smb_risk_mcp.entity_resolution import extract_uk_company_number
from uk_smb_risk_mcp.models import GazetteNoticeSummary, NoticeTypeFilter

logger = logging.getLogger(__name__)

# Official Gazette Corporate Insolvency codes
CORPORATE_INSOLVENCY_CATEGORY = "24"
NOTICE_TYPE_CODES: dict[str, str] = {
    "winding_up_petition": "2450",
    "administration": "2410",
    "liquidation": "2443",  # Creditors' voluntary liquidation / resolutions for winding up
}

GAZETTE_FIRESTORE_COLLECTION = "gazette_cache"
GAZETTE_FIRESTORE_DOC = "latest_corporate_insolvency"
_SNAPSHOT_CACHE_KEY = "gazette:firestore_snapshot"


def _load_firestore_snapshot(project_id: str) -> list[GazetteNoticeSummary]:
    """Read the nightly cached corporate insolvency snapshot from Firestore (1 read/hour)."""
    from google.cloud import firestore  # lazy import so local sqlite/test runs stay lightweight

    db = firestore.Client(project=project_id or None)
    snap = db.collection(GAZETTE_FIRESTORE_COLLECTION).document(GAZETTE_FIRESTORE_DOC).get()
    if not snap.exists:
        return []
    data = snap.to_dict() or {}
    raw_items = data.get("notices") or []
    results: list[GazetteNoticeSummary] = []
    for item in raw_items:
        if isinstance(item, dict):
            try:
                results.append(GazetteNoticeSummary.model_validate(item))
            except Exception:
                continue
    return results


def _filter_cached_notices(
    notices: list[GazetteNoticeSummary],
    *,
    text: str | None = None,
    notice_type_filter: NoticeTypeFilter = "all_corporate",
    days_back: int | None = None,
    page_size: int = 25,
) -> list[GazetteNoticeSummary]:
    """Filter cached corporate insolvency notices in-memory with identical semantics."""
    cutoff_iso = (
        (date.today() - timedelta(days=days_back)).isoformat()
        if days_back is not None and days_back > 0
        else None
    )
    needle = text.strip().lower() if text and text.strip() else None
    code_filter = NOTICE_TYPE_CODES.get(notice_type_filter) if notice_type_filter != "all_corporate" else None

    matched: list[GazetteNoticeSummary] = []
    for n in notices:
        if cutoff_iso and n.published_date and n.published_date < cutoff_iso:
            continue
        if code_filter:
            nt_lower = (n.notice_type or "").lower()
            title_lower = (n.title or "").lower()
            expected_words = {
                "2450": ("2450", "winding-up", "winding up", "petition"),
                "2410": ("2410", "administration", "administrator"),
                "2443": ("2443", "liquidation", "liquidator", "voluntary"),
            }.get(code_filter, (code_filter,))
            if not any(w in nt_lower or w in title_lower for w in expected_words):
                continue
        if needle:
            haystack = f"{n.title} {n.company_number or ''} {n.notice_id}".lower()
            # Match either exact substring or all significant tokens (length >= 3)
            if needle not in haystack:
                tokens = [tok for tok in needle.replace(",", " ").split() if len(tok) >= 3]
                if not tokens or not all(tok in haystack for tok in tokens):
                    continue
        matched.append(n)
        if len(matched) >= page_size:
            break
    return matched


class GazetteClient:
    def __init__(
        self,
        settings: Settings | None = None,
        http_client: httpx.AsyncClient | None = None,
        cache: AsyncTTLCache | None = None,
        snapshot_loader: Callable[[], list[GazetteNoticeSummary]] | None = None,
    ) -> None:
        self._settings = settings or get_settings()
        self._owns_client = http_client is None
        self._client = http_client or httpx.AsyncClient(
            base_url=self._settings.gazette_base_url,
            timeout=self._settings.http_timeout_seconds,
            headers={
                "Accept": "application/json",
                "User-Agent": self._settings.user_agent,
            },
            follow_redirects=True,
        )
        self._cache = cache or AsyncTTLCache(ttl_seconds=self._settings.cache_ttl_seconds)
        self._snapshot_loader = snapshot_loader

    async def aclose(self) -> None:
        if self._owns_client:
            await self._client.aclose()

    def _get_cached_snapshot(self) -> list[GazetteNoticeSummary]:
        cached_snap = self._cache.get(_SNAPSHOT_CACHE_KEY)
        if cached_snap is not None:
            return cached_snap

        notices: list[GazetteNoticeSummary] = []
        if self._snapshot_loader is not None:
            notices = self._snapshot_loader()
        elif self._settings.storage_backend == "firestore":
            try:
                notices = _load_firestore_snapshot(self._settings.firestore_project_id)
            except Exception as exc:
                logger.warning("Failed to load Firestore Gazette snapshot: %s", exc)
                notices = []

        if notices:
            self._cache.set(_SNAPSHOT_CACHE_KEY, notices)
        return notices

    async def search_insolvency_notices(
        self,
        *,
        text: str | None = None,
        notice_type_filter: NoticeTypeFilter = "all_corporate",
        days_back: int | None = None,
        page_size: int = 25,
    ) -> list[GazetteNoticeSummary]:
        """Fetch corporate insolvency notices using strict single-filter semantics (no OR-widening)."""
        bounded_size = min(max(1, page_size), 100)
        params: dict[str, Any] = {
            "results-page-size": bounded_size,
            "sort-by": "latest-date",
        }

        # CRITICAL: Pass EITHER categorycode OR noticetype — NEVER both.
        if notice_type_filter == "all_corporate":
            params["categorycode"] = CORPORATE_INSOLVENCY_CATEGORY
        else:
            params["noticetype"] = NOTICE_TYPE_CODES[notice_type_filter]

        if text:
            params["text"] = text.strip()

        if days_back is not None and days_back > 0:
            end_dt = date.today()
            start_dt = end_dt - timedelta(days=days_back)
            params["start-publish-date"] = start_dt.isoformat()
            params["end-publish-date"] = end_dt.isoformat()

        cache_key = f"gazette:insolvency:{sorted(params.items())}"
        cached = self._cache.get(cache_key)
        if cached is not None:
            return cached

        # Fast-path on Cloud Run (Firestore backend): serve from nightly Fair-Use snapshot (<1ms, 0% 403s)
        if self._settings.storage_backend == "firestore" and self._owns_client and self._snapshot_loader is None:
            snapshot = self._get_cached_snapshot()
            if snapshot:
                filtered = _filter_cached_notices(
                    snapshot,
                    text=text,
                    notice_type_filter=notice_type_filter,
                    days_back=days_back,
                    page_size=bounded_size,
                )
                self._cache.set(cache_key, filtered)
                return filtered

        try:
            response = await self._client.get("/insolvency/notice/data.json", params=params)
            response.raise_for_status()
            payload = response.json()
        except httpx.HTTPError as exc:
            # Graceful fallback to nightly Firestore/injected snapshot on 403/429 WAF blocks
            snapshot = self._get_cached_snapshot()
            if snapshot:
                logger.info("Gazette live API returned %s; serving from cached snapshot.", exc)
                filtered = _filter_cached_notices(
                    snapshot,
                    text=text,
                    notice_type_filter=notice_type_filter,
                    days_back=days_back,
                    page_size=bounded_size,
                )
                self._cache.set(cache_key, filtered)
                return filtered
            raise

        entries = payload.get("entry", [])
        if isinstance(entries, dict):
            entries = [entries]

        summaries = [self._parse_entry(e) for e in entries if isinstance(e, dict)]
        self._cache.set(cache_key, summaries)
        return summaries

    @staticmethod
    def _parse_entry(entry: dict[str, Any]) -> GazetteNoticeSummary:
        raw_id = str(entry.get("id", "")).strip()
        notice_id = raw_id.rstrip("/").split("/")[-1] if "/" in raw_id else raw_id

        title_field = entry.get("title", "")
        if isinstance(title_field, dict):
            title = str(title_field.get("#text") or title_field.get("value") or "").strip()
        else:
            title = str(title_field).strip()

        content_field = entry.get("content", "")
        if isinstance(content_field, dict):
            content_text = str(content_field.get("#text") or content_field.get("value") or "")
        else:
            content_text = str(content_field)

        category = entry.get("f:notice-code") or entry.get("category")
        if isinstance(category, list) and category:
            first_cat = category[0]
            notice_type = (
                str(first_cat.get("@term") or first_cat.get("term") or first_cat)
                if isinstance(first_cat, dict)
                else str(first_cat)
            )
        elif isinstance(category, dict):
            notice_type = str(category.get("@term") or category.get("term") or "Corporate Insolvency")
        elif category:
            notice_type = str(category)
        else:
            notice_type = "Corporate Insolvency"

        published = entry.get("published") or entry.get("updated")
        published_date = str(published)[:10] if published else None

        url: str | None = None
        links = entry.get("link", [])
        if isinstance(links, dict):
            links = [links]
        for link in links:
            if isinstance(link, dict) and link.get("@rel") in {None, "alternate"} and link.get("@href"):
                url = str(link["@href"])
                break
        if not url and raw_id.startswith("http"):
            url = raw_id

        company_number = extract_uk_company_number(f"{title} {content_text}")

        return GazetteNoticeSummary(
            notice_id=notice_id or "unknown",
            notice_type=notice_type,
            title=title or "Untitled Insolvency Notice",
            published_date=published_date,
            company_number=company_number,
            url=url,
        )
