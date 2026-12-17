"""Tests for Lemon Squeezy & Paddle HMAC-verified Merchant of Record webhooks."""

from datetime import datetime, timezone
import hashlib
import hmac
import json

from fastapi.testclient import TestClient

from uk_smb_risk_mcp.config import Settings
from uk_smb_risk_mcp.server import create_asgi_app
from uk_smb_risk_mcp.tiers import TelemetryAndTierStore


def _sign_lemonsqueezy(body: bytes, secret: str) -> str:
    return hmac.new(secret.encode("utf-8"), body, hashlib.sha256).hexdigest()


def _sign_paddle(body: bytes, secret: str, ts: int | None = None) -> str:
    timestamp = ts if ts is not None else int(datetime.now(timezone.utc).timestamp())
    signed = f"{timestamp}:".encode("utf-8") + body
    sig = hmac.new(secret.encode("utf-8"), signed, hashlib.sha256).hexdigest()
    return f"ts={timestamp};h1={sig}"


def test_lemonsqueezy_webhook_signature_and_tier_lifecycle(tmp_path):
    secret = "ls_test_secret_999"
    store = TelemetryAndTierStore(db_path=tmp_path / "ls.db")
    settings = Settings(lemonsqueezy_webhook_secret=secret)
    app = create_asgi_app(tier_store=store, settings=settings)

    create_payload = json.dumps(
        {
            "meta": {"event_name": "subscription_created"},
            "data": {
                "id": "sub_ls_101",
                "attributes": {"user_email": "buyer@ukbuilder.co.uk", "status": "active"},
            },
        }
    ).encode("utf-8")

    with TestClient(app) as client:
        # 1. Invalid signature is rejected with HTTP 401
        bad = client.post(
            "/webhooks/lemonsqueezy",
            content=create_payload,
            headers={"X-Signature": "deadbeef", "X-Event-Name": "subscription_created"},
        )
        assert bad.status_code == 401

        # 2. Valid signature pre-provisions buyer as Pro (even before OAuth login!)
        ok = client.post(
            "/webhooks/lemonsqueezy",
            content=create_payload,
            headers={
                "X-Signature": _sign_lemonsqueezy(create_payload, secret),
                "X-Event-Name": "subscription_created",
            },
        )
        assert ok.status_code == 200
        assert ok.json()["tier"] == "pro"

        # Confirm OAuth lookup picks up pre-provisioned Pro tier immediately
        _, tier = store.get_or_create_user_by_email("buyer@ukbuilder.co.uk")
        assert tier == "pro"

        # 3. Expiration webhook cleanly downgrades back to Free
        expire_payload = json.dumps(
            {
                "meta": {"event_name": "subscription_expired"},
                "data": {
                    "id": "sub_ls_101",
                    "attributes": {"user_email": "buyer@ukbuilder.co.uk", "status": "expired"},
                },
            }
        ).encode("utf-8")
        exp = client.post(
            "/webhooks/lemonsqueezy",
            content=expire_payload,
            headers={
                "X-Signature": _sign_lemonsqueezy(expire_payload, secret),
                "X-Event-Name": "subscription_expired",
            },
        )
        assert exp.status_code == 200
        assert exp.json()["tier"] == "free"
        _, downgraded = store.get_or_create_user_by_email("buyer@ukbuilder.co.uk")
        assert downgraded == "free"

        # 4. Analytics logs billing event count
        summary = client.get("/analytics/summary").json()
        assert summary["billing_events_by_provider"]["lemonsqueezy"] == 2


def test_paddle_webhook_signature_replay_and_upgrade(tmp_path):
    secret = "pdl_ntfset_test_secret_123"
    store = TelemetryAndTierStore(db_path=tmp_path / "paddle.db")
    settings = Settings(paddle_webhook_secret=secret)
    app = create_asgi_app(tier_store=store, settings=settings)

    payload = json.dumps(
        {
            "event_id": "evt_01",
            "event_type": "subscription.activated",
            "data": {
                "id": "sub_pad_01",
                "custom_data": {"email": "ops@dentalfirm.co.uk"},
            },
        }
    ).encode("utf-8")

    with TestClient(app) as client:
        # 1. Stale timestamp (>5 min old) rejected to prevent replay attacks
        stale_sig = _sign_paddle(payload, secret, ts=1000000000)
        stale_resp = client.post(
            "/webhooks/paddle",
            content=payload,
            headers={"Paddle-Signature": stale_sig},
        )
        assert stale_resp.status_code == 401

        # 2. Valid fresh signature upgrades account to Pro
        valid_sig = _sign_paddle(payload, secret)
        ok_resp = client.post(
            "/webhooks/paddle",
            content=payload,
            headers={"Paddle-Signature": valid_sig},
        )
        assert ok_resp.status_code == 200
        assert ok_resp.json()["tier"] == "pro"
        _, tier = store.get_or_create_user_by_email("ops@dentalfirm.co.uk")
        assert tier == "pro"


def test_stripe_webhook_signature_checkout_and_cancel(tmp_path):
    secret = "whsec_test_stripe_secret_789"
    store = TelemetryAndTierStore(db_path=tmp_path / "stripe.db")
    settings = Settings(stripe_webhook_secret=secret)
    app = create_asgi_app(tier_store=store, settings=settings)

    checkout_payload = json.dumps(
        {
            "id": "evt_test_1",
            "type": "checkout.session.completed",
            "data": {
                "object": {
                    "id": "cs_test_123",
                    "payment_status": "paid",
                    "customer_details": {"email": "director@ukfirm.co.uk"},
                }
            },
        }
    ).encode("utf-8")

    now_ts = int(datetime.now(timezone.utc).timestamp())
    sig_valid = hmac.new(
        secret.encode("utf-8"),
        f"{now_ts}.".encode("utf-8") + checkout_payload,
        hashlib.sha256,
    ).hexdigest()

    with TestClient(app) as client:
        # 1. Invalid signature -> 401
        bad = client.post(
            "/webhooks/stripe",
            content=checkout_payload,
            headers={"Stripe-Signature": f"t={now_ts},v1=deadbeef"},
        )
        assert bad.status_code == 401

        # 2. Valid checkout.session.completed -> pre-provisions Pro tier
        ok = client.post(
            "/webhooks/stripe",
            content=checkout_payload,
            headers={"Stripe-Signature": f"t={now_ts},v1={sig_valid}"},
        )
        assert ok.status_code == 200
        assert ok.json()["tier"] == "pro"
        _, upgraded = store.get_or_create_user_by_email("director@ukfirm.co.uk")
        assert upgraded == "pro"

        # 3. Subscription deleted -> downgrades cleanly to Free
        del_payload = json.dumps(
            {
                "id": "evt_test_2",
                "type": "customer.subscription.deleted",
                "data": {"object": {"id": "sub_123", "customer_email": "director@ukfirm.co.uk"}},
            }
        ).encode("utf-8")
        sig_del = hmac.new(
            secret.encode("utf-8"),
            f"{now_ts}.".encode("utf-8") + del_payload,
            hashlib.sha256,
        ).hexdigest()
        down = client.post(
            "/webhooks/stripe",
            content=del_payload,
            headers={"Stripe-Signature": f"t={now_ts},v1={sig_del}"},
        )
        assert down.status_code == 200
        assert down.json()["tier"] == "free"
        _, downgraded = store.get_or_create_user_by_email("director@ukfirm.co.uk")
        assert downgraded == "free"
