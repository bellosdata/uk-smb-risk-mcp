"""Merchant of Record (Lemon Squeezy & Paddle) HMAC-verified webhook endpoints.

Automatically flips users between `free` and `pro` tiers with zero manual admin work
while delegating global VAT, US sales tax, invoicing, and chargebacks to the MoR.
"""

from datetime import datetime, timezone
import hashlib
import hmac
import json
import logging
from typing import Any

from fastapi import APIRouter, BackgroundTasks, Header, HTTPException, Request

from uk_smb_risk_mcp.analytics import LakehouseAnalyticsSink
from uk_smb_risk_mcp.config import Settings, get_settings
from uk_smb_risk_mcp.tiers import FirestoreTierStore, TelemetryAndTierStore, TierName

logger = logging.getLogger(__name__)

_LS_UPGRADE_EVENTS = frozenset(
    {
        "order_created",
        "subscription_created",
        "subscription_resumed",
        "subscription_payment_success",
    }
)
_LS_DOWNGRADE_EVENTS = frozenset(
    {
        "subscription_expired",
        "order_refunded",
    }
)

_PADDLE_UPGRADE_EVENTS = frozenset(
    {
        "subscription.activated",
        "subscription.created",
        "subscription.resumed",
        "transaction.completed",
    }
)
_PADDLE_DOWNGRADE_EVENTS = frozenset(
    {
        "subscription.canceled",
        "subscription.past_due",
    }
)


def verify_lemonsqueezy_signature(raw_body: bytes, signature: str, secret: str) -> bool:
    """Verify Lemon Squeezy `X-Signature` hex HMAC-SHA256 header."""
    if not signature or not secret:
        return False
    expected = hmac.new(secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected.lower(), signature.strip().lower())


def verify_paddle_signature(
    raw_body: bytes,
    signature_header: str,
    secret: str,
    max_age_seconds: int = 300,
) -> bool:
    """Verify Paddle Billing v2 `Paddle-Signature` (`ts=...;h1=...`) header."""
    if not signature_header or not secret:
        return False

    parts: dict[str, str] = {}
    for segment in signature_header.split(";"):
        if "=" in segment:
            key, val = segment.split("=", 1)
            parts[key.strip()] = val.strip()

    ts = parts.get("ts")
    h1 = parts.get("h1")
    if not ts or not h1:
        return False

    try:
        ts_int = int(ts)
    except ValueError:
        return False

    now_ts = int(datetime.now(timezone.utc).timestamp())
    if abs(now_ts - ts_int) > max_age_seconds:
        return False

    signed_payload = f"{ts}:".encode("utf-8") + raw_body
    expected = hmac.new(secret.encode("utf-8"), signed_payload, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected.lower(), h1.lower())


def verify_stripe_signature(
    raw_body: bytes,
    signature_header: str,
    secret: str,
    max_age_seconds: int = 300,
) -> bool:
    """Verify official Stripe `Stripe-Signature` (`t=...,v1=...`) HMAC-SHA256 header."""
    if not signature_header or not secret:
        return False

    timestamp: str | None = None
    v1_signatures: list[str] = []
    for segment in signature_header.split(","):
        if "=" not in segment:
            continue
        key, val = segment.split("=", 1)
        k = key.strip()
        v = val.strip()
        if k == "t":
            timestamp = v
        elif k == "v1":
            v1_signatures.append(v.lower())

    if not timestamp or not v1_signatures:
        return False

    try:
        ts_int = int(timestamp)
    except ValueError:
        return False

    now_ts = int(datetime.now(timezone.utc).timestamp())
    if abs(now_ts - ts_int) > max_age_seconds:
        return False

    signed_payload = f"{timestamp}.".encode("utf-8") + raw_body
    expected = hmac.new(secret.encode("utf-8"), signed_payload, hashlib.sha256).hexdigest().lower()
    return any(hmac.compare_digest(expected, sig) for sig in v1_signatures)


def _extract_stripe_email(obj: dict[str, Any]) -> str | None:
    customer_details = obj.get("customer_details") or {}
    metadata = obj.get("metadata") or {}
    email = (
        customer_details.get("email")
        or obj.get("customer_email")
        or obj.get("receipt_email")
        or metadata.get("email")
    )
    return str(email).strip().lower() if email else None


def _extract_lemonsqueezy_email(payload: dict[str, Any]) -> str | None:
    attrs = (payload.get("data") or {}).get("attributes") or {}
    custom = (payload.get("meta") or {}).get("custom_data") or {}
    email = attrs.get("user_email") or custom.get("email")
    return str(email).strip().lower() if email else None


def _extract_paddle_email(payload: dict[str, Any]) -> str | None:
    data = payload.get("data") or {}
    custom = data.get("custom_data") or {}
    customer = data.get("customer") or {}
    email = custom.get("email") or customer.get("email") or data.get("customer_email")
    return str(email).strip().lower() if email else None


def create_webhook_router(
    store: TelemetryAndTierStore | FirestoreTierStore,
    settings: Settings | None = None,
    analytics: LakehouseAnalyticsSink | None = None,
) -> APIRouter:
    """Create `/webhooks/lemonsqueezy` and `/webhooks/paddle` routers."""
    router = APIRouter(prefix="/webhooks", tags=["billing-webhooks"])

    @router.post("/lemonsqueezy")
    async def lemonsqueezy_webhook(
        request: Request,
        x_signature: str | None = Header(default=None),
        x_event_name: str | None = Header(default=None),
    ):
        cfg = settings or get_settings()
        secret = cfg.lemonsqueezy_webhook_secret.strip()
        if not secret:
            raise HTTPException(status_code=503, detail="Lemon Squeezy webhook secret is not configured.")

        raw_body = await request.body()
        if not verify_lemonsqueezy_signature(raw_body, x_signature or "", secret):
            raise HTTPException(status_code=401, detail="Invalid Lemon Squeezy webhook signature.")

        try:
            payload = json.loads(raw_body.decode("utf-8"))
        except Exception as exc:
            raise HTTPException(status_code=400, detail="Malformed JSON payload.") from exc

        event_name = (x_event_name or (payload.get("meta") or {}).get("event_name") or "").strip().lower()
        email = _extract_lemonsqueezy_email(payload)
        external_id = str((payload.get("data") or {}).get("id") or "")

        if not email:
            return {"status": "ignored", "reason": "no_email_in_payload", "event": event_name}

        target_tier: TierName | None = None
        if event_name in _LS_UPGRADE_EVENTS:
            target_tier = "pro"
        elif event_name in _LS_DOWNGRADE_EVENTS:
            target_tier = "free"
        elif event_name == "subscription_updated":
            sub_status = str(((payload.get("data") or {}).get("attributes") or {}).get("status", "")).lower()
            if sub_status in {"active", "on_trial"}:
                target_tier = "pro"
            elif sub_status in {"expired", "unpaid"}:
                target_tier = "free"

        if target_tier is None:
            return {"status": "ignored", "event": event_name}

        user_id = store.upsert_user_tier(
            email=email,
            tier=target_tier,
            provider="lemonsqueezy",
            event_type=event_name,
            external_id=external_id or None,
        )
        logger.info("Lemon Squeezy webhook %s -> user=%s tier=%s", event_name, user_id, target_tier)
        return {"status": "processed", "provider": "lemonsqueezy", "user_id": user_id, "tier": target_tier}

    @router.post("/paddle")
    async def paddle_webhook(
        request: Request,
        paddle_signature: str | None = Header(default=None),
    ):
        cfg = settings or get_settings()
        secret = cfg.paddle_webhook_secret.strip()
        if not secret:
            raise HTTPException(status_code=503, detail="Paddle webhook secret is not configured.")

        raw_body = await request.body()
        if not verify_paddle_signature(raw_body, paddle_signature or "", secret):
            raise HTTPException(status_code=401, detail="Invalid Paddle webhook signature.")

        try:
            payload = json.loads(raw_body.decode("utf-8"))
        except Exception as exc:
            raise HTTPException(status_code=400, detail="Malformed JSON payload.") from exc

        event_type = str(payload.get("event_type") or "").strip().lower()
        email = _extract_paddle_email(payload)
        external_id = str(payload.get("event_id") or (payload.get("data") or {}).get("id") or "")

        if not email:
            return {"status": "ignored", "reason": "no_email_in_payload", "event": event_type}

        target_tier: TierName | None = None
        if event_type in _PADDLE_UPGRADE_EVENTS:
            target_tier = "pro"
        elif event_type in _PADDLE_DOWNGRADE_EVENTS:
            target_tier = "free"

        if target_tier is None:
            return {"status": "ignored", "event": event_type}

        user_id = store.upsert_user_tier(
            email=email,
            tier=target_tier,
            provider="paddle",
            event_type=event_type,
            external_id=external_id or None,
        )
        logger.info("Paddle webhook %s -> user=%s tier=%s", event_type, user_id, target_tier)
        return {"status": "processed", "provider": "paddle", "user_id": user_id, "tier": target_tier}

    @router.post("/stripe")
    async def stripe_webhook(
        request: Request,
        background_tasks: BackgroundTasks,
        stripe_signature: str | None = Header(default=None),
    ):
        cfg = settings or get_settings()
        secret = cfg.stripe_webhook_secret.strip()
        if not secret:
            raise HTTPException(status_code=503, detail="Stripe webhook secret is not configured.")

        raw_body = await request.body()
        if not verify_stripe_signature(raw_body, stripe_signature or "", secret):
            raise HTTPException(status_code=401, detail="Invalid Stripe webhook signature.")

        try:
            payload = json.loads(raw_body.decode("utf-8"))
        except Exception as exc:
            raise HTTPException(status_code=400, detail="Malformed JSON payload.") from exc

        event_type = str(payload.get("type") or "").strip().lower()
        obj = (payload.get("data") or {}).get("object") or {}
        email = _extract_stripe_email(obj)
        external_id = str(payload.get("id") or obj.get("id") or "")

        if not email:
            return {"status": "ignored", "reason": "no_email_in_payload", "event": event_type}

        target_tier: TierName | None = None
        if event_type == "checkout.session.completed":
            payment_status = str(obj.get("payment_status") or "paid").lower()
            if payment_status in {"paid", "no_payment_required"}:
                target_tier = "pro"
        elif event_type in {"customer.subscription.created", "customer.subscription.updated"}:
            sub_status = str(obj.get("status") or "").lower()
            if sub_status in {"active", "trialing"}:
                target_tier = "pro"
            elif sub_status in {"canceled", "unpaid", "incomplete_expired"}:
                target_tier = "free"
        elif event_type in {"customer.subscription.deleted", "invoice.payment_failed"}:
            target_tier = "free"

        if target_tier is None:
            return {"status": "ignored", "event": event_type}

        user_id = store.upsert_user_tier(
            email=email,
            tier=target_tier,
            provider="stripe",
            event_type=event_type,
            external_id=external_id or None,
        )
        if analytics is not None:
            raw_amt = obj.get("amount_total") or obj.get("amount_paid") or 0
            currency = str(obj.get("currency") or "gbp").upper()
            amt_gbp = round(float(raw_amt) / 100.0, 2) if raw_amt else 0.0
            sub_status = str(obj.get("status") or ("active" if target_tier == "pro" else "canceled")).lower()
            background_tasks.add_task(
                analytics.track_billing_event,
                provider="stripe",
                event_type=event_type,
                user_id=user_id,
                target_tier=target_tier,
                subscription_status=sub_status,
                amount_gbp=amt_gbp,
                currency=currency,
                external_event_id=external_id or None,
            )
        logger.info("Stripe webhook %s -> user=%s tier=%s", event_name if "event_name" in locals() else event_type, user_id, target_tier)
        return {"status": "processed", "provider": "stripe", "user_id": user_id, "tier": target_tier}

    return router
