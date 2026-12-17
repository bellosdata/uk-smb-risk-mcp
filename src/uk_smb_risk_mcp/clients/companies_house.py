"""Async client for the UK Companies House REST API (OGL v3.0).

Docs: https://developer-specs.company-information.service.gov.uk/
Auth: HTTP Basic Auth (API key as username, empty password).
Rate Limit: 600 requests per 5-minute window per key.
"""

import asyncio
import logging
from typing import Any

import httpx

from uk_smb_risk_mcp.cache import AsyncTTLCache, SlidingWindowRateLimiter
from uk_smb_risk_mcp.config import Settings, get_settings

logger = logging.getLogger(__name__)


class CompaniesHouseError(Exception):
    """Raised when Companies House API returns an unexpected error."""


class CompaniesHouseClient:
    def __init__(
        self,
        settings: Settings | None = None,
        http_client: httpx.AsyncClient | None = None,
        cache: AsyncTTLCache | None = None,
        rate_limiter: SlidingWindowRateLimiter | None = None,
    ) -> None:
        self._settings = settings or get_settings()
        self._owns_client = http_client is None
        self._client = http_client or httpx.AsyncClient(
            base_url=self._settings.companies_house_base_url,
            timeout=self._settings.http_timeout_seconds,
            headers={
                "Accept": "application/json",
                "User-Agent": self._settings.user_agent,
            },
        )
        self._cache = cache or AsyncTTLCache(ttl_seconds=self._settings.cache_ttl_seconds)
        self._limiter = rate_limiter or SlidingWindowRateLimiter(
            max_requests=self._settings.ch_max_requests_per_5min,
            window_seconds=300.0,
        )

    @property
    def is_configured(self) -> bool:
        return bool(self._settings.companies_house_api_key.strip())

    async def aclose(self) -> None:
        if self._owns_client:
            await self._client.aclose()

    async def _get(self, path: str, params: dict[str, Any] | None = None) -> dict[str, Any] | None:
        if not self.is_configured:
            raise CompaniesHouseError(
                "COMPANIES_HOUSE_API_KEY is not configured. Register a free key at "
                "https://developer.company-information.service.gov.uk/."
            )

        cache_key = f"ch:{path}:{sorted((params or {}).items())}"
        cached = self._cache.get(cache_key)
        if cached is not None:
            return cached

        auth = httpx.BasicAuth(self._settings.companies_house_api_key.strip(), "")
        max_attempts = 3
        for attempt in range(max_attempts):
            await self._limiter.acquire()
            response = await self._client.get(path, params=params, auth=auth)

            if response.status_code == 200:
                payload = response.json()
                self._cache.set(cache_key, payload)
                return payload

            if response.status_code == 404:
                return None

            if response.status_code == 429 and attempt < max_attempts - 1:
                retry_after = float(response.headers.get("Retry-After", str(2 ** (attempt + 1))))
                logger.warning("Companies House 429 rate-limited; retrying in %.1fs", retry_after)
                await asyncio.sleep(min(retry_after, 10.0))
                continue

            if response.status_code == 401:
                raise CompaniesHouseError("Companies House API rejected credentials (HTTP 401).")

            raise CompaniesHouseError(
                f"Companies House API error HTTP {response.status_code} for {path}"
            )

        raise CompaniesHouseError(f"Companies House API rate limit retries exhausted for {path}")

    async def search_companies(self, query: str, items_per_page: int = 5) -> list[dict[str, Any]]:
        data = await self._get(
            "/search/companies",
            params={"q": query, "items_per_page": min(max(items_per_page, 1), 20)},
        )
        if not data:
            return []
        return list(data.get("items", []))

    async def get_company_profile(self, company_number: str) -> dict[str, Any] | None:
        clean_num = company_number.strip().upper().zfill(8) if company_number.strip().isdigit() else company_number.strip().upper()
        return await self._get(f"/company/{clean_num}")

    async def get_officers(self, company_number: str, items_per_page: int = 50) -> list[dict[str, Any]]:
        clean_num = company_number.strip().upper().zfill(8) if company_number.strip().isdigit() else company_number.strip().upper()
        data = await self._get(
            f"/company/{clean_num}/officers",
            params={"items_per_page": min(max(items_per_page, 1), 100)},
        )
        if not data:
            return []
        return list(data.get("items", []))

    async def get_charges(self, company_number: str, items_per_page: int = 50) -> dict[str, Any]:
        clean_num = company_number.strip().upper().zfill(8) if company_number.strip().isdigit() else company_number.strip().upper()
        data = await self._get(
            f"/company/{clean_num}/charges",
            params={"items_per_page": min(max(items_per_page, 1), 100)},
        )
        return data or {"total_count": 0, "unfiltered_count": 0, "items": []}

    async def get_insolvency(self, company_number: str) -> dict[str, Any] | None:
        clean_num = company_number.strip().upper().zfill(8) if company_number.strip().isdigit() else company_number.strip().upper()
        return await self._get(f"/company/{clean_num}/insolvency")
