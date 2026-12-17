# BellosData UK Business Risk, Insolvency & Compliance MCP Server & Agent Skill

[![MCP Spec 2026-07-28](https://img.shields.io/badge/MCP%20Spec-2026--07--28%20Stateless-0ea5e9)](https://mcp.bellosdata.co.uk/.well-known/mcp.json)
[![OAuth 2.1 + PKCE](https://img.shields.io/badge/Auth-OAuth%202.1%20%2B%20PKCE-22c55e)](https://mcp.bellosdata.co.uk/.well-known/oauth-authorization-server)
[![OGL v3.0 Data](https://img.shields.io/badge/Data-UK%20Open%20Government%20Licence%20v3.0-6366f1)](#data-licences--attribution)

Cross-joined UK business risk, insolvency, and compliance intelligence for AI assistants (**Claude, ChatGPT, Gemini, Cursor, and custom MCP clients**) — packaged with ready-to-install **Agent Skills (`SKILL.md` + `plugin.json`)**.

Instead of dumping bloated raw HTML or forcing an LLM to stitch together three disconnected UK government portals, **`uk-smb-risk-mcp`** unites **UK Companies House**, **The Gazette Insolvency Feed**, and the **FSA Food Hygiene Rating Scheme (FHRS)** into **4 tightly typed, low-token MCP tools** backed by a **deterministic 0–100 Risk Score**.

---

## Live Hosted Server (Zero API Keys Required)

Non-technical and technical users alike can connect in under 30 seconds via hosted **OAuth 2.1 + PKCE**:

- **Live Remote MCP Endpoint (Streamable HTTP):** `https://mcp.bellosdata.co.uk/mcp/`
- **Free Skill Download & 1-Click Guide:** https://mcp.bellosdata.co.uk/get-skill
- **Machine-Readable Agent Docs (`llms.txt`):** https://mcp.bellosdata.co.uk/llms.txt
- **MCP Discovery Manifest:** https://mcp.bellosdata.co.uk/.well-known/mcp.json
- **OAuth 2.1 Metadata:** https://mcp.bellosdata.co.uk/.well-known/oauth-authorization-server

### Pricing & Freemium Tiers

| Tier | Included Tools & Limits | Price |
| :--- | :--- | :---: |
| **Free Skill & MCP** | `vet_uk_company` (**10 full UK company risk checks / month**) + Free `uk-supplier-kyb-check` Skill | **£0 / month** |
| **BellosData Pro** *(7-Day Free Trial)* | Unlimited `vet_uk_company`, **`batch_vet_uk_companies`** (up to 20 companies/call), **`scan_distressed_smbs`**, **`scan_hygiene_compliance_triggers`** + Pro `uk-compliance-lead-radar` Skill | **£19 / month** *(Founding Launch Price)* |

---

## Why Use This Instead of Checking Companies House Alone?

Real example from live statutory feeds: a UK construction subcontractor can show **`Active`** on Companies House while **two active High Court winding-up petitions** have already been published in The Gazette — flagging **`95/100 CRITICAL`** before you pay a deposit or extend trade credit.

* **Cross-Joined Statutory Intelligence:** Combines corporate filing status, overdue accounts, outstanding charges, director churn, Gazette winding-up petitions, and FSA hygiene failures in one tool call.
* **Zero Hallucinated Math:** Risk scores (`0–100`), risk bands (`LOW` / `MODERATE` / `HIGH` / `CRITICAL`), and trigger flags are computed deterministically server-side with explicit source timestamps.
* **Conservative Entity Resolution:** Matches FSA trading venues to Companies House limited companies by normalized name + postcode with explicit `HIGH` / `MEDIUM` / `UNMATCHED` confidence labels.
* **Ultra-Low Context Tax:** Compact ~250–350 token JSON dossiers instead of 40 KB raw API payloads.
* **100% Official Open Government Data:** Uses official UK statutory JSON APIs under the Open Government Licence (OGL v3.0).

---

## Available MCP Tools

| Tool | Tier | Description | Typical Use Case |
| :--- | :---: | :--- | :--- |
| **`vet_uk_company`** | Free (10/mo) & Pro | Full KYB, credit-risk, insolvency, and hygiene dossier for a single UK company (by number or name + postcode). | Supplier/subcontractor vetting, landlord tenant checks, credit checks. |
| **`batch_vet_uk_companies`** | Pro | Concurrently screens up to **20 UK company numbers** in one call, sorted highest-risk first. | Automated supplier ledger & portfolio risk sweeps. |
| **`scan_distressed_smbs`** | Pro | Scans recent Gazette corporate insolvency notices (`winding_up_petition`, `administration`, `liquidation`, or `all_corporate`) enriched with Companies House SIC, postcode, charges, and directors. | Turnaround & insolvency monitoring, distressed M&A, credit risk alerts. |
| **`scan_hygiene_compliance_triggers`** | Pro | Finds UK hospitality/food/retail/care venues with poor FSA hygiene ratings (`0–2`), entity-matched to owning Limited Companies & active directors. | Commercial cleaning, pest control, compliance consulting, hospitality insurance. |

---

## Bundled Agent Skills (`plugin.json` + `skills/`)

This repository ships as an **Agent Plugin 1.0** bundle so AI assistants know *how* to run rigorous due diligence and present executive verdicts automatically:

- **`skills/uk-supplier-kyb-check/SKILL.md` (Free):** Step-by-step supplier & subcontractor KYB runbook that calls `vet_uk_company`, highlights hidden Gazette petitions or overdue accounts, and outputs an actionable Go / Caution / Do-Not-Trade verdict.
- **`skills/uk-compliance-lead-radar/SKILL.md` (Pro):** Automated lead-radar and portfolio-sweep runbook combining `batch_vet_uk_companies`, `scan_distressed_smbs`, and `scan_hygiene_compliance_triggers`.

---

## Deterministic 0–100 Risk Scoring Model

| Trigger Flag | Condition | Points |
| :--- | :--- | :---: |
| `WINDING_UP_PETITION` / `INSOLVENCY_NOTICE` | Active Gazette corporate insolvency notice or CH insolvency record | **+55** |
| `ADVERSE_COMPANY_STATUS` | Status is `liquidation`, `receivership`, `administration`, `voluntary-arrangement`, or `dissolved` | **+50** |
| `OVERDUE_ACCOUNTS` | Statutory accounts flagged overdue on Companies House | **+20** |
| `LOW_HYGIENE_RATING_SEVERE` / `LOW_HYGIENE_RATING` | Matched FSA FHRS score `0` or `1` (+15 pts) / score `2` (+8 pts) | **+8 to +15** |
| `OVERDUE_CONFIRMATION_STATEMENT` | Confirmation statement flagged overdue | **+10** |
| `RECENT_CHARGE_REGISTERED` / `ACTIVE_CHARGES` | Outstanding registered mortgages/debentures | **+10** |
| `HIGH_DIRECTOR_CHURN` | 2+ director resignations in trailing 12 months | **+10** |

*Capped at 100 → `LOW` (0–24) · `MODERATE` (25–49) · `HIGH` (50–74) · `CRITICAL` (75–100).*

---

## Connecting Your AI Client

### Option 1: Claude & ChatGPT (Hosted OAuth — No API Keys)
1. Open **Settings → Connectors → Add Custom Connector**.
2. Paste the remote MCP URL:
   ```text
   https://mcp.bellosdata.co.uk/mcp/
   ```
3. Click **Connect** and sign in with your email via the hosted OAuth 2.1 flow.
4. Download the free [UK Supplier KYB Skill](https://mcp.bellosdata.co.uk/download/skill/free?ref=github&client=claude) and attach it to your Claude Project or ChatGPT Custom Instructions.

### Option 2: Cursor / Claude Code / MCP JSON Config
```json
{
  "mcpServers": {
    "bellosdata-uk-smb-risk": {
      "type": "http",
      "url": "https://mcp.bellosdata.co.uk/mcp/"
    }
  }
}
```

### Example Prompts
* *"Vet UK company 00445790 and tell me its risk score, active charges, and whether it has any Gazette insolvency notices."*
* *"Check whether this UK construction subcontractor has overdue accounts or hidden winding-up petitions before I pay their deposit."*
* *"Batch screen these 12 UK supplier company numbers and sort them highest-risk first."*
* *"Find food businesses in Manchester with a hygiene rating of 1 or 0 from the last 60 days, matched to their Companies House directors."*

---

## Self-Hosting & Local Development

This server runs on **Google Cloud Run** (stateless Streamable HTTP + optional Firestore Native persistence) or **Apify Standby Mode** (Pay-Per-Event billing).

```powershell
# 1. Create and activate local virtual environment (Python 3.11+)
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.cloudrun.txt
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"

# 2. Configure your free Companies House API key
copy .env.example .env
# Edit .env and add COMPANIES_HOUSE_API_KEY=<your-free-key>

# 3. Run unit tests (26 tests covering clients, entity resolution, risk scoring, OAuth, webhooks & Firestore)
.\.venv\Scripts\pytest.exe -v

# 4. Run locally (Streamable HTTP on http://127.0.0.1:8000/mcp/)
.\.venv\Scripts\python.exe -m uk_smb_risk_mcp.main

# Or run over stdio for local Claude Desktop testing:
.\.venv\Scripts\python.exe -m uk_smb_risk_mcp.main --stdio
```

---

## Data Licences & Attribution
* Contains public sector information licensed under the **Open Government Licence v3.0** (UK Companies House, Food Standards Agency FHRS, The Gazette).
* Built and maintained by **BellosData**.
