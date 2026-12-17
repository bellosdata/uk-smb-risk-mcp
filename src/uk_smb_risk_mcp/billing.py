"""Apify Pay-Per-Event (PPE) billing helper with multi-tenant ContextVar request_id support."""

from contextvars import ContextVar
import logging
from typing import Any

from uk_smb_risk_mcp.config import get_settings

logger = logging.getLogger(__name__)

# Populated by ASGI middleware on every incoming HTTP request from X-Actor-Request-ID
current_request_id: ContextVar[str | None] = ContextVar("current_request_id", default=None)


class BillingResult:
    def __init__(self, charged: bool, count: int = 0, limit_reached: bool = False) -> None:
        self.charged = charged
        self.count = count
        self.limit_reached = limit_reached


async def charge_ppe_event(event_name: str, count: int = 1) -> BillingResult:
    """Charge an Apify Pay-Per-Event billable event safely.

    - In Apify Standby multi-tenant mode, passes `request_id` from `X-Actor-Request-ID`.
    - In local dev mode (outside Apify runtime or billing disabled), logs and returns no-op.
    """
    if count <= 0:
        return BillingResult(charged=False, count=0, limit_reached=False)

    settings = get_settings()
    if not settings.enable_apify_billing:
        return BillingResult(charged=False, count=count, limit_reached=False)

    try:
        from apify import Actor  # Imported lazily so unit tests run cleanly without Apify init
    except ImportError:
        logger.debug("apify package not installed; skipping PPE charge for %s", event_name)
        return BillingResult(charged=False, count=count, limit_reached=False)

    if not getattr(Actor, "_is_initialized", False):
        logger.debug("Apify Actor not initialized (local mode); skipping charge %s x%d", event_name, count)
        return BillingResult(charged=False, count=count, limit_reached=False)

    request_id = current_request_id.get()
    kwargs: dict[str, Any] = {"event_name": event_name, "count": count}
    if request_id:
        kwargs["request_id"] = request_id

    try:
        result = await Actor.charge(**kwargs)
        limit_reached = bool(getattr(result, "event_charge_limit_reached", False))
        return BillingResult(charged=True, count=count, limit_reached=limit_reached)
    except Exception as exc:
        logger.warning("Apify Actor.charge(%s, count=%d) failed: %s", event_name, count, exc)
        return BillingResult(charged=False, count=0, limit_reached=False)
