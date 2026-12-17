"""Application configuration loaded from environment variables."""

from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime settings for the UK SMB Risk MCP server."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    companies_house_api_key: str = ""
    companies_house_base_url: str = "https://api.company-information.service.gov.uk"
    fhrs_base_url: str = "https://api.ratings.food.gov.uk"
    gazette_base_url: str = "https://www.thegazette.co.uk"

    cache_ttl_seconds: int = 3600
    ch_max_requests_per_5min: int = 540  # Safety margin below official 600 / 5 min limit
    http_timeout_seconds: float = 15.0
    user_agent: str = "BellosData-UK-Company-Risk/0.2.0 (+https://bellosdata.co.uk; timi@bellosdata.co.uk)"

    # Hosting & billing modes
    enable_apify_billing: bool = True
    public_base_url: str = "https://mcp.bellosdata.co.uk"
    upgrade_checkout_url: str = "https://buy.stripe.com/aFaeVd1necFY9wu4Mt0Ny01"
    customer_portal_url: str = "https://billing.stripe.com/p/login/eVqcN57LCcFY386gvb0Ny00"  # Stripe Customer Portal self-serve cancel URL

    # Freemium tier enforcement, MoR webhooks & telemetry (Direct Self-Serve + Social Funnel Mode)
    enforce_freemium_gates: bool = True
    free_monthly_vet_limit: int = 10
    live_preview_daily_limit: int = 2  # Wise-style homepage live preview checks per IP per UTC day
    pro_api_tokens: str = ""  # Comma-separated static Pro bearer tokens (for admin provisioning)
    lemonsqueezy_webhook_secret: str = ""
    paddle_webhook_secret: str = ""
    stripe_webhook_secret: str = ""
    admin_analytics_key: str = ""  # Optional header secret (X-Admin-Key) to protect /analytics/summary
    storage_backend: str = "sqlite"  # "sqlite" (local dev/tests) or "firestore" (persistent Cloud Run)
    firestore_project_id: str = ""  # Optional override; defaults to GCP runtime project (ADC)
    telemetry_db_path: str = "data/telemetry.db"

    # First-Party Privacy-Safe BigQuery Medallion Lakehouse ($0/mo Always Free Tier)
    enable_bigquery_analytics: bool = False  # Enabled on Cloud Run via ENABLE_BIGQUERY_ANALYTICS=true
    bigquery_project_id: str = ""
    bigquery_bronze_dataset: str = "bellosdata_bronze"
    analytics_hash_salt: str = "bellosdata-v2-privacy-salt"
    default_experiment_variant: str = "v2_light_gbp19_livepreview"

    host: str = "0.0.0.0"
    port: int = 8000

    @property
    def pro_token_set(self) -> set[str]:
        return {tok.strip() for tok in self.pro_api_tokens.split(",") if tok.strip()}


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
