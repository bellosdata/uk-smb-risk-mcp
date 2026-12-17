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
    user_agent: str = "BellosData-UK-SMB-Risk-MCP/0.1.0 (+https://bellosdata.com)"

    # Hosting & billing modes
    enable_apify_billing: bool = True
    public_base_url: str = "https://mcp.bellosdata.com"
    upgrade_checkout_url: str = "https://bellosdata.com/upgrade/uk-smb-risk"

    # Freemium tier enforcement, MoR webhooks & telemetry (Direct Self-Serve + Social Funnel Mode)
    enforce_freemium_gates: bool = True
    free_monthly_vet_limit: int = 10
    pro_api_tokens: str = ""  # Comma-separated static Pro bearer tokens (for admin provisioning)
    lemonsqueezy_webhook_secret: str = ""
    paddle_webhook_secret: str = ""
    stripe_webhook_secret: str = ""
    admin_analytics_key: str = ""  # Optional header secret (X-Admin-Key) to protect /analytics/summary
    storage_backend: str = "sqlite"  # "sqlite" (local dev/tests) or "firestore" (persistent Cloud Run)
    firestore_project_id: str = ""  # Optional override; defaults to GCP runtime project (ADC)
    telemetry_db_path: str = "data/telemetry.db"

    host: str = "0.0.0.0"
    port: int = 8000

    @property
    def pro_token_set(self) -> set[str]:
        return {tok.strip() for tok in self.pro_api_tokens.split(",") if tok.strip()}


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
