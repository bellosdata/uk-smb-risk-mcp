-- BellosData Medallion Lakehouse — Bronze Layer DDL (EU Multi-Region, $0 Always Free Tier)
-- Project: bellosdata-mcp

CREATE TABLE IF NOT EXISTS `bellosdata-mcp.bellosdata_bronze.raw_web_events` (
  event_id STRING NOT NULL,
  event_ts TIMESTAMP NOT NULL,
  event_name STRING NOT NULL,          -- page_view, live_preview_run, cta_click, skill_download, oauth_started, oauth_completed
  session_hash STRING,                 -- salted SHA-256 anonymous session hash (cookieless GDPR-safe)
  user_id_hash STRING,                 -- salted SHA-256 user hash when authenticated
  path STRING,
  source_ref STRING,                   -- tiktok, instagram, youtube, reddit, glama, registry, direct
  utm_medium STRING,
  utm_campaign STRING,
  referrer_domain STRING,
  device_type STRING,                  -- mobile, tablet, desktop, bot
  ai_client STRING,                    -- claude, chatgpt, gemini, cursor, web
  button_id STRING,                    -- copy_setup_link, download_claude, start_pro_trial, etc.
  experiment_variant STRING,           -- e.g. hero_v2_light_gbp19 (A/B testing ready from Day 1)
  latency_ms INT64,
  metadata_json STRING
)
PARTITION BY DATE(event_ts)
CLUSTER BY event_name, source_ref, experiment_variant
OPTIONS (
  description = 'Append-only privacy-safe web & onboarding funnel events from mcp.bellosdata.co.uk'
);

CREATE TABLE IF NOT EXISTS `bellosdata-mcp.bellosdata_bronze.raw_mcp_tool_calls` (
  event_id STRING NOT NULL,
  event_ts TIMESTAMP NOT NULL,
  user_id_hash STRING,
  tool_name STRING NOT NULL,           -- vet_uk_company, batch_vet_uk_companies, scan_distressed_smbs, scan_hygiene_compliance_triggers
  tier STRING NOT NULL,                -- free, pro
  channel STRING,                      -- oauth, apify, direct, web_preview
  outcome STRING NOT NULL,             -- allowed, soft_stop_limit, soft_stop_pro, error
  risk_band STRING,                    -- LOW, MODERATE, HIGH, CRITICAL
  latency_ms INT64,
  source_ref STRING
)
PARTITION BY DATE(event_ts)
CLUSTER BY tool_name, tier, outcome
OPTIONS (
  description = 'Append-only MCP tool execution & soft-stop conversion trigger events'
);

CREATE TABLE IF NOT EXISTS `bellosdata-mcp.bellosdata_bronze.raw_billing_events` (
  event_id STRING NOT NULL,
  event_ts TIMESTAMP NOT NULL,
  provider STRING NOT NULL,            -- stripe, lemonsqueezy, paddle
  event_type STRING NOT NULL,          -- checkout.session.completed, customer.subscription.created/updated/deleted, invoice.payment_failed
  user_id_hash STRING,
  target_tier STRING,                  -- pro, free
  subscription_status STRING,          -- trialing, active, canceled, past_due
  amount_gbp FLOAT64,
  currency STRING,
  external_event_id STRING
)
PARTITION BY DATE(event_ts)
CLUSTER BY provider, event_type
OPTIONS (
  description = 'Append-only HMAC-verified billing & subscription lifecycle events'
);
