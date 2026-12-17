-- BellosData Medallion Lakehouse — Silver Layer Scheduled Refresh (Every 6 Hours, $0/mo)
-- Deduplicates raw events, filters bots, normalizes channels, and builds stitched funnel & MRR tables.

CREATE OR REPLACE TABLE `bellosdata-mcp.bellosdata_silver.stg_sessions`
PARTITION BY session_date
CLUSTER BY channel_group, experiment_variant AS
WITH dedup AS (
  SELECT
    *,
    ROW_NUMBER() OVER (PARTITION BY event_id ORDER BY event_ts ASC) AS rn
  FROM `bellosdata-mcp.bellosdata_bronze.raw_web_events`
  WHERE COALESCE(device_type, 'desktop') != 'bot'
)
SELECT
  COALESCE(session_hash, event_id) AS session_id,
  DATE(MIN(event_ts)) AS session_date,
  MIN(event_ts) AS session_start_ts,
  MAX(event_ts) AS session_end_ts,
  LOWER(COALESCE(ARRAY_AGG(NULLIF(source_ref, '') IGNORE NULLS ORDER BY event_ts ASC LIMIT 1)[SAFE_OFFSET(0)], 'direct')) AS first_source_ref,
  CASE
    WHEN LOWER(COALESCE(ARRAY_AGG(NULLIF(source_ref, '') IGNORE NULLS ORDER BY event_ts ASC LIMIT 1)[SAFE_OFFSET(0)], 'direct')) IN ('tiktok', 'instagram', 'youtube', 'facebook', 'pinterest') THEN 'short_form_social'
    WHEN LOWER(COALESCE(ARRAY_AGG(NULLIF(source_ref, '') IGNORE NULLS ORDER BY event_ts ASC LIMIT 1)[SAFE_OFFSET(0)], 'direct')) IN ('reddit', 'x', 'twitter', 'linkedin') THEN 'community_social'
    WHEN LOWER(COALESCE(ARRAY_AGG(NULLIF(source_ref, '') IGNORE NULLS ORDER BY event_ts ASC LIMIT 1)[SAFE_OFFSET(0)], 'direct')) IN ('github', 'glama', 'registry', 'mcpservers', 'clawhub') THEN 'mcp_agent_registry'
    ELSE 'direct_or_organic'
  END AS channel_group,
  COALESCE(ARRAY_AGG(NULLIF(experiment_variant, '') IGNORE NULLS ORDER BY event_ts ASC LIMIT 1)[SAFE_OFFSET(0)], 'v2_default') AS experiment_variant,
  COALESCE(ARRAY_AGG(NULLIF(device_type, '') IGNORE NULLS ORDER BY event_ts ASC LIMIT 1)[SAFE_OFFSET(0)], 'desktop') AS device_type,
  COUNTIF(event_name = 'page_view') AS page_views,
  COUNTIF(event_name = 'live_preview_run') AS live_previews_run,
  COUNTIF(event_name = 'cta_click') AS cta_clicks,
  COUNTIF(event_name = 'cta_click' AND button_id = 'copy_setup_link') AS setup_link_copies,
  COUNTIF(event_name = 'skill_download') AS skill_downloads,
  COUNTIF(event_name = 'oauth_started') AS oauth_starts,
  COUNTIF(event_name = 'oauth_completed') AS oauth_completions,
  COUNTIF(event_name = 'cta_click' AND button_id = 'start_pro_trial') AS trial_cta_clicks
FROM dedup
WHERE rn = 1
GROUP BY 1;

CREATE OR REPLACE TABLE `bellosdata-mcp.bellosdata_silver.stg_user_funnel`
CLUSTER BY current_tier, first_source_ref AS
WITH tool_agg AS (
  SELECT
    user_id_hash,
    MIN(event_ts) AS first_tool_ts,
    MAX(event_ts) AS last_tool_ts,
    COUNTIF(outcome = 'allowed') AS total_allowed_calls,
    COUNTIF(outcome IN ('soft_stop_limit', 'soft_stop_pro')) AS total_soft_stops,
    ARRAY_AGG(NULLIF(source_ref, '') IGNORE NULLS ORDER BY event_ts ASC LIMIT 1)[SAFE_OFFSET(0)] AS tool_source_ref
  FROM `bellosdata-mcp.bellosdata_bronze.raw_mcp_tool_calls`
  WHERE user_id_hash IS NOT NULL
  GROUP BY 1
),
billing_agg AS (
  SELECT
    user_id_hash,
    MIN(IF(target_tier = 'pro', event_ts, NULL)) AS first_pro_ts,
    ARRAY_AGG(target_tier IGNORE NULLS ORDER BY event_ts DESC LIMIT 1)[SAFE_OFFSET(0)] AS latest_tier,
    ARRAY_AGG(subscription_status IGNORE NULLS ORDER BY event_ts DESC LIMIT 1)[SAFE_OFFSET(0)] AS latest_sub_status,
    SUM(COALESCE(amount_gbp, 0.0)) AS lifetime_gbp
  FROM `bellosdata-mcp.bellosdata_bronze.raw_billing_events`
  WHERE user_id_hash IS NOT NULL
  GROUP BY 1
)
SELECT
  COALESCE(t.user_id_hash, b.user_id_hash) AS user_id_hash,
  COALESCE(t.tool_source_ref, 'direct') AS first_source_ref,
  COALESCE(b.latest_tier, 'free') AS current_tier,
  COALESCE(b.latest_sub_status, 'free') AS subscription_status,
  t.first_tool_ts,
  t.last_tool_ts,
  b.first_pro_ts,
  COALESCE(t.total_allowed_calls, 0) AS total_allowed_calls,
  COALESCE(t.total_soft_stops, 0) AS total_soft_stops,
  COALESCE(b.lifetime_gbp, 0.0) AS lifetime_gbp
FROM tool_agg t
FULL OUTER JOIN billing_agg b
  ON t.user_id_hash = b.user_id_hash;
