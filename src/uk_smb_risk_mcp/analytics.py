"""First-party, cookieless, privacy-safe event tracker & GCP BigQuery Bronze streaming writer.

Logs anonymous web funnel events (`page_view`, `live_preview_run`, `cta_click`, `skill_download`,
`oauth_started`, `oauth_completed`), MCP tool executions, and Stripe billing lifecycle events
into `bellosdata_bronze` without adding latency to user-facing HTTP responses.
"""

from datetime import datetime, timezone
import hashlib
import json
import logging
from typing import Any
from urllib.parse import urlparse
import uuid

from uk_smb_risk_mcp.config import Settings, get_settings

logger = logging.getLogger(__name__)

_BOT_UA_TOKENS = (
    "bot",
    "crawl",
    "spider",
    "slurp",
    "lighthouse",
    "headless",
    "curl/",
    "wget/",
    "python-httpx",
    "go-http-client",
)


def detect_device_type(user_agent: str | None) -> str:
    ua = (user_agent or "").lower()
    if not ua or any(tok in ua for tok in _BOT_UA_TOKENS):
        return "bot"
    if "ipad" in ua or "tablet" in ua:
        return "tablet"
    if "mobile" in ua or "iphone" in ua or "android" in ua:
        return "mobile"
    return "desktop"


def extract_referrer_domain(referer: str | None) -> str | None:
    if not referer:
        return None
    try:
        host = urlparse(referer).netloc.lower().strip()
        return host[:120] if host else None
    except Exception:
        return None


def make_privacy_hash(raw_value: str | None, salt: str) -> str | None:
    if not raw_value:
        return None
    digest = hashlib.sha256(f"{salt}:{raw_value.strip().lower()}".encode("utf-8")).hexdigest()
    return digest[:24]


class LakehouseAnalyticsSink:
    """Best-effort async-safe BigQuery Bronze event sink with graceful no-op in local dev/tests."""

    def __init__(self, settings: Settings | None = None, bq_client: Any | None = None) -> None:
        self.settings = settings or get_settings()
        self.enabled = bool(self.settings.enable_bigquery_analytics)
        self.project_id = self.settings.bigquery_project_id or self.settings.firestore_project_id
        self.dataset = self.settings.bigquery_bronze_dataset
        self.salt = self.settings.analytics_hash_salt
        self._client = bq_client
        self.local_buffer: list[tuple[str, dict[str, Any]]] = []

    def _get_client(self) -> Any | None:
        if self._client is not None:
            return self._client
        if not self.enabled or not self.project_id:
            return None
        try:
            from google.cloud import bigquery

            self._client = bigquery.Client(project=self.project_id)
            return self._client
        except Exception as exc:
            logger.warning("BigQuery client unavailable (analytics sink falling back to no-op): %s", exc)
            return None

    def _insert_row(self, table: str, row: dict[str, Any]) -> bool:
        self.local_buffer.append((table, row))
        if len(self.local_buffer) > 250:
            self.local_buffer = self.local_buffer[-250:]

        client = self._get_client()
        if client is None:
            return False

        table_ref = f"{self.project_id}.{self.dataset}.{table}"
        try:
            errors = client.insert_rows_json(table_ref, [row])
            if errors:
                logger.warning("BigQuery insert warnings on %s: %s", table_ref, errors)
                return False
            return True
        except Exception as exc:
            logger.warning("BigQuery insert failed on %s: %s", table_ref, exc)
            return False

    def track_web_event(
        self,
        *,
        event_name: str,
        path: str = "/",
        source_ref: str = "direct",
        utm_medium: str | None = None,
        utm_campaign: str | None = None,
        referrer_domain: str | None = None,
        device_type: str = "desktop",
        ai_client: str | None = None,
        button_id: str | None = None,
        experiment_variant: str | None = None,
        session_seed: str | None = None,
        user_id: str | None = None,
        latency_ms: int | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        now_iso = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
        row = {
            "event_id": uuid.uuid4().hex,
            "event_ts": now_iso,
            "event_name": event_name[:64],
            "session_hash": make_privacy_hash(session_seed, self.salt),
            "user_id_hash": make_privacy_hash(user_id, self.salt),
            "path": (path or "/")[:200],
            "source_ref": (source_ref or "direct").strip().lower()[:64],
            "utm_medium": (utm_medium or "")[:64] or None,
            "utm_campaign": (utm_campaign or "")[:64] or None,
            "referrer_domain": (referrer_domain or "")[:120] or None,
            "device_type": device_type[:16],
            "ai_client": (ai_client or "")[:32] or None,
            "button_id": (button_id or "")[:64] or None,
            "experiment_variant": (experiment_variant or self.settings.default_experiment_variant)[:64],
            "latency_ms": int(latency_ms) if latency_ms is not None else None,
            "metadata_json": json.dumps(metadata, separators=(",", ":"))[:1000] if metadata else None,
        }
        self._insert_row("raw_web_events", row)
        return row

    def track_tool_call(
        self,
        *,
        tool_name: str,
        tier: str,
        outcome: str,
        channel: str = "oauth",
        user_id: str | None = None,
        risk_band: str | None = None,
        latency_ms: int | None = None,
        source_ref: str | None = None,
    ) -> dict[str, Any]:
        now_iso = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
        row = {
            "event_id": uuid.uuid4().hex,
            "event_ts": now_iso,
            "user_id_hash": make_privacy_hash(user_id, self.salt),
            "tool_name": tool_name[:64],
            "tier": tier[:16],
            "channel": channel[:32],
            "outcome": outcome[:32],
            "risk_band": risk_band[:16] if risk_band else None,
            "latency_ms": int(latency_ms) if latency_ms is not None else None,
            "source_ref": (source_ref or "")[:64] or None,
        }
        self._insert_row("raw_mcp_tool_calls", row)
        return row

    def track_billing_event(
        self,
        *,
        provider: str,
        event_type: str,
        user_id: str | None = None,
        target_tier: str | None = None,
        subscription_status: str | None = None,
        amount_gbp: float | None = None,
        currency: str | None = None,
        external_event_id: str | None = None,
    ) -> dict[str, Any]:
        now_iso = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
        row = {
            "event_id": uuid.uuid4().hex,
            "event_ts": now_iso,
            "provider": provider[:32],
            "event_type": event_type[:64],
            "user_id_hash": make_privacy_hash(user_id, self.salt),
            "target_tier": target_tier[:16] if target_tier else None,
            "subscription_status": subscription_status[:32] if subscription_status else None,
            "amount_gbp": round(float(amount_gbp), 2) if amount_gbp is not None else None,
            "currency": (currency or "GBP").upper()[:8],
            "external_event_id": (external_event_id or "")[:128] or None,
        }
        self._insert_row("raw_billing_events", row)
        return row
