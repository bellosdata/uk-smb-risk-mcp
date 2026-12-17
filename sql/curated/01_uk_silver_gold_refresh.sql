-- BellosData Curated Lakehouse: UK Silver & Gold Refresh (EU)
-- Transforms raw official FCDO UK Sanctions & The Gazette Corporate Insolvency
-- bronze snapshots into standardized Silver tables and a unified Gold lookup table.

CREATE OR REPLACE TABLE `bellosdata-mcp.bellosdata_curated_silver.stg_uk_sanctions`
CLUSTER BY designation_type, normalized_name AS
SELECT
  unique_id,
  NULLIF(TRIM(ofsi_group_id), '') AS ofsi_group_id,
  NULLIF(TRIM(un_reference_number), '') AS un_reference_number,
  TRIM(full_name) AS entity_name,
  UPPER(REGEXP_REPLACE(TRIM(full_name), r'[^A-Za-z0-9 ]+', ' ')) AS normalized_name,
  NULLIF(TRIM(name_type), '') AS name_type,
  COALESCE(NULLIF(TRIM(designation_type), ''), 'Unknown') AS designation_type,
  NULLIF(TRIM(entity_type), '') AS entity_type,
  NULLIF(TRIM(regime_name), '') AS regime_name,
  NULLIF(TRIM(sanctions_imposed), '') AS sanctions_imposed,
  NULLIF(TRIM(business_reg_numbers), '') AS business_reg_numbers,
  NULLIF(TRIM(parent_company), '') AS parent_company,
  NULLIF(TRIM(subsidiaries), '') AS subsidiaries,
  NULLIF(TRIM(address_postcode), '') AS address_postcode,
  NULLIF(TRIM(address_country), '') AS address_country,
  NULLIF(TRIM(date_designated), '') AS date_designated,
  NULLIF(TRIM(last_updated), '') AS last_updated,
  'https://www.gov.uk/government/publications/the-uk-sanctions-list' AS source_url,
  'Open Government Licence v3.0' AS licence,
  ingested_at_utc
FROM `bellosdata-mcp.bellosdata_curated_bronze.raw_uk_sanctions`
WHERE NULLIF(TRIM(full_name), '') IS NOT NULL
QUALIFY ROW_NUMBER() OVER (
  PARTITION BY unique_id, UPPER(TRIM(full_name))
  ORDER BY CASE WHEN name_type = 'Primary Name' THEN 0 ELSE 1 END, ingested_at_utc DESC
) = 1;

CREATE OR REPLACE TABLE `bellosdata-mcp.bellosdata_curated_silver.stg_uk_gazette_insolvency`
CLUSTER BY company_number, published_date AS
SELECT
  notice_id,
  NULLIF(TRIM(company_number), '') AS company_number,
  TRIM(REGEXP_REPLACE(title, r'^/n\s*', '')) AS entity_name,
  UPPER(REGEXP_REPLACE(TRIM(REGEXP_REPLACE(title, r'^/n\s*', '')), r'[^A-Za-z0-9 ]+', ' ')) AS normalized_name,
  COALESCE(NULLIF(TRIM(notice_type), ''), 'Corporate Insolvency') AS notice_type,
  SAFE.PARSE_DATE('%Y-%m-%d', SUBSTR(published_date, 1, 10)) AS published_date,
  NULLIF(TRIM(url), '') AS source_url,
  'Open Government Licence v3.0' AS licence,
  ingested_at_utc
FROM `bellosdata-mcp.bellosdata_curated_bronze.raw_uk_gazette_insolvency`
WHERE NULLIF(TRIM(notice_id), '') IS NOT NULL
QUALIFY ROW_NUMBER() OVER (
  PARTITION BY notice_id
  ORDER BY ingested_at_utc DESC
) = 1;

CREATE OR REPLACE TABLE `bellosdata-mcp.bellosdata_curated_gold.gold_uk_entity_risk_signals`
CLUSTER BY signal_source, normalized_name AS
SELECT
  CONCAT('fcdo_sanction:', unique_id) AS signal_id,
  'UK_SANCTIONS_FCDO' AS signal_source,
  'CRITICAL' AS severity,
  CAST(NULL AS STRING) AS company_number,
  entity_name,
  normalized_name,
  designation_type AS signal_subtype,
  COALESCE(regime_name, 'UK Sanctions Designation') AS summary,
  date_designated AS signal_date,
  source_url,
  licence,
  ingested_at_utc AS refreshed_at_utc
FROM `bellosdata-mcp.bellosdata_curated_silver.stg_uk_sanctions`
WHERE name_type = 'Primary Name' OR name_type IS NULL

UNION ALL

SELECT
  CONCAT('gazette_insolvency:', notice_id) AS signal_id,
  'THE_GAZETTE_INSOLVENCY' AS signal_source,
  'HIGH' AS severity,
  company_number,
  entity_name,
  normalized_name,
  notice_type AS signal_subtype,
  CONCAT('Official Gazette ', notice_type, ' notice') AS summary,
  CAST(published_date AS STRING) AS signal_date,
  source_url,
  licence,
  ingested_at_utc AS refreshed_at_utc
FROM `bellosdata-mcp.bellosdata_curated_silver.stg_uk_gazette_insolvency`;
