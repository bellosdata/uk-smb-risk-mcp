"""Async client for The Gazette Official Public Record Insolvency JSON Feed.

Endpoint: https://www.thegazette.co.uk/insolvency/notice/data.json
Auth: None required.
CRITICAL API QUIRK: `categorycode` and `noticetype` are evaluated with OR logic, NOT AND.
This client strictly enforces passing ONLY ONE of them per request.
"""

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


class GazetteClient:
    def __init__(
        self,
        settings: Settings | None = None,
        http_client: httpx.AsyncClient | None = None,
        cache: AsyncTTLCache | None = None,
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

    async def aclose(self) -> None:
        if self._owns_client:
            await self._client.aclose()

    async def search_insolvency_notices(
        self,
        *,
        text: str | None = None,
        notice_type_filter: NoticeTypeFilter = "all_corporate",
        days_back: int | None = None,
        page_size: int = 25,
    ) -> list[GazetteNoticeSummary]:
        """Fetch corporate insolvency notices using strict single-filter semantics (no OR-widening)."""
        params: dict[str, Any] = {
            "results-page-size": min(max(1, page_size), 100),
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

        response = await self._client.get("/insolvency/notice/data.json", params=params)
        response.raise_for_status()
        payload = response.json()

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
