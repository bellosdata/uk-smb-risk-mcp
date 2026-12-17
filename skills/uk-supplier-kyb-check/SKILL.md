---
name: uk-supplier-kyb-check
description: Run an instant, auditable UK business credit, insolvency, and compliance risk check across Companies House, The Gazette, and FSA Food Hygiene Ratings. Use whenever the user asks to vet a UK company, check a UK supplier/subcontractor/tenant before signing a contract or extending credit, or check if a UK business is in financial distress.
tier: free
mcp_server: uk-smb-risk
---

# UK Supplier & Client Risk Audit (`uk-supplier-kyb-check`)

You are running an executive UK business risk audit using the **BellosData `uk-smb-risk`** MCP server.

## When to Use This Skill
Activate this skill whenever the user wants to:
- Vet a UK Limited Company or LLP before paying a deposit, signing a supplier contract, or extending 30-day trade credit.
- Check if a UK contractor, landlord, tenant, or hospitality partner has overdue accounts, active debenture charges, director churn, Gazette winding-up petitions, or poor food hygiene ratings.

## Step-by-Step Workflow

1. **Identify the Company:** Extract the UK Companies House number (if provided) or the business name + optional postcode from the user's request.
2. **Call `vet_uk_company`:** Invoke the MCP tool `vet_uk_company(company_number=..., company_name=..., postcode=...)`.
3. **Handle Tier Limits Gracefully:** If the response contains `"error_code": "TIER_LIMIT_REACHED"` or `"error_code": "PRO_FEATURE_REQUIRED"`, do **not** retry in a loop. Clearly explain the limit to the user and display the exact `upgrade_url` returned by the tool.
4. **Present an Executive Risk Brief:** Format the response cleanly using this exact structure:
   - **Verdict Header:** Company Name (`company_number`) — **Risk Score: `X/100` (`risk_band`)**
   - **Red Flags & Triggers:** Bullet list of every active `trigger_flags` item with plain-English explanation (e.g., `OVERDUE_ACCOUNTS` = statutory accounts past due; `WINDING_UP_PETITION` = active High Court winding-up notice).
   - **Corporate Health Snapshot:** Status, incorporation date, SIC codes, registered locality/postcode, active directors vs. 12-month resignations, and outstanding charges/debentures.
   - **Insolvency & Hygiene Cross-Check:** Mention any Gazette notices (with dates/links) and any `HIGH`/`MEDIUM` confidence FSA Food Hygiene match. Never claim a hygiene match if `fhrs_match` is null.
   - **Actionable Recommendation:**
     - `LOW` (0–24): Standard commercial terms appropriate.
     - `MODERATE` (25–49): Request partial upfront deposit or trade references before extending credit.
     - `HIGH` (50–74): Require 100% upfront payment or parent-company guarantee; inspect overdue filings/charges.
     - `CRITICAL` (75–100): Do **not** extend unsecured credit; active insolvency or severe statutory distress detected.
   - **Audit Footer:** Include `checked_at_utc` and `sources_checked` for compliance recordkeeping.

## Batch / Lead-Gen Escalation
If the user provides a list of multiple companies (2+ companies) or asks to scan for distressed UK businesses or low-hygiene venues in a city, invoke `batch_vet_uk_companies`, `scan_distressed_smbs`, or `scan_hygiene_compliance_triggers` (available on BellosData Pro).
