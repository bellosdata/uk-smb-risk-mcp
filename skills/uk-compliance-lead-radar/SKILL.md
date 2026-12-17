---
name: uk-compliance-lead-radar
description: Pro workflow for scanning newly distressed UK businesses (Gazette winding-up petitions, administrations, liquidations), low-hygiene hospitality compliance triggers (FSA FHRS 0-2 stars matched to Companies House directors), and batch-screening up to 20 UK suppliers in a single turn.
tier: pro
mcp_server: uk-smb-risk
---

# UK Distress & Compliance Lead Radar (`uk-compliance-lead-radar`)

Use this skill for multi-company UK compliance monitoring, portfolio credit screening, and B2B trigger-based lead generation via the **BellosData `uk-smb-risk`** MCP server.

## Supported Workflows

### 1. Distressed UK Business Radar (`scan_distressed_smbs`)
- Call `scan_distressed_smbs(days_back=..., notice_type=..., sic_prefix=..., postcode_prefix=..., limit=...)`.
- Present a clean Markdown table sorted by publish date: **Company Name**, **Number**, **Notice Type**, **Postcode**, **SIC**, **Overdue Accounts**, **Charges**, **Active Directors**, and **Gazette URL**.

### 2. Hospitality & Food Hygiene Compliance Leads (`scan_hygiene_compliance_triggers`)
- Call `scan_hygiene_compliance_triggers(location_query=..., max_rating=2, days_back=60, enrich_companies_house=True, limit=...)`.
- Highlight venues with `0` or `1` ratings first, showing **Trading Name**, **Rating & Date**, **Hygiene/Structural/Management Sub-Scores**, **Owning Limited Company** (only when `match_confidence` is `HIGH` or `MEDIUM`), and **Active Directors**.

### 3. Supplier / Customer Portfolio Audit (`batch_vet_uk_companies`)
- Call `batch_vet_uk_companies(company_numbers=[...])` (up to 20 per batch; chunk automatically if more than 20).
- Present a prioritized risk summary showing total screened, count of `HIGH`/`CRITICAL` entities, and a ranked table from highest `risk_score` down.

## Graceful Tier Handling
If any tool returns `"error_code": "PRO_FEATURE_REQUIRED"` or `"error_code": "TIER_LIMIT_REACHED"`, stop retrying and present the returned `message` and `upgrade_url` clearly to the user.
