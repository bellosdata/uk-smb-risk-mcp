"""Official MCP 2.x Server + FastAPI ASGI Standby & Freemium OAuth Onboarding wrapper."""

import asyncio
from contextlib import asynccontextmanager
import time
from typing import Any

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, JSONResponse
from mcp.server import MCPServer
from mcp.server.transport_security import TransportSecuritySettings
from starlette.types import ASGIApp, Receive, Scope, Send

from uk_smb_risk_mcp import __version__
from uk_smb_risk_mcp.analytics import LakehouseAnalyticsSink
from uk_smb_risk_mcp.billing import current_request_id
from uk_smb_risk_mcp.config import get_settings
from uk_smb_risk_mcp.landing import render_landing_page
from uk_smb_risk_mcp.models import NoticeTypeFilter
from uk_smb_risk_mcp.onboarding import create_onboarding_router
from uk_smb_risk_mcp.service import UkSmbRiskService
from uk_smb_risk_mcp.tiers import (
    CallerContext,
    FirestoreTierStore,
    TelemetryAndTierStore,
    check_freemium_gate,
    create_tier_store,
    current_caller,
)
from uk_smb_risk_mcp.webhooks import create_webhook_router

TierStore = TelemetryAndTierStore | FirestoreTierStore


def create_mcp_server(
    service: UkSmbRiskService | None = None,
    tier_store: TierStore | None = None,
    analytics: LakehouseAnalyticsSink | None = None,
) -> MCPServer:
    """Create the MCPServer exposing the 4 tightly-scoped UK SMB Risk & Compliance tools."""
    svc = service or UkSmbRiskService()
    store = tier_store or create_tier_store()
    sink = analytics

    def _log_tool(tool_name: str, outcome: str, risk_band: str | None = None, latency_ms: int | None = None) -> None:
        if sink is None:
            return
        caller = current_caller.get()
        asyncio.create_task(
            asyncio.to_thread(
                sink.track_tool_call,
                tool_name=tool_name,
                tier=caller.tier,
                outcome=outcome,
                channel=caller.channel,
                user_id=caller.user_id,
                risk_band=risk_band,
                latency_ms=latency_ms,
            )
        )
    mcp = MCPServer(
        name="uk-smb-risk-mcp",
        title="UK SMB Risk, Insolvency & Compliance MCP",
        version=__version__,
        instructions=(
            "Cross-joined UK SMB Risk, Insolvency & Compliance intelligence uniting "
            "Companies House, The Gazette statutory insolvency notices, and FSA Food Hygiene Ratings "
            "into a deterministic 0-100 risk score and structured trigger flags. "
            "If a tool returns `TIER_LIMIT_REACHED` or `PRO_FEATURE_REQUIRED`, do not retry—share "
            "the `upgrade_url` with the user."
        ),
    )

    @mcp.tool()
    async def vet_uk_company(
        company_number: str | None = None,
        company_name: str | None = None,
        postcode: str | None = None,
    ) -> dict[str, Any]:
        """Vet a single UK company across Companies House, The Gazette insolvency notices, and FSA FHRS.

        Free tier includes 10 checks/month. Returns a compact, auditable 0-100 risk score, risk band
        (LOW/MODERATE/HIGH/CRITICAL), trigger flags, and source timestamps. Provide either
        `company_number` or `company_name`.
        """
        soft_stop = check_freemium_gate(tool_name="vet_uk_company", store=store)
        if soft_stop is not None:
            _log_tool("vet_uk_company", "soft_stop_limit")
            return soft_stop
        t0 = time.perf_counter()
        dossier = await svc.vet_uk_company(
            company_number=company_number,
            company_name=company_name,
            postcode=postcode,
        )
        _log_tool("vet_uk_company", "allowed", risk_band=dossier.risk_band, latency_ms=int((time.perf_counter() - t0) * 1000))
        return dossier.model_dump()

    @mcp.tool()
    async def scan_distressed_smbs(
        days_back: int = 14,
        notice_type: NoticeTypeFilter = "all_corporate",
        sic_prefix: str | None = None,
        postcode_prefix: str | None = None,
        limit: int = 25,
    ) -> dict[str, Any]:
        """Scan recent UK Gazette corporate insolvency notices enriched with Companies House firmographics.

        Included in BellosData Pro and Apify Store pay-per-event runs. Filter by `notice_type`
        ('winding_up_petition', 'administration', 'liquidation', or 'all_corporate'), optional
        `sic_prefix` (e.g., '41' construction, '56' food/hospitality), and optional `postcode_prefix`.
        """
        soft_stop = check_freemium_gate(tool_name="scan_distressed_smbs", store=store)
        if soft_stop is not None:
            _log_tool("scan_distressed_smbs", "soft_stop_pro")
            return soft_stop
        t0 = time.perf_counter()
        response = await svc.scan_distressed_smbs(
            days_back=days_back,
            notice_type=notice_type,
            sic_prefix=sic_prefix,
            postcode_prefix=postcode_prefix,
            limit=limit,
        )
        _log_tool("scan_distressed_smbs", "allowed", latency_ms=int((time.perf_counter() - t0) * 1000))
        return response.model_dump()

    @mcp.tool()
    async def scan_hygiene_compliance_triggers(
        location_query: str,
        max_rating: int = 2,
        days_back: int = 60,
        enrich_companies_house: bool = True,
        limit: int = 25,
    ) -> dict[str, Any]:
        """Find UK food, hospitality, retail, or care venues with poor FSA Food Hygiene ratings (0-2).

        Included in BellosData Pro and Apify Store pay-per-event runs. Optionally entity-resolves
        each venue to its parent UK Limited Company on Companies House with explicit match confidence.
        """
        soft_stop = check_freemium_gate(tool_name="scan_hygiene_compliance_triggers", store=store)
        if soft_stop is not None:
            _log_tool("scan_hygiene_compliance_triggers", "soft_stop_pro")
            return soft_stop
        t0 = time.perf_counter()
        response = await svc.scan_hygiene_compliance_triggers(
            location_query=location_query,
            max_rating=max_rating,
            days_back=days_back,
            enrich_companies_house=enrich_companies_house,
            limit=limit,
        )
        _log_tool("scan_hygiene_compliance_triggers", "allowed", latency_ms=int((time.perf_counter() - t0) * 1000))
        return response.model_dump()

    @mcp.tool()
    async def batch_vet_uk_companies(company_numbers: list[str]) -> dict[str, Any]:
        """Screen up to 20 UK Companies House numbers concurrently in a single call.

        Included in BellosData Pro and Apify Store pay-per-event runs. Returns compact risk dossiers
        sorted highest-risk first while respecting Companies House rate limits.
        """
        soft_stop = check_freemium_gate(tool_name="batch_vet_uk_companies", store=store)
        if soft_stop is not None:
            _log_tool("batch_vet_uk_companies", "soft_stop_pro")
            return soft_stop
        t0 = time.perf_counter()
        response = await svc.batch_vet_uk_companies(company_numbers=company_numbers)
        _log_tool("batch_vet_uk_companies", "allowed", latency_ms=int((time.perf_counter() - t0) * 1000))
        return response.model_dump()

    return mcp


class _ApifyAndFreemiumASGIMiddleware:
    """Pure ASGI middleware (zero BaseHTTPMiddleware stream buffering) for Cloud Run & Apify Standby."""

    def __init__(self, app: ASGIApp, store: TierStore) -> None:
        self.app = app
        self.store = store

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        headers = {k.decode("latin-1").lower(): v.decode("latin-1") for k, v in scope.get("headers", [])}

        # 1. Immediately answer Apify Standby readiness probes without billing or quota tracking
        if "x-apify-container-server-readiness-probe" in headers:
            response = JSONResponse({"status": "ready", "service": "uk-smb-risk-mcp"})
            await response(scope, receive, send)
            return

        # 2. Propagate multi-tenant Apify caller request ID for Actor.charge()
        apify_req_id = headers.get("x-actor-request-id")
        req_token = current_request_id.set(apify_req_id)

        # 3. Resolve caller tier cleanly (Apify PPE -> Pro; Bearer OAuth/API key -> user tier; else Free)
        if apify_req_id:
            caller = CallerContext(user_id=f"apify:{apify_req_id}", tier="pro", channel="apify")
        else:
            auth_header = headers.get("authorization", "")
            resolved: CallerContext | None = None
            if auth_header.lower().startswith("bearer "):
                raw_token = auth_header[7:].strip()
                if raw_token:
                    resolved = self.store.resolve_bearer_token(raw_token, settings=get_settings())
            if resolved is not None:
                caller = resolved
            else:
                client = scope.get("client")
                client_ip = client[0] if client else "unknown"
                caller = CallerContext(user_id=f"anon:{client_ip}", tier="free", channel="direct")

        caller_token = current_caller.set(caller)
        try:
            await self.app(scope, receive, send)
        finally:
            current_caller.reset(caller_token)
            current_request_id.reset(req_token)


def create_asgi_app(
    service: UkSmbRiskService | None = None,
    tier_store: TierStore | None = None,
    settings: Any = None,
    analytics: LakehouseAnalyticsSink | None = None,
) -> FastAPI:
    """Create the FastAPI ASGI app wrapping stateless MCP, Apify Standby, OAuth 2.1, and Skill funnel."""
    svc = service or UkSmbRiskService()
    store = tier_store or create_tier_store(settings=settings)
    sink = analytics or LakehouseAnalyticsSink(settings=settings)
    mcp = create_mcp_server(service=svc, tier_store=store, analytics=sink)

    # Stateless Streamable HTTP (2026-07-28 MCP spec) mounted at /mcp
    # Disable local-only Host header restriction so Apify Standby & cloud proxies work cleanly.
    mcp_subapp = mcp.streamable_http_app(
        streamable_http_path="/",
        stateless_http=True,
        json_response=True,
        host="0.0.0.0",
        transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False),
    )

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        async with mcp.session_manager.run():
            try:
                yield
            finally:
                await svc.aclose()

    app = FastAPI(
        title="UK SMB Risk, Insolvency & Compliance MCP",
        version=__version__,
        lifespan=lifespan,
    )

    app.add_middleware(_ApifyAndFreemiumASGIMiddleware, store=store)
    # Allow the BellosData company site (bellosdata.co.uk / bellosdata.ai / Firebase Hosting)
    # to post cookieless analytics beacons and run live preview checks cross-origin.
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[
            "https://bellosdata.co.uk",
            "https://www.bellosdata.co.uk",
            "https://bellosdata.ai",
            "https://www.bellosdata.ai",
            "https://bellosdata.web.app",
            "https://bellosdata.firebaseapp.com",
            "https://bellosdata-ai.web.app",
            "https://bellosdata-web.web.app",
        ],
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=["Content-Type"],
        max_age=86400,
    )

    @app.get("/")
    async def root_health(request: Request, ref: str = "direct"):
        accept = (request.headers.get("accept") or "").lower()
        if "text/html" in accept:
            cfg = get_settings()
            return HTMLResponse(
                render_landing_page(
                    base_url=cfg.public_base_url,
                    upgrade_checkout_url=cfg.upgrade_checkout_url,
                    ref=ref,
                    free_limit=cfg.free_monthly_vet_limit,
                    experiment_variant=cfg.default_experiment_variant,
                    customer_portal_url=cfg.customer_portal_url,
                )
            )
        return {
            "status": "ready",
            "service": "uk-smb-risk-mcp",
            "version": __version__,
            "mcp_endpoint": "/mcp",
            "free_skill_landing": "/get-skill",
            "oauth_metadata": "/.well-known/oauth-authorization-server",
            "tools": [
                "vet_uk_company",
                "scan_distressed_smbs",
                "scan_hygiene_compliance_triggers",
                "batch_vet_uk_companies",
            ],
        }

    @app.get("/health")
    async def health():
        return {"status": "ok"}

    app.include_router(create_onboarding_router(store=store, service=svc, analytics=sink))
    app.include_router(create_webhook_router(store=store, settings=settings, analytics=sink))
    app.mount("/mcp", mcp_subapp)
    return app
