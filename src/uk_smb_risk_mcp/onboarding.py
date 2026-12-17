"""Non-technical onboarding UI, hosted OAuth 2.1 + PKCE routes, and tracked Skill download endpoints."""

from datetime import datetime, timezone
from html import escape
import json
from pathlib import Path
import re
import time
from typing import Any
from urllib.parse import urlencode

from fastapi import APIRouter, BackgroundTasks, Form, Header, HTTPException, Query, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, PlainTextResponse, RedirectResponse, Response
from pydantic import BaseModel

from uk_smb_risk_mcp import __version__
from uk_smb_risk_mcp.analytics import (
    LakehouseAnalyticsSink,
    detect_device_type,
    extract_referrer_domain,
)
from uk_smb_risk_mcp.config import get_settings
from uk_smb_risk_mcp.landing import BELLOSDATA_LOGO_SVG, render_landing_page, render_legal_page
from uk_smb_risk_mcp.service import UkSmbRiskService
from uk_smb_risk_mcp.tiers import FirestoreTierStore, TelemetryAndTierStore

_PROJECT_ROOT = Path(__file__).resolve().parents[2]
_FREE_SKILL_PATH = _PROJECT_ROOT / "skills" / "uk-supplier-kyb-check" / "SKILL.md"
_BRAND_DIR = _PROJECT_ROOT / "assets" / "brand"
_UK_CRN_RE = re.compile(r"^(?:[A-Z]{2}\d{6}|\d{7,8})$", re.IGNORECASE)

_PLAIN_FLAG_MAP = {
    "WINDING_UP_PETITION": "High Court winding-up petition found in The Gazette",
    "INSOLVENCY_NOTICE": "Active corporate insolvency notice in The Gazette",
    "ADVERSE_COMPANY_STATUS": "Company status is not active (liquidation, administration, or dissolved)",
    "OVERDUE_ACCOUNTS": "Annual accounts are overdue at Companies House",
    "OVERDUE_CONFIRMATION_STATEMENT": "Confirmation statement is overdue",
    "RECENT_CHARGE_REGISTERED": "Outstanding lender charge / debenture registered",
    "ACTIVE_CHARGES": "Active lender charges registered against the company",
    "HIGH_DIRECTOR_CHURN": "Multiple director resignations in the last 12 months",
    "LOW_HYGIENE_RATING_SEVERE": "Severe food hygiene warning (rating 0 or 1 out of 5)",
    "LOW_HYGIENE_RATING": "Low food hygiene rating (2 out of 5)",
}


class TrackEventPayload(BaseModel):
    event_name: str
    path: str = "/"
    source_ref: str = "direct"
    utm_medium: str | None = None
    utm_campaign: str | None = None
    button_id: str | None = None
    ai_client: str | None = None
    experiment_variant: str | None = None


class PreviewCheckPayload(BaseModel):
    query: str
    source_ref: str = "direct"
    experiment_variant: str | None = None


def create_onboarding_router(
    store: TelemetryAndTierStore | FirestoreTierStore,
    service: UkSmbRiskService | None = None,
    analytics: LakehouseAnalyticsSink | None = None,
) -> APIRouter:
    """Create routes enabling zero-token non-technical OAuth connect, live preview, brand assets & tracking."""
    router = APIRouter()
    preview_quota: dict[tuple[str, str], int] = {}

    def _client_ip(request: Request) -> str:
        fwd = (request.headers.get("x-forwarded-for") or "").split(",")[0].strip()
        if fwd:
            return fwd
        return request.client.host if request.client else "unknown"

    def _session_seed(request: Request) -> str:
        day = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        ua = request.headers.get("user-agent", "")
        return f"{_client_ip(request)}|{ua}|{day}"

    # --- 1. OAuth 2.1 Discovery Metadata (RFC 9728 + RFC 8414 for Claude & ChatGPT Connectors) ---

    @router.get("/.well-known/oauth-protected-resource")
    async def oauth_protected_resource():
        base = get_settings().public_base_url.rstrip("/")
        return {
            "resource": f"{base}/mcp",
            "authorization_servers": [base],
            "bearer_methods_supported": ["header"],
            "scopes_supported": ["mcp:free", "mcp:pro"],
        }

    @router.get("/.well-known/oauth-authorization-server")
    async def oauth_authorization_server():
        base = get_settings().public_base_url.rstrip("/")
        return {
            "issuer": base,
            "authorization_endpoint": f"{base}/authorize",
            "token_endpoint": f"{base}/oauth/token",
            "response_types_supported": ["code"],
            "grant_types_supported": ["authorization_code"],
            "code_challenge_methods_supported": ["S256", "plain"],
            "token_endpoint_auth_methods_supported": ["none", "client_secret_post"],
            "scopes_supported": ["mcp:free", "mcp:pro"],
        }

    # --- 2. Hosted Browser OAuth Consent (Non-Technical Users Never See a Raw API Key) ---

    @router.get("/authorize", response_class=HTMLResponse)
    async def authorize_page(
        request: Request,
        background_tasks: BackgroundTasks,
        redirect_uri: str = Query(...),
        state: str = Query(default=""),
        client_id: str = Query(default="ai-client"),
        code_challenge: str = Query(default=""),
        code_challenge_method: str = Query(default="S256"),
        ref: str = Query(default="oauth_connector"),
    ):
        if analytics is not None:
            background_tasks.add_task(
                analytics.track_web_event,
                event_name="oauth_started",
                path="/authorize",
                source_ref=ref,
                device_type=detect_device_type(request.headers.get("user-agent")),
                ai_client=client_id,
                session_seed=_session_seed(request),
            )
        html = f"""<!doctype html>
<html lang="en-GB">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width,initial-scale=1" />
  <title>Connect BellosData to Your AI</title>
  <link rel="icon" type="image/svg+xml" href="/favicon.svg" />
  <style>
    body {{ font-family: Inter, system-ui, -apple-system, sans-serif; background: #F8FAFC; color: #0F2942; display: grid; place-items: center; min-height: 100vh; margin: 0; padding: 16px; }}
    .card {{ background: #FFFFFF; border: 1px solid #E2E8F0; border-radius: 16px; padding: 30px; max-width: 430px; width: 100%; box-shadow: 0 12px 34px rgba(15,41,66,0.08); }}
    .logo {{ margin-bottom: 16px; }}
    h1 {{ margin: 0 0 8px; font-size: 1.35rem; color: #0F2942; }}
    p {{ color: #475569; font-size: 0.95rem; line-height: 1.55; margin-top: 0; }}
    label {{ display: block; font-size: 0.85rem; font-weight: 600; margin: 16px 0 6px; color: #0F2942; }}
    input[type=email] {{ width: 100%; box-sizing: border-box; padding: 12px 14px; border-radius: 10px; border: 1.5px solid #CBD5E1; background: #F8FAFC; color: #0F2942; font-size: 1rem; }}
    input[type=email]:focus {{ outline: none; border-color: #10B981; background: #FFFFFF; }}
    button {{ width: 100%; margin-top: 16px; padding: 13px; border: 0; border-radius: 10px; background: #10B981; color: #FFFFFF; font-weight: 700; font-size: 1rem; cursor: pointer; }}
    button:hover {{ background: #059669; }}
    .note {{ font-size: 0.82rem; color: #64748B; margin-top: 14px; margin-bottom: 0; }}
  </style>
</head>
<body>
  <div class="card">
    <div class="logo">{BELLOSDATA_LOGO_SVG}</div>
    <h1>Connect BellosData in 1 Click</h1>
    <p>Includes <strong>10 free UK company safety checks every month</strong> across Companies House, The Gazette court notices, and Food Hygiene Ratings. No passwords or technical keys needed.</p>
    <form method="post" action="/authorize">
      <input type="hidden" name="redirect_uri" value="{escape(redirect_uri)}" />
      <input type="hidden" name="state" value="{escape(state)}" />
      <input type="hidden" name="client_id" value="{escape(client_id)}" />
      <input type="hidden" name="code_challenge" value="{escape(code_challenge)}" />
      <input type="hidden" name="code_challenge_method" value="{escape(code_challenge_method)}" />
      <input type="hidden" name="ref" value="{escape(ref)}" />
      <label for="email">Your work or personal email</label>
      <input id="email" name="email" type="email" required placeholder="you@company.co.uk" />
      <button type="submit">Approve &amp; Connect Automatically →</button>
    </form>
    <p class="note">No credit card required. Use the same email if you ever start a 7-day free Pro trial (£19/month) so your account upgrades automatically.</p>
  </div>
</body>
</html>"""
        return HTMLResponse(html)

    @router.post("/authorize")
    async def authorize_submit(
        request: Request,
        background_tasks: BackgroundTasks,
        email: str = Form(...),
        redirect_uri: str = Form(...),
        state: str = Form(default=""),
        client_id: str = Form(default="ai-client"),
        code_challenge: str = Form(default=""),
        code_challenge_method: str = Form(default="S256"),
        ref: str = Form(default="oauth_connector"),
    ):
        user_id, _ = store.get_or_create_user_by_email(email=email, source_ref=ref)
        code = store.create_oauth_code(
            user_id=user_id,
            redirect_uri=redirect_uri,
            client_id=client_id,
            code_challenge=code_challenge or None,
            code_challenge_method=code_challenge_method or None,
        )
        if analytics is not None:
            background_tasks.add_task(
                analytics.track_web_event,
                event_name="oauth_completed",
                path="/authorize",
                source_ref=ref,
                device_type=detect_device_type(request.headers.get("user-agent")),
                ai_client=client_id,
                session_seed=_session_seed(request),
                user_id=user_id,
            )
        params = {"code": code}
        if state:
            params["state"] = state
        sep = "&" if "?" in redirect_uri else "?"
        return RedirectResponse(url=f"{redirect_uri}{sep}{urlencode(params)}", status_code=302)

    @router.post("/oauth/token")
    async def oauth_token(
        request: Request,
        grant_type: str | None = Form(default=None),
        code: str | None = Form(default=None),
        redirect_uri: str | None = Form(default=None),
        code_verifier: str | None = Form(default=None),
    ):
        # Support both application/x-www-form-urlencoded (OAuth spec) and JSON payloads
        if code is None:
            try:
                body = await request.json()
                grant_type = body.get("grant_type")
                code = body.get("code")
                redirect_uri = body.get("redirect_uri")
                code_verifier = body.get("code_verifier")
            except Exception as exc:
                raise HTTPException(status_code=400, detail="Invalid token request payload.") from exc

        if grant_type != "authorization_code" or not code or not redirect_uri:
            raise HTTPException(status_code=400, detail="Unsupported grant_type or missing code/redirect_uri.")

        exchanged = store.exchange_oauth_code(
            code=code,
            redirect_uri=redirect_uri,
            code_verifier=code_verifier,
        )
        if not exchanged:
            raise HTTPException(status_code=400, detail="Invalid, expired, or PKCE-mismatched authorization code.")

        access_token, _user_id = exchanged
        return JSONResponse(
            {
                "access_token": access_token,
                "token_type": "Bearer",
                "scope": "mcp:free",
            }
        )

    # --- 3. Brand Assets, Landing Page, Live Preview & Cookieless Lakehouse Tracking ---

    @router.get("/favicon.svg")
    async def favicon_svg():
        icon_path = _BRAND_DIR / "bellosdata-icon.svg"
        if icon_path.exists():
            return Response(content=icon_path.read_text(encoding="utf-8"), media_type="image/svg+xml")
        raise HTTPException(status_code=404, detail="Favicon not found.")

    @router.get("/brand/logo.svg")
    async def brand_logo_svg():
        logo_path = _BRAND_DIR / "bellosdata-logo-navy.svg"
        if logo_path.exists():
            return Response(content=logo_path.read_text(encoding="utf-8"), media_type="image/svg+xml")
        raise HTTPException(status_code=404, detail="Brand logo not found.")

    @router.get("/brand/icon.jpg")
    async def brand_icon_jpg():
        jpg_path = _BRAND_DIR / "bellosdata-icon.jpg"
        if jpg_path.exists():
            return FileResponse(jpg_path, media_type="image/jpeg")
        raise HTTPException(status_code=404, detail="Brand icon not found.")

    @router.post("/t", status_code=202)
    async def track_web_beacon(
        payload: TrackEventPayload,
        request: Request,
        background_tasks: BackgroundTasks,
    ):
        """Privacy-safe, cookieless first-party web funnel event beacon -> BigQuery Bronze."""
        if analytics is not None:
            background_tasks.add_task(
                analytics.track_web_event,
                event_name=payload.event_name,
                path=payload.path,
                source_ref=payload.source_ref,
                utm_medium=payload.utm_medium,
                utm_campaign=payload.utm_campaign,
                referrer_domain=extract_referrer_domain(request.headers.get("referer")),
                device_type=detect_device_type(request.headers.get("user-agent")),
                ai_client=payload.ai_client,
                button_id=payload.button_id,
                experiment_variant=payload.experiment_variant,
                session_seed=_session_seed(request),
            )
        return {"ok": True}

    @router.post("/api/preview-check")
    async def live_preview_check(
        payload: PreviewCheckPayload,
        request: Request,
        background_tasks: BackgroundTasks,
    ):
        """Wise-style pre-commitment live UK company safety check (rate-limited per IP/day)."""
        cfg = get_settings()
        query = payload.query.strip()
        if len(query) < 2 or len(query) > 120:
            raise HTTPException(status_code=400, detail="Please enter a UK company name or 8-digit company number.")

        ip = _client_ip(request)
        day = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        bucket = (ip, day)
        used = preview_quota.get(bucket, 0)
        if used >= cfg.live_preview_daily_limit:
            if analytics is not None:
                background_tasks.add_task(
                    analytics.track_web_event,
                    event_name="live_preview_run",
                    path="/api/preview-check",
                    source_ref=payload.source_ref,
                    device_type=detect_device_type(request.headers.get("user-agent")),
                    experiment_variant=payload.experiment_variant,
                    session_seed=_session_seed(request),
                    metadata={"rate_limited": True},
                )
            raise HTTPException(
                status_code=429,
                detail=(
                    f"You've used your {cfg.live_preview_daily_limit} instant homepage previews for today. "
                    f"Connect BellosData free inside ChatGPT or Claude for {cfg.free_monthly_vet_limit} checks/month!"
                ),
            )

        if service is None:
            raise HTTPException(status_code=503, detail="Live lookup service unavailable.")

        preview_quota[bucket] = used + 1
        started = time.perf_counter()
        compact = query.replace(" ", "").upper()
        try:
            if _UK_CRN_RE.match(compact):
                dossier = await service.vet_uk_company(company_number=compact)
            else:
                dossier = await service.vet_uk_company(company_name=query)
        except ValueError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except Exception as exc:
            raise HTTPException(status_code=502, detail="Could not reach UK Companies House right now. Please try again.") from exc

        elapsed_ms = int((time.perf_counter() - started) * 1000)
        plain_reasons = [_PLAIN_FLAG_MAP.get(f, f.replace("_", " ").title()) for f in dossier.trigger_flags]
        if dossier.risk_band == "CRITICAL":
            plain_verdict = "DO NOT PAY — severe insolvency or statutory risk detected. Verify legally before paying."
        elif dossier.risk_band == "HIGH":
            plain_verdict = "High risk — hold deposits and request upfront security or credit review."
        elif dossier.risk_band == "MODERATE":
            plain_verdict = "Caution — some warning signals found. Check overdue accounts or charges before granting credit."
        else:
            plain_verdict = "Low observed risk — active on Companies House with no severe insolvency warnings detected."

        if analytics is not None:
            background_tasks.add_task(
                analytics.track_web_event,
                event_name="live_preview_run",
                path="/api/preview-check",
                source_ref=payload.source_ref,
                device_type=detect_device_type(request.headers.get("user-agent")),
                experiment_variant=payload.experiment_variant,
                session_seed=_session_seed(request),
                latency_ms=elapsed_ms,
                metadata={"risk_band": dossier.risk_band, "risk_score": dossier.risk_score},
            )

        return {
            "company_name": dossier.company_name,
            "company_number": dossier.company_number,
            "company_status": (dossier.company_status or "unknown").replace("-", " ").title(),
            "risk_score": dossier.risk_score,
            "risk_band": dossier.risk_band,
            "active_charges": dossier.outstanding_charges_count,
            "plain_reasons": plain_reasons,
            "plain_verdict": plain_verdict,
            "checked_at_utc": dossier.checked_at_utc,
        }

    @router.get("/get-skill", response_class=HTMLResponse)
    async def get_skill_landing(ref: str = Query(default="direct")):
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

    @router.get("/privacy", response_class=HTMLResponse)
    async def privacy_policy():
        body = """
        <p><strong>Effective Date:</strong> December 2026 · <strong>Controller:</strong> BellosData</p>
        <h2>1. What We Collect</h2>
        <p>When you connect via email or upgrade to BellosData Pro, we store only your email address, subscription tier (Free or Pro), monthly check count, and privacy-safe anonymized funnel analytics (salted session hashes with zero cross-site ad cookies) inside Google Cloud (EU/London).</p>
        <h2>2. Payments</h2>
        <p>All subscriptions and payment card details are processed exclusively by <strong>Stripe</strong>. BellosData never sees, collects, or stores payment card numbers.</p>
        <h2>3. Public Government Open Data</h2>
        <p>Company safety reports are assembled in real time from official UK Open Government Licence v3.0 public registries (Companies House, The Gazette, and Food Standards Agency).</p>
        <h2>4. Deletion &amp; Contact</h2>
        <p>Email <a href="mailto:timi@bellosdata.co.uk">timi@bellosdata.co.uk</a> anytime to request account or data deletion under UK GDPR.</p>
        """
        return HTMLResponse(render_legal_page(title="Privacy Policy", heading="Privacy Policy", body_html=body))

    @router.get("/terms", response_class=HTMLResponse)
    async def terms_of_service():
        body = """
        <p><strong>Effective Date:</strong> December 2026 · <strong>Provider:</strong> BellosData</p>
        <h2>1. Informational Software Service</h2>
        <p>BellosData provides B2B software tools and AI assistants that organize publicly available UK government open data (Companies House, The Gazette, and Food Standards Agency) into plain-English research summaries.</p>
        <h2>2. Not a Credit Reference Agency or Legal Advice</h2>
        <p>Safety scores (0–100) and findings are informational summaries of public statutory records. BellosData is not a regulated credit reference agency and does not provide legal, financial, or underwriting advice. You remain responsible for independent due diligence before entering into commercial or credit commitments.</p>
        <h2>3. Subscriptions, Free Trial &amp; 1-Click Cancellation</h2>
        <p>Free accounts include 10 single UK company checks per calendar month with no card required. BellosData Pro (£19/month Founding Launch Price, including a 7-day free trial) unlocks unlimited single checks, batch screening, and insolvency/hygiene alerts and may be cancelled in 1 click anytime via Stripe before the next billing period.</p>
        <h2>4. Data Attribution</h2>
        <p>Contains public sector information licensed under the UK Open Government Licence v3.0. Contact: <a href="mailto:timi@bellosdata.co.uk">timi@bellosdata.co.uk</a>.</p>
        """
        return HTMLResponse(render_legal_page(title="Terms of Service", heading="Terms of Service", body_html=body))

    @router.get("/download/skill/free")
    async def download_free_skill(
        request: Request,
        background_tasks: BackgroundTasks,
        ref: str = Query(default="direct"),
        client: str = Query(default="unknown"),
    ):
        """Serve the free SKILL.md and log install attribution by social channel (tiktok/ig/fb/pinterest)."""
        store.record_skill_install(
            skill_name="uk-supplier-kyb-check",
            source_ref=ref,
            ai_client=client,
        )
        if analytics is not None:
            background_tasks.add_task(
                analytics.track_web_event,
                event_name="skill_download",
                path="/download/skill/free",
                source_ref=ref,
                device_type=detect_device_type(request.headers.get("user-agent")),
                ai_client=client,
                session_seed=_session_seed(request),
            )
        if not _FREE_SKILL_PATH.exists():
            raise HTTPException(status_code=404, detail="Skill file not found.")
        content = _FREE_SKILL_PATH.read_text(encoding="utf-8")
        return PlainTextResponse(
            content=content,
            media_type="text/markdown",
            headers={"Content-Disposition": 'attachment; filename="uk-supplier-kyb-check-SKILL.md"'},
        )

    # --- 4. GEO & AI Agent Discovery Endpoints (/robots.txt, /sitemap.xml, /llms.txt, /.well-known/mcp.json) ---

    @router.get("/robots.txt", response_class=PlainTextResponse)
    async def robots_txt():
        base = get_settings().public_base_url.rstrip("/")
        body = (
            "User-agent: *\n"
            "Allow: /\n"
            "Disallow: /analytics/\n\n"
            "User-agent: OAI-SearchBot\n"
            "Allow: /\n\n"
            "User-agent: ChatGPT-User\n"
            "Allow: /\n\n"
            "User-agent: PerplexityBot\n"
            "Allow: /\n\n"
            "User-agent: Claude-SearchBot\n"
            "Allow: /\n\n"
            "User-agent: ClaudeBot\n"
            "Allow: /\n\n"
            f"Sitemap: {base}/sitemap.xml\n"
            f"# Machine-readable agent docs: {base}/llms.txt\n"
        )
        return PlainTextResponse(body, media_type="text/plain")

    @router.get("/sitemap.xml")
    async def sitemap_xml():
        base = get_settings().public_base_url.rstrip("/")
        xml = f"""<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
  <url><loc>{escape(base)}/get-skill</loc><priority>1.0</priority></url>
  <url><loc>{escape(base)}/llms.txt</loc><priority>0.9</priority></url>
  <url><loc>{escape(base)}/.well-known/mcp.json</loc><priority>0.9</priority></url>
  <url><loc>{escape(base)}/.well-known/oauth-authorization-server</loc><priority>0.6</priority></url>
</urlset>
"""
        return Response(content=xml, media_type="application/xml")

    @router.get("/llms.txt", response_class=PlainTextResponse)
    async def llms_txt():
        cfg = get_settings()
        base = cfg.public_base_url.rstrip("/")
        text = f"""# BellosData UK Business Risk, Insolvency & Compliance MCP

> Remote Model Context Protocol (MCP) server and Agent Plugin uniting UK Companies House, The Gazette insolvency notices, and FSA Food Hygiene Ratings into a deterministic 0-100 risk score.

## Quick Connect
- **MCP Endpoint (Stateless Streamable HTTP, 2026-07-28 spec):** {base}/mcp/
- **OAuth 2.1 + PKCE Discovery:** {base}/.well-known/oauth-authorization-server
- **MCP Server Card:** {base}/.well-known/mcp.json
- **Free AI Skill Download (Claude / ChatGPT / Gemini):** {base}/get-skill

## Tools Exposed
1. `vet_uk_company(company_number, company_name, postcode)` — Single-company KYB/credit/compliance dossier (~300 tokens) with deterministic 0-100 risk score, risk band (`LOW`, `MODERATE`, `HIGH`, `CRITICAL`), trigger flags, overdue filings, active charges, director churn, Gazette insolvency notices, and confidence-scored FSA hygiene match. **(Free: 10 checks/month)**
2. `scan_distressed_smbs(days_back, notice_type, sic_prefix, postcode_prefix, limit)` — Recent UK Gazette corporate winding-up petitions, administrations, and liquidations enriched with Companies House firmographics. **(Pro)**
3. `scan_hygiene_compliance_triggers(location_query, max_rating, days_back, enrich_companies_house, limit)` — UK food, hospitality, retail, and care venues scoring 0-2 on FSA FHRS, entity-resolved to owning Limited Companies and active directors. **(Pro)**
4. `batch_vet_uk_companies(company_numbers)` — Rate-limit-safe concurrent screening of up to 20 UK companies in one call, sorted highest risk first. **(Pro)**

## Deterministic Risk Scoring Weights (0-100, Capped at 100)
- Gazette Winding-Up Petition / Insolvency Notice (or CH insolvency history): +55
- Adverse Companies House Status (liquidation, administration, receivership, dissolved): +50
- Overdue Statutory Accounts: +20
- Matched FSA Hygiene Rating 0-1 (+15) or Rating 2 (+8)
- Overdue Confirmation Statement: +10
- Outstanding Registered Charges / Debentures: +10
- High Director Churn (2+ resignations in 12 months): +10

## Pricing & Licences
- **Free Tier:** $0/month — 10 `vet_uk_company` checks/month + free `uk-supplier-kyb-check` Skill.
- **BellosData Pro:** $29/month — unlocks batch vetting, Gazette distress radar, and hygiene compliance lead scans ({cfg.upgrade_checkout_url}).
- **Data Licence:** 100% UK Open Government Licence v3.0 / Crown Copyright open statutory APIs (zero scraping).
"""
        return PlainTextResponse(text, media_type="text/markdown; charset=utf-8")

    @router.get("/.well-known/mcp.json")
    async def well_known_mcp():
        cfg = get_settings()
        base = cfg.public_base_url.rstrip("/")
        return {
            "schema_version": "2026-07-28",
            "name": "uk-smb-risk-mcp",
            "display_name": "BellosData UK Business Risk & Compliance MCP",
            "version": __version__,
            "description": (
                "Cross-joined UK business risk, insolvency, and food hygiene compliance MCP server "
                "uniting Companies House, The Gazette, and FSA FHRS into a deterministic 0-100 risk score."
            ),
            "vendor": {
                "name": "BellosData",
                "url": "https://bellosdata.com",
            },
            "transport": {
                "type": "streamable-http",
                "stateless": True,
                "url": f"{base}/mcp/",
            },
            "authentication": {
                "type": "oauth2",
                "pkce_required": True,
                "authorization_server_metadata": f"{base}/.well-known/oauth-authorization-server",
                "protected_resource_metadata": f"{base}/.well-known/oauth-protected-resource",
            },
            "capabilities": {
                "tools": [
                    {"name": "vet_uk_company", "tier": "free"},
                    {"name": "scan_distressed_smbs", "tier": "pro"},
                    {"name": "scan_hygiene_compliance_triggers", "tier": "pro"},
                    {"name": "batch_vet_uk_companies", "tier": "pro"},
                ]
            },
            "documentation": {
                "llms_txt": f"{base}/llms.txt",
                "skill_landing": f"{base}/get-skill",
                "free_skill_download": f"{base}/download/skill/free",
                "upgrade_url": cfg.upgrade_checkout_url,
            },
        }

    # --- 5. Founder Install & Conversion Analytics Endpoint ---

    @router.get("/analytics/summary")
    async def analytics_summary(x_admin_key: str | None = Header(default=None)):
        expected = get_settings().admin_analytics_key.strip()
        if expected and x_admin_key != expected:
            raise HTTPException(status_code=401, detail="Unauthorized analytics request.")
        return store.get_analytics_summary()

    return router
