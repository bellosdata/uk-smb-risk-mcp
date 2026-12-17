"""Async client for the UK Food Standards Agency (FSA) FHRS Open API v2 (OGL v3.0).

Docs: https://api.ratings.food.gov.uk/Help
Auth: None required.
Required headers: `x-api-version: 2`, `Accept: application/json`.
"""

import logging
from typing import Any

import httpx

from uk_smb_risk_mcp.cache import AsyncTTLCache
from uk_smb_risk_mcp.config import Settings, get_settings

logger = logging.getLogger(__name__)


class FhrsClient:
    def __init__(
        self,
        settings: Settings | None = None,
        http_client: httpx.AsyncClient | None = None,
        cache: AsyncTTLCache | None = None,
    ) -> None:
        self._settings = settings or get_settings()
        self._owns_client = http_client is None
        self._client = http_client or httpx.AsyncClient(
            base_url=self._settings.fhrs_base_url,
            timeout=self._settings.http_timeout_seconds,
            headers={
                "x-api-version": "2",
                "Accept": "application/json",
                "User-Agent": self._settings.user_agent,
            },
        )
        self._cache = cache or AsyncTTLCache(ttl_seconds=self._settings.cache_ttl_seconds)

    async def aclose(self) -> None:
        if self._owns_client:
            await self._client.aclose()

    async def search_establishments(
        self,
        *,
        name: str | None = None,
        address: str | None = None,
        rating_key: str | None = None,
        rating_operator_key: str | None = None,
        sort_option_key: str = "rating",
        page_number: int = 1,
        page_size: int = 50,
    ) -> list[dict[str, Any]]:
        """Query /Establishments with mandatory API v2 headers and safe pageSize <= 5000."""
        params: dict[str, Any] = {
            "pageNumber": max(1, page_number),
            "pageSize": min(max(1, page_size), 500),  # Keep payload small for low latency
            "sortOptionKey": sort_option_key,
        }
        if name:
            params["name"] = name.strip()
        if address:
            params["address"] = address.strip()
        if rating_key is not None:
            params["ratingKey"] = rating_key
        if rating_operator_key is not None:
            params["ratingOperatorKey"] = rating_operator_key

        cache_key = f"fhrs:est:{sorted(params.items())}"
        cached = self._cache.get(cache_key)
        if cached is not None:
            return cached

        response = await self._client.get(
            "/Establishments",
            params=params,
            headers={"x-api-version": "2", "Accept": "application/json"},
        )
        response.raise_for_status()
        payload = response.json()
        establishments = list(payload.get("establishments", []))
        self._cache.set(cache_key, establishments)
        return establishments
