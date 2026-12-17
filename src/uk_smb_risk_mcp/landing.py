"""High-converting SaaS landing page, Privacy Policy, and Terms of Service templates for BellosData."""

from html import escape
import json

from uk_smb_risk_mcp import __version__


def render_landing_page(
    *,
    base_url: str,
    upgrade_checkout_url: str,
    ref: str = "direct",
    free_limit: int = 10,
) -> str:
    """Render the conversion-optimized dark-mode SaaS landing page with GEO Schema.org JSON-LD."""
    base = base_url.rstrip("/")
    mcp_url = f"{base}/mcp/"
    safe_ref = escape(ref)
    safe_base = escape(base)
    safe_mcp = escape(mcp_url)
    safe_upgrade = escape(upgrade_checkout_url)

    schema_graph = {
        "@context": "https://schema.org",
        "@graph": [
            {
                "@type": "SoftwareApplication",
                "name": "BellosData UK Business Risk & Compliance MCP",
                "applicationCategory": "BusinessApplication",
                "operatingSystem": "Web, Claude, ChatGPT, Gemini, Cursor",
                "softwareVersion": __version__,
                "url": f"{base}/get-skill",
                "description": (
                    "Model Context Protocol (MCP) server and AI Skill uniting UK Companies House, "
                    "The Gazette insolvency notices, and FSA Food Hygiene Ratings into a deterministic "
                    "0-100 supplier and SMB risk score."
                ),
                "offers": [
                    {
                        "@type": "Offer",
                        "name": "Free Skill & MCP Tier",
                        "price": "0",
                        "priceCurrency": "USD",
                        "description": f"{free_limit} UK company risk checks per month with free SKILL.md workflow.",
                    },
                    {
                        "@type": "Offer",
                        "name": "BellosData Pro",
                        "price": "29",
                        "priceCurrency": "USD",
                        "description": (
                            "Unlimited UK company checks, batch screening up to 20 companies, "
                            "live Gazette insolvency radar, and FSA hygiene compliance leads."
                        ),
                    },
                ],
            },
            {
                "@type": "FAQPage",
                "mainEntity": [
                    {
                        "@type": "Question",
                        "name": "How can I vet a UK company for insolvency or overdue accounts inside Claude or ChatGPT?",
                        "acceptedAnswer": {
                            "@type": "Answer",
                            "text": (
                                f"Connect the BellosData UK Business Risk MCP server at {mcp_url} using one-click "
                                "OAuth and download the free uk-supplier-kyb-check SKILL.md. It cross-joins UK Companies House, "
                                "The Gazette winding-up petitions, and FSA Food Hygiene Ratings into a deterministic 0-100 risk score."
                            ),
                        },
                    },
                    {
                        "@type": "Question",
                        "name": "Do non-technical users need API keys to use BellosData MCP?",
                        "acceptedAnswer": {
                            "@type": "Answer",
                            "text": (
                                "No. Non-technical users connect via hosted browser OAuth 2.1 with PKCE in Claude or ChatGPT "
                                f"Connectors and start with {free_limit} free UK company checks per month without copying raw tokens."
                            ),
                        },
                    },
                    {
                        "@type": "Question",
                        "name": "How is BellosData UK SMB Risk MCP different from checking Companies House alone?",
                        "acceptedAnswer": {
                            "@type": "Answer",
                            "text": (
                                "Companies House often still lists a business as Active even after a winding-up petition has been "
                                "published in The Gazette. BellosData cross-joins Companies House filings, Gazette corporate insolvency "
                                "notices, and FSA hygiene ratings with conservative name and postcode entity resolution."
                            ),
                        },
                    },
                ],
            },
        ],
    }
    schema_json = json.dumps(schema_graph, separators=(",", ":"))

    cursor_json = escape(
        json.dumps(
            {
                "mcpServers": {
                    "bellosdata-uk-smb-risk": {
                        "type": "http",
                        "url": mcp_url,
                    }
                }
            },
            indent=2,
        )
    )

    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>BellosData — UK Business Risk, Insolvency &amp; Compliance MCP + AI Skill</title>
  <meta name="description" content="Vet any UK company in 5 seconds inside Claude, ChatGPT, Gemini, or Cursor. Cross-joins Companies House, The Gazette winding-up petitions, and FSA Hygiene Ratings into a deterministic 0-100 risk score." />
  <link rel="canonical" href="{safe_base}/get-skill" />
  <meta property="og:title" content="BellosData — Vet Any UK Company in 5 Seconds Inside Your AI" />
  <meta property="og:description" content="Free AI Skill + Remote MCP Server uniting Companies House, The Gazette insolvency notices, and FSA Hygiene Ratings. 10 free checks/month, zero API keys." />
  <meta property="og:type" content="website" />
  <meta property="og:url" content="{safe_base}/get-skill" />
  <script type="application/ld+json">{schema_json}</script>
  <style>
    :root {{
      --bg: #070b14;
      --bg-card: #0f172a;
      --bg-card-2: #111c33;
      --border: #1e293b;
      --border-hi: #334155;
      --text: #f8fafc;
      --muted: #94a3b8;
      --accent: #22c55e;
      --accent-dark: #052e16;
      --cyan: #38bdf8;
      --red: #ef4444;
      --red-bg: rgba(239, 68, 68, 0.14);
      --amber: #f59e0b;
    }}
    * {{ box-sizing: border-box; }}
    html {{ scroll-behavior: smooth; }}
    body {{
      margin: 0;
      font-family: Inter, ui-sans-serif, system-ui, -apple-system, Segoe UI, Roboto, sans-serif;
      background:
        radial-gradient(900px 450px at 15% -5%, rgba(34, 197, 94, 0.14), transparent 60%),
        radial-gradient(750px 400px at 85% 0%, rgba(56, 189, 248, 0.12), transparent 60%),
        var(--bg);
      color: var(--text);
      line-height: 1.55;
    }}
    a {{ color: inherit; }}
    .container {{ max-width: 1120px; margin: 0 auto; padding: 0 20px; }}

    /* Nav */
    header {{
      position: sticky; top: 0; z-index: 40;
      backdrop-filter: blur(12px);
      background: rgba(7, 11, 20, 0.82);
      border-bottom: 1px solid var(--border);
    }}
    .nav {{
      display: flex; align-items: center; justify-content: space-between;
      height: 66px; gap: 16px;
    }}
    .brand {{
      display: flex; align-items: center; gap: 10px;
      font-weight: 800; font-size: 18px; letter-spacing: -0.02em; text-decoration: none;
    }}
    .brand-dot {{
      width: 28px; height: 28px; border-radius: 8px;
      background: linear-gradient(135deg, #22c55e, #0ea5e9);
      display: inline-flex; align-items: center; justify-content: center;
      color: #03130a; font-weight: 900; font-size: 14px;
    }}
    .nav-links {{ display: flex; align-items: center; gap: 22px; font-size: 14px; color: var(--muted); }}
    .nav-links a {{ text-decoration: none; }}
    .nav-links a:hover {{ color: var(--text); }}
    .nav-cta {{
      background: var(--accent); color: var(--accent-dark) !important;
      padding: 8px 14px; border-radius: 9px; font-weight: 700; text-decoration: none;
    }}

    /* Hero */
    .hero {{ padding: 56px 0 40px; }}
    .hero-grid {{
      display: grid; grid-template-columns: 1.12fr 0.88fr; gap: 36px; align-items: center;
    }}
    .pill {{
      display: inline-flex; align-items: center; gap: 8px;
      padding: 6px 12px; border-radius: 999px;
      background: rgba(34, 197, 94, 0.12); border: 1px solid rgba(34, 197, 94, 0.3);
      color: #86efac; font-size: 12.5px; font-weight: 600; margin-bottom: 18px;
    }}
    .pill .dot {{ width: 8px; height: 8px; border-radius: 999px; background: var(--accent); }}
    h1 {{
      font-size: clamp(32px, 4.4vw, 50px);
      line-height: 1.08; letter-spacing: -0.03em; margin: 0 0 16px;
    }}
    .lead {{ font-size: 17px; color: #cbd5e1; margin: 0 0 24px; max-width: 580px; }}
    .cta-row {{ display: flex; flex-wrap: wrap; gap: 10px; margin-bottom: 18px; }}
    .btn {{
      display: inline-flex; align-items: center; justify-content: center; gap: 8px;
      padding: 12px 18px; border-radius: 10px; font-weight: 700; font-size: 14.5px;
      text-decoration: none; cursor: pointer; border: 1px solid transparent; transition: transform .12s ease, opacity .12s ease;
    }}
    .btn:hover {{ transform: translateY(-1px); opacity: 0.95; }}
    .btn-primary {{ background: var(--accent); color: var(--accent-dark); }}
    .btn-secondary {{ background: var(--bg-card-2); color: var(--text); border-color: var(--border-hi); }}
    .btn-pro {{ background: linear-gradient(135deg, #22c55e, #10b981); color: #052e16; width: 100%; }}

    .copy-box {{
      display: flex; align-items: center; justify-content: space-between; gap: 10px;
      background: #0b1222; border: 1px solid var(--border-hi); border-radius: 12px;
      padding: 10px 12px; max-width: 560px;
    }}
    .copy-box code {{
      font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
      font-size: 13px; color: var(--cyan); overflow-x: auto; white-space: nowrap;
    }}
    .copy-btn {{
      flex-shrink: 0; background: #1e293b; color: var(--text); border: 1px solid #334155;
      border-radius: 8px; padding: 7px 12px; font-size: 12.5px; font-weight: 700; cursor: pointer;
    }}
    .copy-btn:hover {{ background: #334155; }}
    .micro-trust {{ font-size: 12.5px; color: var(--muted); margin-top: 10px; }}

    /* Live Proof Card */
    .proof-card {{
      background: linear-gradient(180deg, #111b31 0%, #0b1222 100%);
      border: 1px solid var(--border-hi); border-radius: 18px; padding: 22px;
      box-shadow: 0 22px 60px rgba(0, 0, 0, 0.45);
    }}
    .proof-head {{
      display: flex; align-items: center; justify-content: space-between;
      border-bottom: 1px solid var(--border); padding-bottom: 14px; margin-bottom: 16px;
    }}
    .proof-title {{ font-size: 13px; color: var(--muted); text-transform: uppercase; letter-spacing: 0.06em; font-weight: 700; }}
    .badge-crit {{
      background: var(--red-bg); color: #fca5a5; border: 1px solid rgba(239, 68, 68, 0.45);
      padding: 4px 10px; border-radius: 999px; font-size: 12px; font-weight: 800;
    }}
    .company-row {{ display: flex; justify-content: space-between; align-items: baseline; margin-bottom: 14px; gap: 12px; }}
    .company-name {{ font-size: 18px; font-weight: 800; }}
    .company-num {{ font-family: monospace; color: var(--cyan); font-size: 13px; }}
    .score-meter {{
      display: flex; align-items: center; gap: 14px;
      background: rgba(239, 68, 68, 0.08); border: 1px solid rgba(239, 68, 68, 0.28);
      border-radius: 12px; padding: 14px; margin-bottom: 14px;
    }}
    .score-num {{ font-size: 34px; font-weight: 900; color: #f87171; line-height: 1; }}
    .score-desc {{ font-size: 13px; color: #fecaca; }}
    .signal-list {{ list-style: none; padding: 0; margin: 0 0 14px; display: grid; gap: 8px; font-size: 13.5px; }}
    .signal-list li {{
      display: flex; justify-content: space-between; align-items: center; gap: 10px;
      background: #0f172a; border: 1px solid var(--border); border-radius: 10px; padding: 9px 12px;
    }}
    .tag-ok {{ color: #86efac; font-weight: 700; font-size: 12px; }}
    .tag-bad {{ color: #fca5a5; font-weight: 700; font-size: 12px; font-family: monospace; }}
    .verdict {{
      font-size: 12.5px; color: #cbd5e1; background: #09101f; border-left: 3px solid var(--red);
      padding: 10px 12px; border-radius: 0 8px 8px 0;
    }}

    /* Trust strip */
    .trust-strip {{
      margin: 18px 0 48px; padding: 16px 20px; border-radius: 14px;
      background: rgba(15, 23, 42, 0.65); border: 1px solid var(--border);
      display: flex; flex-wrap: wrap; justify-content: space-between; gap: 14px;
      font-size: 13.5px; color: #cbd5e1;
    }}
    .trust-strip span {{ display: inline-flex; align-items: center; gap: 8px; }}

    /* Sections */
    section {{ padding: 38px 0; }}
    .section-head {{ margin-bottom: 24px; }}
    .section-head h2 {{ font-size: clamp(24px, 3vw, 34px); margin: 0 0 8px; letter-spacing: -0.02em; }}
    .section-head p {{ color: var(--muted); margin: 0; max-width: 680px; }}

    /* Install Tabs */
    .tabs {{ display: flex; flex-wrap: wrap; gap: 8px; margin-bottom: 14px; }}
    .tab-btn {{
      background: var(--bg-card); color: var(--muted); border: 1px solid var(--border);
      padding: 9px 15px; border-radius: 9px; font-weight: 700; font-size: 13.5px; cursor: pointer;
    }}
    .tab-btn.active {{ background: #1e293b; color: var(--text); border-color: var(--cyan); }}
    .tab-panel {{
      display: none; background: var(--bg-card); border: 1px solid var(--border);
      border-radius: 14px; padding: 22px;
    }}
    .tab-panel.active {{ display: block; }}
    .tab-panel ol {{ margin: 10px 0 0; padding-left: 20px; display: grid; gap: 10px; color: #e2e8f0; }}
    pre {{
      background: #070b14; border: 1px solid var(--border); border-radius: 10px;
      padding: 14px; overflow-x: auto; font-size: 13px; color: #38bdf8; margin: 12px 0 0;
    }}

    /* Tool Cards */
    .grid-4 {{ display: grid; grid-template-columns: repeat(2, 1fr); gap: 16px; }}
    .card {{
      background: var(--bg-card); border: 1px solid var(--border);
      border-radius: 14px; padding: 20px;
    }}
    .card-top {{ display: flex; justify-content: space-between; align-items: center; margin-bottom: 8px; gap: 8px; }}
    .tool-name {{ font-family: monospace; font-size: 15px; font-weight: 800; color: var(--cyan); }}
    .tier-free {{ background: rgba(34,197,94,0.14); color: #86efac; padding: 3px 9px; border-radius: 999px; font-size: 11.5px; font-weight: 700; }}
    .tier-pro {{ background: rgba(56,189,248,0.14); color: #7dd3fc; padding: 3px 9px; border-radius: 999px; font-size: 11.5px; font-weight: 700; }}
    .card p {{ margin: 0; color: var(--muted); font-size: 14px; }}

    /* Pricing */
    .pricing-grid {{ display: grid; grid-template-columns: repeat(2, 1fr); gap: 20px; align-items: stretch; }}
    .price-card {{
      background: var(--bg-card); border: 1px solid var(--border);
      border-radius: 16px; padding: 26px; display: flex; flex-direction: column; justify-content: space-between;
    }}
    .price-card.featured {{
      border-color: rgba(34, 197, 94, 0.55);
      background: linear-gradient(180deg, rgba(34,197,94,0.08), var(--bg-card) 45%);
    }}
    .price {{ font-size: 40px; font-weight: 900; margin: 10px 0 6px; letter-spacing: -0.03em; }}
    .price span {{ font-size: 15px; font-weight: 500; color: var(--muted); }}
    .feat-list {{ list-style: none; padding: 0; margin: 18px 0 24px; display: grid; gap: 10px; font-size: 14.5px; color: #e2e8f0; }}
    .feat-list li::before {{ content: "✓ "; color: var(--accent); font-weight: 900; }}

    /* FAQ */
    .faq-grid {{ display: grid; gap: 12px; }}
    details {{
      background: var(--bg-card); border: 1px solid var(--border);
      border-radius: 12px; padding: 15px 18px;
    }}
    summary {{ font-weight: 700; cursor: pointer; font-size: 15px; }}
    details p {{ margin: 10px 0 0; color: var(--muted); font-size: 14.5px; }}

    /* Footer */
    footer {{
      margin-top: 40px; border-top: 1px solid var(--border);
      padding: 28px 0 44px; color: var(--muted); font-size: 13px;
    }}
    .footer-flex {{ display: flex; flex-wrap: wrap; justify-content: space-between; gap: 16px; }}
    .footer-links {{ display: flex; flex-wrap: wrap; gap: 16px; }}
    .footer-links a {{ text-decoration: none; color: #cbd5e1; }}
    .footer-links a:hover {{ color: var(--accent); }}

    @media (max-width: 860px) {{
      .hero-grid, .grid-4, .pricing-grid {{ grid-template-columns: 1fr; }}
      .nav-links {{ display: none; }}
    }}
  </style>
</head>
<body>
  <header>
    <div class="container nav">
      <a class="brand" href="/get-skill?ref={safe_ref}">
        <span class="brand-dot">B</span>
        <span>BellosData <span style="color:#94a3b8;font-weight:500;">MCP</span></span>
      </a>
      <nav class="nav-links">
        <a href="#proof">Live Proof</a>
        <a href="#install">30-Second Setup</a>
        <a href="#tools">Tools</a>
        <a href="#pricing">Pricing</a>
        <a href="/llms.txt">Agent Docs</a>
        <a class="nav-cta" href="#pricing">Upgrade to Pro</a>
      </nav>
    </div>
  </header>

  <main class="container">
    <section class="hero" id="proof">
      <div class="hero-grid">
        <div>
          <div class="pill"><span class="dot"></span> Live Remote MCP · OAuth 2.1 · UK Open Government Licence v3.0</div>
          <h1>Vet Any UK Company in 5 Seconds Inside Your AI.</h1>
          <p class="lead">
            Stop manually cross-checking three UK government portals. Download our free <strong>UK Supplier KYB Skill</strong> and connect your AI to live <strong>Companies House</strong>, <strong>The Gazette insolvency notices</strong>, and <strong>FSA Food Hygiene Ratings</strong> with a deterministic 0–100 Risk Score.
          </p>

          <div class="cta-row">
            <a class="btn btn-primary" href="/download/skill/free?ref={safe_ref}&amp;client=claude">Download for Claude</a>
            <a class="btn btn-secondary" href="/download/skill/free?ref={safe_ref}&amp;client=chatgpt">Download for ChatGPT</a>
            <a class="btn btn-secondary" href="/download/skill/free?ref={safe_ref}&amp;client=gemini">Download for Gemini</a>
          </div>

          <div class="copy-box">
            <code id="mcpUrlText">{safe_mcp}</code>
            <button class="copy-btn" type="button" onclick="copyMcpUrl(this)">Copy MCP URL</button>
          </div>
          <div class="micro-trust">
            ✓ {free_limit} free UK company checks every month &nbsp;·&nbsp; ✓ Zero API keys (1-click email OAuth) &nbsp;·&nbsp; ✓ Zero hallucinated math
          </div>
        </div>

        <aside class="proof-card" aria-label="Example UK Risk Dossier">
          <div class="proof-head">
            <span class="proof-title">Why Companies House Alone Fails</span>
            <span class="badge-crit">CRITICAL · 95 / 100</span>
          </div>
          <div class="company-row">
            <span class="company-name">UK Construction Subcontractor</span>
            <span class="company-num">CRN · Live Cross-Join</span>
          </div>
          <div class="score-meter">
            <div class="score-num">95</div>
            <div class="score-desc">
              <strong>Hidden Insolvency Detected</strong><br />
              Companies House still showed <em>Active</em> weeks after High Court winding-up notices hit The Gazette.
            </div>
          </div>
          <ul class="signal-list">
            <li><span>Companies House Status</span><span class="tag-ok">Shows "Active"</span></li>
            <li><span>The Gazette Statutory Feed</span><span class="tag-bad">+55 WINDING_UP_PETITION</span></li>
            <li><span>Statutory Accounts Filing</span><span class="tag-bad">+20 OVERDUE_ACCOUNTS</span></li>
            <li><span>Registered Charges &amp; Churn</span><span class="tag-bad">+20 CHARGES + CHURN</span></li>
          </ul>
          <div class="verdict">
            <strong>AI Skill Verdict:</strong> <strong>DO NOT PAY DEPOSIT.</strong> Escalate for formal credit review before onboarding.
          </div>
        </aside>
      </div>

      <div class="trust-strip">
        <span>🏛️ <strong>Companies House</strong> Official REST API</span>
        <span>⚖️ <strong>The Gazette</strong> Insolvency Petitions</span>
        <span>🍽️ <strong>FSA FHRS</strong> Hygiene Entity Matching</span>
        <span>🧮 <strong>Deterministic 0–100</strong> Server-Side Scoring</span>
      </div>
    </section>

    <section id="install">
      <div class="section-head">
        <h2>Connect in 30 Seconds (No Coding Required)</h2>
        <p>Built for UK business owners, credit controllers, landlords, bookkeepers, and AI developers alike.</p>
      </div>

      <div class="tabs" role="tablist">
        <button class="tab-btn active" type="button" onclick="openTab('tab-claude', this)">Claude / ChatGPT (No Code)</button>
        <button class="tab-btn" type="button" onclick="openTab('tab-gemini', this)">Gemini Gems</button>
        <button class="tab-btn" type="button" onclick="openTab('tab-cursor', this)">Cursor / Claude Code (JSON)</button>
      </div>

      <div id="tab-claude" class="tab-panel active">
        <strong>Option 1: Hosted OAuth 2.1 — Zero API Tokens to Copy</strong>
        <ol>
          <li>Open <strong>Settings → Connectors → Add Custom Connector</strong> in Claude or ChatGPT and paste: <code>{safe_mcp}</code></li>
          <li>Click <strong>Connect</strong> and sign in with your email via our secure hosted OAuth screen.</li>
          <li>Click <strong>Download for Claude</strong> (or <strong>ChatGPT</strong>) above and attach <code>uk-supplier-kyb-check-SKILL.md</code> to your Project or Custom Instructions.</li>
          <li>Ask: <em>"Vet UK company 00445790 and tell me its risk score, active charges, and any Gazette insolvency notices."</em></li>
        </ol>
      </div>

      <div id="tab-gemini" class="tab-panel">
        <strong>Option 2: Gemini Gems Workflow</strong>
        <ol>
          <li>Click <strong>Download for Gemini</strong> above to save <code>uk-supplier-kyb-check-SKILL.md</code>.</li>
          <li>Create a new <strong>Gem</strong> in Gemini and paste the Skill runbook into Instructions.</li>
          <li>Attach the BellosData MCP endpoint <code>{safe_mcp}</code> and run your first 10 free checks/month.</li>
        </ol>
      </div>

      <div id="tab-cursor" class="tab-panel">
        <strong>Option 3: Developers (Cursor, Claude Code, MCP Clients)</strong>
        <p style="color:var(--muted);margin:6px 0 0;">Add the stateless 2026-07-28 Streamable HTTP endpoint to your MCP config or install our Agent Plugin <code>plugin.json</code>:</p>
        <pre><code>{cursor_json}</code></pre>
      </div>
    </section>

    <section id="tools">
      <div class="section-head">
        <h2>4 Tightly Scoped, Low-Token Statutory Tools</h2>
        <p>Returns compact ~300-token auditable dossiers with explicit ISO source timestamps instead of 40 KB raw HTML dumps.</p>
      </div>
      <div class="grid-4">
        <div class="card">
          <div class="card-top">
            <span class="tool-name">vet_uk_company</span>
            <span class="tier-free">FREE ({free_limit}/mo) &amp; PRO</span>
          </div>
          <p>Full KYB, credit-risk, insolvency, charges, director churn &amp; hygiene dossier for a single UK company by CRN or name + postcode.</p>
        </div>
        <div class="card">
          <div class="card-top">
            <span class="tool-name">batch_vet_uk_companies</span>
            <span class="tier-pro">PRO</span>
          </div>
          <p>Concurrently screens up to <strong>20 UK company numbers</strong> in a single call, ranked highest-risk first for supplier ledger sweeps.</p>
        </div>
        <div class="card">
          <div class="card-top">
            <span class="tool-name">scan_distressed_smbs</span>
            <span class="tier-pro">PRO</span>
          </div>
          <p>Live radar of recent Gazette winding-up petitions, administrations &amp; liquidations enriched with Companies House SIC, postcode &amp; directors.</p>
        </div>
        <div class="card">
          <div class="card-top">
            <span class="tool-name">scan_hygiene_compliance_triggers</span>
            <span class="tier-pro">PRO</span>
          </div>
          <p>Finds UK hospitality, food, retail &amp; care venues with poor FSA ratings (0–2), entity-matched to their owning Limited Company.</p>
        </div>
      </div>
    </section>

    <section id="pricing">
      <div class="section-head">
        <h2>Simple, Transparent Pricing</h2>
        <p>Start free with zero credit card required. Upgrade to Pro in one click when you need batch screening or live distress &amp; compliance radars.</p>
      </div>
      <div class="pricing-grid">
        <div class="price-card">
          <div>
            <span class="tier-free">STARTER</span>
            <h3 style="margin:10px 0 0;">Free Skill &amp; MCP</h3>
            <div class="price">$0 <span>/ month</span></div>
            <ul class="feat-list">
              <li>{free_limit} full <code>vet_uk_company</code> checks per month</li>
              <li>Free <code>uk-supplier-kyb-check</code> Agent Skill</li>
              <li>1-click hosted OAuth 2.1 (zero API keys)</li>
              <li>Deterministic 0–100 risk score + source timestamps</li>
            </ul>
          </div>
          <a class="btn btn-secondary" style="width:100%;" href="/download/skill/free?ref={safe_ref}&amp;client=claude">Download Free Skill</a>
        </div>

        <div class="price-card featured">
          <div>
            <span class="tier-pro">MOST POPULAR FOR TEAMS &amp; OPERATORS</span>
            <h3 style="margin:10px 0 0;">BellosData Pro</h3>
            <div class="price">$29 <span>/ month</span></div>
            <ul class="feat-list">
              <li><strong>Unlimited</strong> single UK company KYB checks</li>
              <li><strong>Batch Screening</strong> up to 20 companies per prompt</li>
              <li><strong>Live Gazette Insolvency Radar</strong> (filter by SIC &amp; postcode)</li>
              <li><strong>FSA Hygiene Compliance Leads</strong> matched to Ltd directors</li>
              <li>Instant auto-activation via Stripe · Cancel anytime</li>
            </ul>
          </div>
          <a class="btn btn-pro" href="{safe_upgrade}" target="_blank" rel="noopener">Upgrade to BellosData Pro — $29/mo →</a>
        </div>
      </div>
    </section>

    <section id="faq">
      <div class="section-head">
        <h2>Frequently Asked Questions</h2>
      </div>
      <div class="faq-grid">
        <details open>
          <summary>How is this different from checking Companies House manually?</summary>
          <p>Companies House often continues listing a company as <em>Active</em> days or weeks after a High Court winding-up petition is published in The Gazette. BellosData cross-joins Companies House, The Gazette, and FSA Hygiene Ratings in one 5-second call with conservative name + postcode entity matching.</p>
        </details>
        <details>
          <summary>Do I need to be a developer or manage API keys?</summary>
          <p>No. Non-technical users connect via hosted browser OAuth 2.1 inside Claude or ChatGPT Connectors with just an email address—no raw API tokens to copy or rotate.</p>
        </details>
        <details>
          <summary>How does Pro activation work after checkout?</summary>
          <p>Use the same email at Stripe Checkout that you sign into BellosData OAuth with. Our HMAC-verified Stripe webhook automatically upgrades your account to Pro in real time—no support tickets or waiting.</p>
        </details>
        <details>
          <summary>Is BellosData a regulated credit reference agency?</summary>
          <p>No. BellosData is a B2B software and data-workflow platform that structures official UK public-sector open data (licensed under Open Government Licence v3.0) for automated research. Always perform independent legal or financial diligence for binding credit decisions.</p>
        </details>
      </div>
    </section>
  </main>

  <footer>
    <div class="container footer-flex">
      <div>
        <strong>BellosData</strong> · UK Business Risk, Insolvency &amp; Compliance MCP (v{escape(__version__)})<br />
        Contains public sector information licensed under the <strong>Open Government Licence v3.0</strong> (Companies House, The Gazette, Food Standards Agency).
      </div>
      <div class="footer-links">
        <a href="/llms.txt">/llms.txt</a>
        <a href="/.well-known/mcp.json">mcp.json</a>
        <a href="/privacy">Privacy</a>
        <a href="/terms">Terms</a>
        <a href="mailto:timi@bellosdata.co.uk">Support</a>
      </div>
    </div>
  </footer>

  <script>
    function copyMcpUrl(btn) {{
      var text = document.getElementById('mcpUrlText').textContent.trim();
      navigator.clipboard.writeText(text).then(function() {{
        var prev = btn.textContent;
        btn.textContent = 'Copied ✓';
        setTimeout(function() {{ btn.textContent = prev; }}, 1800);
      }});
    }}
    function openTab(panelId, btn) {{
      document.querySelectorAll('.tab-panel').forEach(function(p) {{ p.classList.remove('active'); }});
      document.querySelectorAll('.tab-btn').forEach(function(b) {{ b.classList.remove('active'); }});
      document.getElementById(panelId).classList.add('active');
      btn.classList.add('active');
    }}
  </script>
</body>
</html>"""


def render_legal_page(*, title: str, heading: str, body_html: str) -> str:
    """Render clean Privacy Policy or Terms of Service pages for Stripe & B2B buyer trust."""
    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>{escape(title)} — BellosData</title>
  <style>
    body {{ font-family: system-ui, -apple-system, sans-serif; background: #070b14; color: #e2e8f0; margin: 0; padding: 36px 20px; line-height: 1.65; }}
    .wrap {{ max-width: 760px; margin: 0 auto; background: #0f172a; border: 1px solid #1e293b; border-radius: 14px; padding: 32px; }}
    h1 {{ margin-top: 0; color: #f8fafc; }}
    h2 {{ color: #f8fafc; font-size: 18px; margin-top: 24px; }}
    a {{ color: #38bdf8; }}
  </style>
</head>
<body>
  <div class="wrap">
    <p><a href="/get-skill">← Back to BellosData MCP</a></p>
    <h1>{escape(heading)}</h1>
    {body_html}
  </div>
</body>
</html>"""
