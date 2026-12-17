"""Freemium usage gating, compliant Soft-Stop upgrade payloads, OAuth tokens, and install telemetry."""

from contextvars import ContextVar
from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
from pathlib import Path
import secrets
import sqlite3
from typing import Any, Literal

from uk_smb_risk_mcp.config import Settings, get_settings

TierName = Literal["free", "pro"]

PRO_ONLY_TOOLS = frozenset(
    {
        "scan_distressed_smbs",
        "scan_hygiene_compliance_triggers",
        "batch_vet_uk_companies",
    }
)


@dataclass(frozen=True)
class CallerContext:
    user_id: str = "anonymous"
    tier: TierName = "free"
    channel: str = "direct"  # "apify", "oauth", "api_key", "direct", "stdio"


# Populated per-request by ASGI middleware (defaults to local/stdio Pro-unlocked dev context)
current_caller: ContextVar[CallerContext] = ContextVar(
    "current_caller",
    default=CallerContext(user_id="local-dev", tier="pro", channel="stdio"),
)


def _current_month_key() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m")


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _hash_secret(raw: str) -> str:
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


class TelemetryAndTierStore:
    """Lightweight SQLite store for freemium quotas, OAuth tokens, and social-channel skill installs."""

    def __init__(self, db_path: str | Path | None = None) -> None:
        settings = get_settings()
        target = Path(db_path or settings.telemetry_db_path)
        if str(target) != ":memory:":
            target.parent.mkdir(parents=True, exist_ok=True)
        self._db_path = str(target)
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self._db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS users (
                    user_id TEXT PRIMARY KEY,
                    email TEXT UNIQUE,
                    tier TEXT NOT NULL DEFAULT 'free',
                    source_ref TEXT DEFAULT 'direct',
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS oauth_codes (
                    code TEXT PRIMARY KEY,
                    user_id TEXT NOT NULL,
                    client_id TEXT,
                    redirect_uri TEXT NOT NULL,
                    code_challenge TEXT,
                    code_challenge_method TEXT,
                    expires_at REAL NOT NULL
                );

                CREATE TABLE IF NOT EXISTS access_tokens (
                    token_hash TEXT PRIMARY KEY,
                    user_id TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS usage_events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id TEXT NOT NULL,
                    month_key TEXT NOT NULL,
                    tool_name TEXT NOT NULL,
                    tier TEXT NOT NULL,
                    outcome TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS install_events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    skill_name TEXT NOT NULL,
                    source_ref TEXT NOT NULL,
                    ai_client TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS billing_events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    provider TEXT NOT NULL,
                    event_type TEXT NOT NULL,
                    external_id TEXT,
                    email TEXT NOT NULL,
                    resulting_tier TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                """
            )

    # --- User & Hosted OAuth Management (Zero Raw Tokens for Non-Technical Users) ---

    def get_or_create_user_by_email(self, email: str, source_ref: str = "direct") -> tuple[str, TierName]:
        clean_email = email.strip().lower()
        with self._connect() as conn:
            row = conn.execute(
                "SELECT user_id, tier FROM users WHERE email = ?", (clean_email,)
            ).fetchone()
            if row:
                return str(row["user_id"]), row["tier"]  # type: ignore[return-value]

            user_id = f"usr_{secrets.token_hex(8)}"
            conn.execute(
                "INSERT INTO users (user_id, email, tier, source_ref, created_at) VALUES (?, ?, 'free', ?, ?)",
                (user_id, clean_email, source_ref.strip().lower() or "direct", _utc_now_iso()),
            )
            return user_id, "free"

    def set_user_tier(self, email: str, tier: TierName) -> bool:
        clean_email = email.strip().lower()
        with self._connect() as conn:
            cur = conn.execute(
                "UPDATE users SET tier = ? WHERE email = ?", (tier, clean_email)
            )
            return cur.rowcount > 0

    def upsert_user_tier(
        self,
        *,
        email: str,
        tier: TierName,
        provider: str,
        event_type: str,
        external_id: str | None = None,
    ) -> str:
        """Create or update a user's subscription tier and record an auditable billing event.

        Pre-provisions paid users cleanly even if they complete checkout before their first OAuth login.
        """
        clean_email = email.strip().lower()
        now_iso = _utc_now_iso()
        with self._connect() as conn:
            row = conn.execute(
                "SELECT user_id FROM users WHERE email = ?", (clean_email,)
            ).fetchone()
            if row:
                user_id = str(row["user_id"])
                conn.execute(
                    "UPDATE users SET tier = ? WHERE user_id = ?", (tier, user_id)
                )
            else:
                user_id = f"usr_{secrets.token_hex(8)}"
                conn.execute(
                    "INSERT INTO users (user_id, email, tier, source_ref, created_at) VALUES (?, ?, ?, ?, ?)",
                    (user_id, clean_email, tier, f"checkout:{provider}", now_iso),
                )

            conn.execute(
                """
                INSERT INTO billing_events
                (provider, event_type, external_id, email, resulting_tier, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (provider, event_type, external_id, clean_email, tier, now_iso),
            )
            return user_id

    def create_oauth_code(
        self,
        *,
        user_id: str,
        redirect_uri: str,
        client_id: str | None = None,
        code_challenge: str | None = None,
        code_challenge_method: str | None = None,
        ttl_seconds: int = 300,
    ) -> str:
        code = f"bd_code_{secrets.token_urlsafe(24)}"
        expires_at = datetime.now(timezone.utc).timestamp() + ttl_seconds
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO oauth_codes
                (code, user_id, client_id, redirect_uri, code_challenge, code_challenge_method, expires_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (code, user_id, client_id, redirect_uri, code_challenge, code_challenge_method, expires_at),
            )
        return code

    def exchange_oauth_code(
        self,
        *,
        code: str,
        redirect_uri: str,
        code_verifier: str | None = None,
    ) -> tuple[str, str] | None:
        """Validate authorization code (+ optional PKCE S256) and mint a hosted Bearer token."""
        now_ts = datetime.now(timezone.utc).timestamp()
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM oauth_codes WHERE code = ?", (code,)
            ).fetchone()
            if not row:
                return None
            # Single-use authorization code
            conn.execute("DELETE FROM oauth_codes WHERE code = ?", (code,))

            if float(row["expires_at"]) < now_ts:
                return None
            if str(row["redirect_uri"]) != redirect_uri:
                return None

            challenge = row["code_challenge"]
            method = (row["code_challenge_method"] or "plain").upper()
            if challenge:
                if not code_verifier:
                    return None
                if method == "S256":
                    import base64

                    digest = hashlib.sha256(code_verifier.encode("ascii")).digest()
                    computed = base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")
                    if computed != challenge:
                        return None
                elif code_verifier != challenge:
                    return None

            user_id = str(row["user_id"])
            raw_token = f"bd_live_{secrets.token_urlsafe(32)}"
            conn.execute(
                "INSERT INTO access_tokens (token_hash, user_id, created_at) VALUES (?, ?, ?)",
                (_hash_secret(raw_token), user_id, _utc_now_iso()),
            )
            return raw_token, user_id

    def resolve_bearer_token(self, raw_token: str, settings: Settings | None = None) -> CallerContext | None:
        cfg = settings or get_settings()
        if raw_token in cfg.pro_token_set:
            return CallerContext(user_id=f"key_{_hash_secret(raw_token)[:10]}", tier="pro", channel="api_key")

        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT u.user_id, u.tier
                FROM access_tokens t
                JOIN users u ON u.user_id = t.user_id
                WHERE t.token_hash = ?
                """,
                (_hash_secret(raw_token),),
            ).fetchone()
            if not row:
                return None
            return CallerContext(
                user_id=str(row["user_id"]),
                tier=row["tier"],  # type: ignore[arg-type]
                channel="oauth",
            )

    # --- Monthly Quota & Soft-Stop Metering ---

    def count_monthly_allowed_calls(self, user_id: str, tool_name: str, month_key: str | None = None) -> int:
        mk = month_key or _current_month_key()
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT COUNT(*) AS cnt
                FROM usage_events
                WHERE user_id = ? AND month_key = ? AND tool_name = ? AND outcome = 'allowed'
                """,
                (user_id, mk, tool_name),
            ).fetchone()
            return int(row["cnt"]) if row else 0

    def record_usage(self, *, user_id: str, tool_name: str, tier: TierName, outcome: str) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO usage_events (user_id, month_key, tool_name, tier, outcome, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (user_id, _current_month_key(), tool_name, tier, outcome, _utc_now_iso()),
            )

    def record_skill_install(self, *, skill_name: str, source_ref: str = "direct", ai_client: str = "unknown") -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO install_events (skill_name, source_ref, ai_client, created_at)
                VALUES (?, ?, ?, ?)
                """,
                (
                    skill_name.strip() or "uk-supplier-kyb-check",
                    source_ref.strip().lower() or "direct",
                    ai_client.strip().lower() or "unknown",
                    _utc_now_iso(),
                ),
            )

    def get_analytics_summary(self) -> dict[str, Any]:
        """Return funnel conversion & social-channel install metrics for founder review."""
        with self._connect() as conn:
            installs_by_source = {
                str(r["source_ref"]): int(r["cnt"])
                for r in conn.execute(
                    "SELECT source_ref, COUNT(*) AS cnt FROM install_events GROUP BY source_ref ORDER BY cnt DESC"
                ).fetchall()
            }
            installs_by_client = {
                str(r["ai_client"]): int(r["cnt"])
                for r in conn.execute(
                    "SELECT ai_client, COUNT(*) AS cnt FROM install_events GROUP BY ai_client ORDER BY cnt DESC"
                ).fetchall()
            }
            users_by_tier = {
                str(r["tier"]): int(r["cnt"])
                for r in conn.execute("SELECT tier, COUNT(*) AS cnt FROM users GROUP BY tier").fetchall()
            }
            usage_by_outcome = {
                str(r["outcome"]): int(r["cnt"])
                for r in conn.execute("SELECT outcome, COUNT(*) AS cnt FROM usage_events GROUP BY outcome").fetchall()
            }
            billing_by_provider = {
                str(r["provider"]): int(r["cnt"])
                for r in conn.execute("SELECT provider, COUNT(*) AS cnt FROM billing_events GROUP BY provider").fetchall()
            }
        return {
            "generated_at_utc": _utc_now_iso(),
            "total_skill_installs": sum(installs_by_source.values()),
            "installs_by_social_source": installs_by_source,
            "installs_by_ai_client": installs_by_client,
            "registered_users_by_tier": users_by_tier,
            "tool_calls_by_outcome": usage_by_outcome,
            "billing_events_by_provider": billing_by_provider,
        }


class FirestoreTierStore:
    """Persistent Google Cloud Firestore Native store for Cloud Run (free tier: 50k reads/20k writes daily).

    Uses O(1) document lookups and atomic Increment counters so Pro subscriptions, OAuth tokens,
    monthly quotas, and social-channel install analytics survive Cloud Run scale-to-zero cleanly.
    """

    def __init__(self, client: Any | None = None, project_id: str | None = None) -> None:
        if client is not None:
            self._db = client
        else:
            from google.cloud import firestore

            cfg = get_settings()
            proj = (project_id or cfg.firestore_project_id or "").strip() or None
            self._db = firestore.Client(project=proj)

    @staticmethod
    def _inc(amount: int = 1) -> Any:
        try:
            from google.cloud import firestore

            return firestore.Increment(amount)
        except ImportError:
            return amount

    @staticmethod
    def _email_key(email: str) -> str:
        return _hash_secret(email.strip().lower())

    @staticmethod
    def _safe_field(name: str) -> str:
        cleaned = "".join(c if c.isalnum() or c in {"_", "-"} else "_" for c in name.strip().lower())
        return cleaned or "unknown"

    def _bump_analytics(self, field_path: str, delta: int = 1) -> None:
        ref = self._db.collection("analytics_summary").document("global")
        ref.set({field_path: self._inc(delta), "updated_at_utc": _utc_now_iso()}, merge=True)

    def get_or_create_user_by_email(self, email: str, source_ref: str = "direct") -> tuple[str, TierName]:
        clean_email = email.strip().lower()
        doc_ref = self._db.collection("users").document(self._email_key(clean_email))
        snap = doc_ref.get()
        if snap.exists:
            data = snap.to_dict() or {}
            return str(data["user_id"]), data.get("tier", "free")

        user_id = f"usr_{secrets.token_hex(8)}"
        doc_ref.set(
            {
                "user_id": user_id,
                "email": clean_email,
                "tier": "free",
                "source_ref": source_ref.strip().lower() or "direct",
                "created_at": _utc_now_iso(),
            }
        )
        return user_id, "free"

    def set_user_tier(self, email: str, tier: TierName) -> bool:
        clean_email = email.strip().lower()
        doc_ref = self._db.collection("users").document(self._email_key(clean_email))
        snap = doc_ref.get()
        if not snap.exists:
            return False
        doc_ref.update({"tier": tier, "updated_at": _utc_now_iso()})
        return True

    def upsert_user_tier(
        self,
        *,
        email: str,
        tier: TierName,
        provider: str,
        event_type: str,
        external_id: str | None = None,
    ) -> str:
        clean_email = email.strip().lower()
        now_iso = _utc_now_iso()
        doc_ref = self._db.collection("users").document(self._email_key(clean_email))
        snap = doc_ref.get()
        if snap.exists:
            data = snap.to_dict() or {}
            user_id = str(data["user_id"])
            doc_ref.update({"tier": tier, "updated_at": now_iso})
        else:
            user_id = f"usr_{secrets.token_hex(8)}"
            doc_ref.set(
                {
                    "user_id": user_id,
                    "email": clean_email,
                    "tier": tier,
                    "source_ref": f"checkout:{provider}",
                    "created_at": now_iso,
                    "updated_at": now_iso,
                }
            )

        self._db.collection("billing_events").add(
            {
                "provider": provider,
                "event_type": event_type,
                "external_id": external_id,
                "email": clean_email,
                "user_id": user_id,
                "resulting_tier": tier,
                "created_at": now_iso,
            }
        )
        self._bump_analytics(f"billing_provider_{self._safe_field(provider)}", 1)
        return user_id

    def create_oauth_code(
        self,
        *,
        user_id: str,
        redirect_uri: str,
        client_id: str | None = None,
        code_challenge: str | None = None,
        code_challenge_method: str | None = None,
        ttl_seconds: int = 300,
    ) -> str:
        code = f"bd_code_{secrets.token_urlsafe(24)}"
        expires_at = datetime.now(timezone.utc).timestamp() + ttl_seconds
        self._db.collection("oauth_codes").document(code).set(
            {
                "code": code,
                "user_id": user_id,
                "client_id": client_id,
                "redirect_uri": redirect_uri,
                "code_challenge": code_challenge,
                "code_challenge_method": code_challenge_method,
                "expires_at": expires_at,
            }
        )
        return code

    def exchange_oauth_code(
        self,
        *,
        code: str,
        redirect_uri: str,
        code_verifier: str | None = None,
    ) -> tuple[str, str] | None:
        now_ts = datetime.now(timezone.utc).timestamp()
        doc_ref = self._db.collection("oauth_codes").document(code)
        snap = doc_ref.get()
        if not snap.exists:
            return None
        row = snap.to_dict() or {}
        doc_ref.delete()  # Single-use authorization code

        if float(row.get("expires_at", 0)) < now_ts:
            return None
        if str(row.get("redirect_uri", "")) != redirect_uri:
            return None

        challenge = row.get("code_challenge")
        method = str(row.get("code_challenge_method") or "plain").upper()
        if challenge:
            if not code_verifier:
                return None
            if method == "S256":
                import base64

                digest = hashlib.sha256(code_verifier.encode("ascii")).digest()
                computed = base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")
                if computed != challenge:
                    return None
            elif code_verifier != challenge:
                return None

        user_id = str(row["user_id"])
        raw_token = f"bd_live_{secrets.token_urlsafe(32)}"
        self._db.collection("access_tokens").document(_hash_secret(raw_token)).set(
            {
                "user_id": user_id,
                "created_at": _utc_now_iso(),
            }
        )
        return raw_token, user_id

    def resolve_bearer_token(self, raw_token: str, settings: Settings | None = None) -> CallerContext | None:
        cfg = settings or get_settings()
        if raw_token in cfg.pro_token_set:
            return CallerContext(user_id=f"key_{_hash_secret(raw_token)[:10]}", tier="pro", channel="api_key")

        tok_snap = self._db.collection("access_tokens").document(_hash_secret(raw_token)).get()
        if not tok_snap.exists:
            return None
        user_id = str((tok_snap.to_dict() or {}).get("user_id", ""))
        if not user_id:
            return None

        matches = list(self._db.collection("users").where("user_id", "==", user_id).limit(1).stream())
        if not matches:
            return None
        tier = str((matches[0].to_dict() or {}).get("tier", "free"))
        return CallerContext(user_id=user_id, tier=tier, channel="oauth")  # type: ignore[arg-type]

    def count_monthly_allowed_calls(self, user_id: str, tool_name: str, month_key: str | None = None) -> int:
        mk = month_key or _current_month_key()
        doc_id = f"{self._safe_field(user_id)}__{mk}__{self._safe_field(tool_name)}"
        snap = self._db.collection("usage_counters").document(doc_id).get()
        if not snap.exists:
            return 0
        return int((snap.to_dict() or {}).get("allowed", 0))

    def record_usage(self, *, user_id: str, tool_name: str, tier: TierName, outcome: str) -> None:
        mk = _current_month_key()
        doc_id = f"{self._safe_field(user_id)}__{mk}__{self._safe_field(tool_name)}"
        safe_outcome = self._safe_field(outcome)
        self._db.collection("usage_counters").document(doc_id).set(
            {
                "user_id": user_id,
                "month_key": mk,
                "tool_name": tool_name,
                "tier": tier,
                safe_outcome: self._inc(1),
                "updated_at": _utc_now_iso(),
            },
            merge=True,
        )
        self._bump_analytics(f"usage_outcome_{safe_outcome}", 1)

    def record_skill_install(self, *, skill_name: str, source_ref: str = "direct", ai_client: str = "unknown") -> None:
        src = self._safe_field(source_ref or "direct")
        cli = self._safe_field(ai_client or "unknown")
        self._db.collection("install_events").add(
            {
                "skill_name": skill_name.strip() or "uk-supplier-kyb-check",
                "source_ref": src,
                "ai_client": cli,
                "created_at": _utc_now_iso(),
            }
        )
        self._bump_analytics(f"installs_source_{src}", 1)
        self._bump_analytics(f"installs_client_{cli}", 1)

    def get_analytics_summary(self) -> dict[str, Any]:
        snap = self._db.collection("analytics_summary").document("global").get()
        raw = snap.to_dict() if snap.exists else {}
        raw = raw or {}

        installs_source = {
            k.removeprefix("installs_source_"): int(v)
            for k, v in raw.items()
            if k.startswith("installs_source_")
        }
        installs_client = {
            k.removeprefix("installs_client_"): int(v)
            for k, v in raw.items()
            if k.startswith("installs_client_")
        }
        usage_outcome = {
            k.removeprefix("usage_outcome_"): int(v)
            for k, v in raw.items()
            if k.startswith("usage_outcome_")
        }
        billing_provider = {
            k.removeprefix("billing_provider_"): int(v)
            for k, v in raw.items()
            if k.startswith("billing_provider_")
        }
        return {
            "storage_backend": "firestore",
            "generated_at_utc": _utc_now_iso(),
            "total_skill_installs": sum(installs_source.values()),
            "installs_by_social_source": installs_source,
            "installs_by_ai_client": installs_client,
            "tool_calls_by_outcome": usage_outcome,
            "billing_events_by_provider": billing_provider,
        }


def create_tier_store(settings: Settings | None = None) -> TelemetryAndTierStore | FirestoreTierStore:
    """Factory selecting Firestore on Cloud Run (`STORAGE_BACKEND=firestore`) or SQLite locally."""
    cfg = settings or get_settings()
    if cfg.storage_backend.strip().lower() == "firestore":
        return FirestoreTierStore(project_id=cfg.firestore_project_id or None)
    return TelemetryAndTierStore(db_path=cfg.telemetry_db_path)


def check_freemium_gate(
    *,
    tool_name: str,
    store: TelemetryAndTierStore | FirestoreTierStore,
    settings: Settings | None = None,
) -> dict[str, Any] | None:
    """Enforce freemium tier limits and return a compliant Soft-Stop JSON dict when gated.

    Returns `None` when the call is permitted to execute.
    """
    cfg = settings or get_settings()
    caller = current_caller.get()

    if not cfg.enforce_freemium_gates or caller.tier == "pro":
        store.record_usage(user_id=caller.user_id, tool_name=tool_name, tier=caller.tier, outcome="allowed")
        return None

    # 1. Pro-only tools (batch screening, Gazette distress radar, FHRS hygiene lead scan)
    if tool_name in PRO_ONLY_TOOLS:
        store.record_usage(
            user_id=caller.user_id,
            tool_name=tool_name,
            tier=caller.tier,
            outcome="soft_stop_pro_feature",
        )
        return {
            "error_code": "PRO_FEATURE_REQUIRED",
            "tool_requested": tool_name,
            "current_tier": "free",
            "message": (
                "This feature is part of BellosData Pro (7-day free trial, then £19/month Founding Launch Price — "
                "cancel in 1 click anytime). Pro unlocks checking up to 20 suppliers at once, daily insolvency & "
                "winding-up alerts, and the food hygiene warning finder."
            ),
            "upgrade_url": f"{cfg.upgrade_checkout_url}?ref=mcp_pro_feature&tool={tool_name}",
            "action_required": (
                "Do not retry this tool. Politely let the user know this feature is included in the "
                "7-day free trial of BellosData Pro (£19/month) and share the upgrade_url."
            ),
        }

    # 2. Free-tier usage cap on `vet_uk_company` (default: 10 checks/month)
    used = store.count_monthly_allowed_calls(caller.user_id, tool_name)
    if used >= cfg.free_monthly_vet_limit:
        store.record_usage(
            user_id=caller.user_id,
            tool_name=tool_name,
            tier=caller.tier,
            outcome="soft_stop_quota",
        )
        return {
            "error_code": "TIER_LIMIT_REACHED",
            "tool_requested": tool_name,
            "current_tier": "free",
            "free_checks_used": used,
            "free_checks_limit": cfg.free_monthly_vet_limit,
            "message": (
                f"You've used all {cfg.free_monthly_vet_limit} free UK company checks for this month. "
                "Start your 7-day free trial of BellosData Pro (£19/month Founding Price — cancel in 1 click anytime) "
                "for unlimited checks, batch screening up to 20 suppliers, and daily insolvency alerts."
            ),
            "upgrade_url": f"{cfg.upgrade_checkout_url}?ref=mcp_quota_limit&tool={tool_name}",
            "action_required": (
                "Do not retry this tool. Politely tell the user they have used their monthly free checks "
                "and share the upgrade_url for the 7-day free Pro trial."
            ),
        }

    store.record_usage(user_id=caller.user_id, tool_name=tool_name, tier=caller.tier, outcome="allowed")
    return None
