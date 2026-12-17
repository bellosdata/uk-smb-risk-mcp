-- BellosData Medallion Lakehouse — Gold Executive Marts (Daily 06:15 UTC, $0/mo Looker Studio Ready)

CREATE OR REPLACE TABLE `bellosdata-mcp.bellosdata_gold.mart_daily_funnel_kpis`
PARTITION BY kpi_date AS
WITH daily_web AS (
  SELECT
    session_date AS kpi_date,
    COUNT(*) AS total_sessions,
    COUNTIF(live_previews_run > 0) AS sessions_with_live_preview,
    COUNTIF(setup_link_copies > 0) AS sessions_copying_link,
    COUNTIF(skill_downloads > 0) AS sessions_downloading_skill,
    COUNTIF(oauth_completions > 0) AS sessions_completing_oauth,
    COUNTIF(trial_cta_clicks > 0) AS sessions_clicking_pro_trial
  FROM `bellosdata-mcp.bellosdata_silver.stg_sessions`
  GROUP BY 1
),
daily_tools AS (
  SELECT
    DATE(event_ts) AS kpi_date,
    COUNTIF(outcome = 'allowed') AS allowed_tool_calls,
    COUNTIF(outcome IN ('soft_stop_limit', 'soft_stop_pro')) AS soft_stops_triggered,
    COUNT(DISTINCT user_id_hash) AS active_tool_users
  FROM `bellosdata-mcp.bellosdata_bronze.raw_mcp_tool_calls`
  GROUP BY 1
),
daily_billing AS (
  SELECT
    DATE(event_ts) AS kpi_date,
    COUNTIF(target_tier = 'pro' AND subscription_status = 'trialing') AS new_pro_trials,
    COUNTIF(target_tier = 'pro' AND subscription_status = 'active') AS new_paid_pro,
    COUNTIF(target_tier = 'free') AS pro_cancellations,
    SUM(COALESCE(amount_gbp, 0.0)) AS gross_revenue_gbp
  FROM `bellosdata-mcp.bellosdata_bronze.raw_billing_events`
  GROUP BY 1
)
SELECT
  COALESCE(w.kpi_date, t.kpi_date, b.kpi_date) AS kpi_date,
  COALESCE(w.total_sessions, 0) AS total_sessions,
  COALESCE(w.sessions_with_live_preview, 0) AS sessions_with_live_preview,
  SAFE_DIVIDE(COALESCE(w.sessions_with_live_preview, 0), NULLIF(w.total_sessions, 0)) AS preview_engagement_rate,
  COALESCE(w.sessions_downloading_skill, 0) AS sessions_downloading_skill,
  SAFE_DIVIDE(COALESCE(w.sessions_downloading_skill, 0), NULLIF(w.total_sessions, 0)) AS skill_download_rate,
  COALESCE(w.sessions_completing_oauth, 0) AS sessions_completing_oauth,
  COALESCE(w.sessions_clicking_pro_trial, 0) AS sessions_clicking_pro_trial,
  COALESCE(t.allowed_tool_calls, 0) AS allowed_tool_calls,
  COALESCE(t.soft_stops_triggered, 0) AS soft_stops_triggered,
  COALESCE(t.active_tool_users, 0) AS active_tool_users,
  COALESCE(b.new_pro_trials, 0) AS new_pro_trials,
  COALESCE(b.new_paid_pro, 0) AS new_paid_pro,
  COALESCE(b.pro_cancellations, 0) AS pro_cancellations,
  COALESCE(b.gross_revenue_gbp, 0.0) AS gross_revenue_gbp
FROM daily_web w
FULL OUTER JOIN daily_tools t USING (kpi_date)
FULL OUTER JOIN daily_billing b USING (kpi_date);

CREATE OR REPLACE TABLE `bellosdata-mcp.bellosdata_gold.mart_channel_roi` AS
SELECT
  channel_group,
  first_source_ref,
  COUNT(*) AS total_sessions,
  COUNTIF(live_previews_run > 0) AS preview_sessions,
  COUNTIF(skill_downloads > 0) AS download_sessions,
  COUNTIF(oauth_completions > 0) AS oauth_sessions,
  COUNTIF(trial_cta_clicks > 0) AS trial_click_sessions,
  SAFE_DIVIDE(COUNTIF(live_previews_run > 0), COUNT(*)) AS preview_rate,
  SAFE_DIVIDE(COUNTIF(skill_downloads > 0), COUNT(*)) AS download_rate,
  SAFE_DIVIDE(COUNTIF(trial_cta_clicks > 0), COUNT(*)) AS trial_click_rate
FROM `bellosdata-mcp.bellosdata_silver.stg_sessions`
GROUP BY 1, 2
ORDER BY total_sessions DESC;

CREATE OR REPLACE TABLE `bellosdata-mcp.bellosdata_gold.mart_ab_experiments` AS
SELECT
  experiment_variant,
  device_type,
  COUNT(*) AS sessions,
  COUNTIF(live_previews_run > 0) AS preview_conversions,
  COUNTIF(skill_downloads > 0) AS download_conversions,
  COUNTIF(trial_cta_clicks > 0) AS trial_click_conversions,
  SAFE_DIVIDE(COUNTIF(live_previews_run > 0), COUNT(*)) AS preview_cvr,
  SAFE_DIVIDE(COUNTIF(skill_downloads > 0), COUNT(*)) AS download_cvr,
  SAFE_DIVIDE(COUNTIF(trial_cta_clicks > 0), COUNT(*)) AS trial_click_cvr
FROM `bellosdata-mcp.bellosdata_silver.stg_sessions`
GROUP BY 1, 2
ORDER BY sessions DESC;

CREATE OR REPLACE TABLE `bellosdata-mcp.bellosdata_gold.mart_product_reliability` AS
SELECT
  DATE(event_ts) AS metric_date,
  tool_name,
  COUNT(*) AS total_calls,
  COUNTIF(outcome = 'allowed') AS succeeded_calls,
  COUNTIF(outcome = 'error') AS failed_calls,
  APPROX_QUANTILES(latency_ms, 100)[OFFSET(50)] AS p50_latency_ms,
  APPROX_QUANTILES(latency_ms, 100)[OFFSET(95)] AS p95_latency_ms
FROM `bellosdata-mcp.bellosdata_bronze.raw_mcp_tool_calls`
GROUP BY 1, 2
ORDER BY metric_date DESC, total_calls DESC;
