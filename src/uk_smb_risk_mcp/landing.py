"""Science-backed, high-trust UK Fintech Light-Mode landing page, legal pages & plain-English UI."""

from html import escape
import json

from uk_smb_risk_mcp import __version__

BELLOSDATA_LOGO_SVG = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 230 40" width="184" height="32" fill="none" role="img" aria-label="BellosData">
  <rect x="0" y="2" width="36" height="36" rx="9" fill="#0F2942"/>
  <path d="M18 7.5L28.5 11.8V19.6C28.5 26.2 24 31 18 33C12 31 7.5 26.2 7.5 19.6V11.8L18 7.5Z" fill="#163859" stroke="#10B981" stroke-width="1.8"/>
  <rect x="12" y="21.5" width="3.2" height="6.5" rx="1" fill="#E2E8F0"/>
  <rect x="16.4" y="17.5" width="3.2" height="10.5" rx="1" fill="#34D399"/>
  <rect x="20.8" y="13.5" width="3.2" height="14.5" rx="1" fill="#10B981"/>
  <text x="46" y="27" font-family="'Plus Jakarta Sans', Inter, system-ui, -apple-system, sans-serif" font-size="22" font-weight="800" letter-spacing="-0.5" fill="#0F2942">Bellos<tspan fill="#10B981">Data</tspan></text>
</svg>"""


def render_landing_page(
    *,
    base_url: str,
    upgrade_checkout_url: str,
    ref: str = "direct",
    free_limit: int = 10,
    experiment_variant: str = "v2_light_gbp19_livepreview",
    customer_portal_url: str = "",
) -> str:
    """Render the science-backed Light-Mode SaaS landing page (humans first, AI agents preserved)."""
    base = base_url.rstrip("/")
    mcp_url = f"{base}/mcp/"
    safe_ref = escape(ref)
    safe_base = escape(base)
    safe_mcp = escape(mcp_url)
    safe_upgrade = escape(upgrade_checkout_url)
    safe_variant = escape(experiment_variant)
    portal_link_html = (
        f'<a href="{escape(customer_portal_url)}" target="_blank" rel="noopener">Manage / Cancel Subscription</a>'
        if customer_portal_url.strip()
        else ""
    )

    schema_graph = {
        "@context": "https://schema.org",
        "@graph": [
            {
                "@type": "SoftwareApplication",
                "name": "BellosData UK Company Safety & Insolvency Checker (MCP + AI Assistant)",
                "applicationCategory": "BusinessApplication",
                "operatingSystem": "Web, ChatGPT, Claude, Gemini, Cursor",
                "softwareVersion": __version__,
                "url": f"{base}/get-skill",
                "description": (
                    "Check if any UK company is safe to pay in 5 seconds inside ChatGPT, Claude, Gemini, or Cursor. "
                    "Cross-joins official UK Companies House filings, The Gazette winding-up petitions, and "
                    "Food Standards Agency hygiene ratings into a clear 0-100 risk score."
                ),
                "offers": [
                    {
                        "@type": "Offer",
                        "name": "Starter Free Forever",
                        "price": "0",
                        "priceCurrency": "GBP",
                        "description": f"{free_limit} free UK company safety checks every month with no card required.",
                    },
                    {
                        "@type": "Offer",
                        "name": "BellosData Pro (Founding Launch Price)",
                        "price": "19",
                        "priceCurrency": "GBP",
                        "description": (
                            "7-day free trial, then £19/month. Unlimited single checks, batch screen up to 20 suppliers, "
                            "daily insolvency radar, and food hygiene warning finder."
                        ),
                    },
                ],
            },
            {
                "@type": "FAQPage",
                "mainEntity": [
                    {
                        "@type": "Question",
                        "name": "How can I check if a UK supplier or builder is safe to pay using ChatGPT or Claude?",
                        "acceptedAnswer": {
                            "@type": "Answer",
                            "text": (
                                f"Connect BellosData at {mcp_url} by signing in with your email (no passwords or technical keys) "
                                "and download our free UK Company Safety Assistant guide. It checks Companies House, The Gazette "
                                "winding-up petitions, and Food Hygiene Ratings together in 5 seconds."
                            ),
                        },
                    },
                    {
                        "@type": "Question",
                        "name": "Why isn't checking Companies House alone enough?",
                        "acceptedAnswer": {
                            "@type": "Answer",
                            "text": (
                                "Companies House frequently still shows a company as Active days or weeks after a High Court "
                                "winding-up petition has been published in The Gazette. BellosData cross-checks all three official "
                                "UK government sources in one 5-second check."
                            ),
                        },
                    },
                    {
                        "@type": "Question",
                        "name": "Do I need technical skills or API keys to use BellosData?",
                        "acceptedAnswer": {
                            "@type": "Answer",
                            "text": (
                                f"No. Non-technical UK business owners connect with just an email address and get {free_limit} "
                                "free company checks every month with no credit card required."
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
<html lang="en-GB">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>BellosData — Check if Any UK Company Is Safe to Pay in 5 Seconds</title>
  <meta name="description" content="Don't lose a deposit to a supplier with a hidden winding-up petition. Check official UK Companies House, The Gazette court notices, and Food Hygiene Ratings in 5 seconds inside ChatGPT or Claude. 10 free checks/month." />
  <link rel="canonical" href="{safe_base}/" />
  <link rel="icon" type="image/svg+xml" href="/favicon.svg" />
  <meta property="og:title" content="BellosData — Check if Any UK Company Is Safe to Pay in 5 Seconds" />
  <meta property="og:description" content="Official UK Companies House + Gazette winding-up petitions + Food Hygiene Ratings inside ChatGPT &amp; Claude. 10 free checks/month, no card required." />
  <meta property="og:type" content="website" />
  <meta property="og:url" content="{safe_base}/" />
  <meta property="og:image" content="{safe_base}/brand/icon.jpg" />
  <link rel="preconnect" href="https://fonts.googleapis.com" />
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin />
  <link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=Plus+Jakarta+Sans:wght@700;800&display=swap" rel="stylesheet" />
  <script type="application/ld+json">{schema_json}</script>
  <style>
    :root {{
      --navy: #0F2942;
      --navy-soft: #163859;
      --slate: #334155;
      --muted: #64748B;
      --canvas: #F8FAFC;
      --white: #FFFFFF;
      --border: #E2E8F0;
      --border-strong: #CBD5E1;
      --emerald: #10B981;
      --emerald-dark: #059669;
      --emerald-bg: #ECFDF5;
      --amber: #F59E0B;
      --amber-bg: #FFFBEB;
      --red: #EF4444;
      --red-bg: #FEF2F2;
      --shadow-sm: 0 1px 2px rgba(15, 41, 66, 0.05);
      --shadow-md: 0 10px 30px rgba(15, 41, 66, 0.07);
    }}
    * {{ box-sizing: border-box; }}
    html {{ scroll-behavior: smooth; }}
    body {{
      margin: 0;
      font-family: 'Inter', system-ui, -apple-system, Segoe UI, Roboto, sans-serif;
      background: var(--canvas);
      color: var(--navy);
      line-height: 1.6;
      -webkit-font-smoothing: antialiased;
    }}
    h1, h2, h3 {{ font-family: 'Plus Jakarta Sans', 'Inter', system-ui, sans-serif; color: var(--navy); }}
    a {{ color: inherit; }}
    .container {{ max-width: 1120px; margin: 0 auto; padding: 0 20px; }}

    /* Top Nav */
    header {{
      position: sticky; top: 0; z-index: 40;
      background: rgba(255, 255, 255, 0.92);
      backdrop-filter: blur(10px);
      border-bottom: 1px solid var(--border);
    }}
    .nav {{
      display: flex; align-items: center; justify-content: space-between;
      height: 68px; gap: 16px;
    }}
    .nav-links {{ display: flex; align-items: center; gap: 24px; font-size: 14.5px; font-weight: 500; color: var(--slate); }}
    .nav-links a {{ text-decoration: none; }}
    .nav-links a:hover {{ color: var(--navy); }}
    .nav-cta {{
      background: var(--navy); color: var(--white) !important;
      padding: 9px 16px; border-radius: 9px; font-weight: 700; font-size: 14px; text-decoration: none;
    }}
    .nav-cta:hover {{ background: var(--navy-soft); }}

    /* Hero */
    .hero {{ padding: 48px 0 36px; }}
    .hero-grid {{
      display: grid; grid-template-columns: 1.15fr 0.85fr; gap: 36px; align-items: start;
    }}
    .trust-pill {{
      display: inline-flex; align-items: center; gap: 8px;
      padding: 6px 13px; border-radius: 999px;
      background: var(--emerald-bg); border: 1px solid #A7F3D0;
      color: #065F46; font-size: 13px; font-weight: 600; margin-bottom: 16px;
    }}
    .trust-pill .dot {{ width: 8px; height: 8px; border-radius: 999px; background: var(--emerald); }}
    h1 {{
      font-size: clamp(32px, 4.3vw, 48px);
      line-height: 1.09; letter-spacing: -0.03em; margin: 0 0 16px;
    }}
    .lead {{ font-size: 17.5px; color: var(--slate); margin: 0 0 24px; max-width: 590px; }}

    /* Live Wise-Style Instant Check Box */
    .preview-box {{
      background: var(--white);
      border: 1.5px solid var(--border-strong);
      border-radius: 16px;
      padding: 18px;
      box-shadow: var(--shadow-md);
      margin-bottom: 18px;
    }}
    .preview-label {{
      font-size: 13px; font-weight: 700; color: var(--navy);
      display: flex; justify-content: space-between; align-items: center;
      margin-bottom: 10px;
    }}
    .preview-label span {{ font-weight: 500; color: var(--muted); font-size: 12.5px; }}
    .preview-form {{ display: flex; gap: 10px; flex-wrap: wrap; }}
    .preview-input {{
      flex: 1 1 240px; padding: 13px 15px; border-radius: 10px;
      border: 1.5px solid var(--border-strong); font-size: 15px; color: var(--navy);
      background: var(--canvas); font-family: inherit;
    }}
    .preview-input:focus {{ outline: none; border-color: var(--emerald); background: var(--white); }}
    .btn {{
      display: inline-flex; align-items: center; justify-content: center; gap: 8px;
      padding: 12px 18px; border-radius: 10px; font-weight: 700; font-size: 14.5px;
      text-decoration: none; cursor: pointer; border: 1.5px solid transparent;
      transition: transform .12s ease, background .12s ease;
    }}
    .btn:hover {{ transform: translateY(-1px); }}
    .btn-primary {{ background: var(--emerald); color: #FFFFFF; }}
    .btn-primary:hover {{ background: var(--emerald-dark); }}
    .btn-navy {{ background: var(--navy); color: #FFFFFF; }}
    .btn-navy:hover {{ background: var(--navy-soft); }}
    .btn-outline {{ background: var(--white); color: var(--navy); border-color: var(--border-strong); }}
    .btn-outline:hover {{ background: var(--canvas); }}

    .preview-result {{
      display: none; margin-top: 14px; padding: 16px; border-radius: 12px;
      border: 1px solid var(--border); background: var(--canvas);
    }}
    .preview-result.show {{ display: block; }}
    .res-top {{ display: flex; justify-content: space-between; align-items: center; gap: 12px; flex-wrap: wrap; margin-bottom: 8px; }}
    .res-company {{ font-weight: 800; font-size: 16px; color: var(--navy); }}
    .res-pill {{ padding: 4px 10px; border-radius: 999px; font-size: 12px; font-weight: 800; }}
    .pill-low {{ background: var(--emerald-bg); color: #065F46; border: 1px solid #A7F3D0; }}
    .pill-mod {{ background: var(--amber-bg); color: #92400E; border: 1px solid #FDE68A; }}
    .pill-high {{ background: var(--red-bg); color: #991B1B; border: 1px solid #FECACA; }}
    .res-meta {{ font-size: 13.5px; color: var(--slate); display: grid; gap: 5px; margin-bottom: 10px; }}
    .res-cta {{ font-size: 13.5px; font-weight: 700; color: var(--emerald-dark); text-decoration: none; }}

    .micro-trust {{
      display: flex; flex-wrap: wrap; gap: 14px; font-size: 13px; color: var(--muted); font-weight: 500;
    }}

    /* Proof Card (Right Column) */
    .proof-card {{
      background: var(--white);
      border: 1px solid var(--border);
      border-radius: 18px;
      padding: 22px;
      box-shadow: var(--shadow-md);
    }}
    .proof-head {{
      display: flex; align-items: center; justify-content: space-between;
      border-bottom: 1px solid var(--border); padding-bottom: 12px; margin-bottom: 14px;
    }}
    .proof-kicker {{ font-size: 12px; font-weight: 800; letter-spacing: 0.06em; text-transform: uppercase; color: var(--muted); }}
    .badge-crit {{
      background: var(--red-bg); color: #991B1B; border: 1px solid #FECACA;
      padding: 4px 10px; border-radius: 999px; font-size: 12px; font-weight: 800;
    }}
    .compare-grid {{ display: grid; grid-template-columns: 1fr 1fr; gap: 10px; margin-bottom: 14px; }}
    .compare-box {{ padding: 12px; border-radius: 10px; border: 1px solid var(--border); font-size: 13px; }}
    .compare-ch {{ background: #F0FDF4; border-color: #BBF7D0; }}
    .compare-bd {{ background: var(--red-bg); border-color: #FECACA; }}
    .compare-box strong {{ display: block; font-size: 12px; text-transform: uppercase; letter-spacing: 0.04em; margin-bottom: 4px; }}
    .signal-list {{ list-style: none; padding: 0; margin: 0 0 14px; display: grid; gap: 8px; font-size: 13.5px; }}
    .signal-list li {{
      display: flex; justify-content: space-between; align-items: center; gap: 8px;
      background: var(--canvas); border: 1px solid var(--border); border-radius: 9px; padding: 8px 12px;
    }}
    .pts-bad {{ color: #B91C1C; font-weight: 800; font-size: 12.5px; }}
    .verdict-box {{
      background: var(--navy); color: var(--white); border-radius: 10px;
      padding: 12px 14px; font-size: 13.5px;
    }}
    .verdict-box strong {{ color: #6EE7B7; }}

    /* Official Data Trust Strip */
    .trust-bar {{
      margin: 26px 0 40px; padding: 16px 22px; border-radius: 14px;
      background: var(--white); border: 1px solid var(--border); box-shadow: var(--shadow-sm);
      display: flex; flex-wrap: wrap; justify-content: space-between; gap: 14px;
      font-size: 13.5px; color: var(--slate); font-weight: 600;
    }}

    /* Sections */
    section {{ padding: 36px 0; }}
    .section-head {{ margin-bottom: 24px; }}
    .section-head h2 {{ font-size: clamp(24px, 3vw, 34px); margin: 0 0 8px; letter-spacing: -0.025em; }}
    .section-head p {{ color: var(--slate); margin: 0; max-width: 680px; font-size: 16px; }}

    /* 3-Step Non-Technical Setup */
    .steps-grid {{ display: grid; grid-template-columns: repeat(3, 1fr); gap: 18px; margin-bottom: 20px; }}
    .step-card {{
      background: var(--white); border: 1px solid var(--border); border-radius: 14px;
      padding: 20px; box-shadow: var(--shadow-sm);
    }}
    .step-num {{
      width: 30px; height: 30px; border-radius: 999px; background: var(--navy); color: var(--white);
      display: inline-flex; align-items: center; justify-content: center; font-weight: 800; font-size: 14px; margin-bottom: 12px;
    }}
    .step-card h3 {{ margin: 0 0 6px; font-size: 17px; }}
    .step-card p {{ margin: 0; color: var(--slate); font-size: 14.5px; }}

    .setup-bar {{
      background: var(--white); border: 1px solid var(--border); border-radius: 16px;
      padding: 20px; display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 16px;
      box-shadow: var(--shadow-sm);
    }}
    .copy-box {{
      display: flex; align-items: center; gap: 10px; background: var(--canvas);
      border: 1px solid var(--border-strong); border-radius: 10px; padding: 8px 10px; max-width: 100%;
    }}
    .copy-box code {{
      font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
      font-size: 13px; color: var(--navy); overflow-x: auto; white-space: nowrap;
    }}
    .dl-row {{ display: flex; flex-wrap: wrap; gap: 10px; }}

    /* 4 Plain-English Capabilities */
    .grid-2 {{ display: grid; grid-template-columns: repeat(2, 1fr); gap: 16px; }}
    .feat-card {{
      background: var(--white); border: 1px solid var(--border); border-radius: 14px;
      padding: 20px; box-shadow: var(--shadow-sm);
    }}
    .feat-top {{ display: flex; justify-content: space-between; align-items: center; gap: 8px; margin-bottom: 8px; }}
    .feat-title {{ font-size: 16.5px; font-weight: 800; color: var(--navy); }}
    .tag-free {{ background: var(--emerald-bg); color: #065F46; padding: 3px 9px; border-radius: 999px; font-size: 11.5px; font-weight: 800; }}
    .tag-pro {{ background: #EFF6FF; color: #1E40AF; padding: 3px 9px; border-radius: 999px; font-size: 11.5px; font-weight: 800; }}
    .feat-card p {{ margin: 0; color: var(--slate); font-size: 14.5px; }}

    /* Pricing (3 Clean Tiers — Hick's Law + Anchoring) */
    .pricing-grid {{ display: grid; grid-template-columns: repeat(3, 1fr); gap: 18px; align-items: stretch; }}
    .price-card {{
      background: var(--white); border: 1px solid var(--border); border-radius: 16px;
      padding: 24px; display: flex; flex-direction: column; justify-content: space-between;
      box-shadow: var(--shadow-sm);
    }}
    .price-card.featured {{
      border: 2px solid var(--emerald);
      box-shadow: 0 14px 36px rgba(16, 185, 129, 0.14);
      position: relative;
    }}
    .price-line {{ display: flex; align-items: baseline; gap: 8px; margin: 12px 0 4px; }}
    .price-big {{ font-size: 38px; font-weight: 800; color: var(--navy); letter-spacing: -0.03em; line-height: 1; }}
    .price-strike {{ font-size: 18px; color: var(--muted); text-decoration: line-through; font-weight: 600; }}
    .price-per {{ font-size: 14px; color: var(--muted); }}
    .trial-note {{ font-size: 13px; color: #065F46; font-weight: 700; margin-bottom: 14px; }}
    .check-list {{ list-style: none; padding: 0; margin: 14px 0 22px; display: grid; gap: 9px; font-size: 14px; color: var(--slate); }}
    .check-list li::before {{ content: "✓ "; color: var(--emerald-dark); font-weight: 900; }}
    .anchor-note {{
      margin-top: 16px; text-align: center; font-size: 13.5px; color: var(--muted);
    }}

    /* FAQ & Collapsed Developer Accordion */
    .faq-grid {{ display: grid; gap: 10px; }}
    details {{
      background: var(--white); border: 1px solid var(--border); border-radius: 12px;
      padding: 15px 18px; box-shadow: var(--shadow-sm);
    }}
    summary {{ font-weight: 700; cursor: pointer; font-size: 15px; color: var(--navy); }}
    details p {{ margin: 10px 0 0; color: var(--slate); font-size: 14.5px; }}
    pre {{
      background: var(--navy); color: #E2E8F0; border-radius: 10px; padding: 14px;
      overflow-x: auto; font-size: 13px; margin: 12px 0 0;
    }}

    /* Footer */
    footer {{
      margin-top: 44px; background: var(--white); border-top: 1px solid var(--border);
      padding: 30px 0 42px; color: var(--muted); font-size: 13px;
    }}
    .footer-flex {{ display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center; gap: 18px; }}
    .footer-links {{ display: flex; flex-wrap: wrap; gap: 18px; font-weight: 500; }}
    .footer-links a {{ text-decoration: none; color: var(--slate); }}
    .footer-links a:hover {{ color: var(--emerald-dark); }}

    @media (max-width: 900px) {{
      .hero-grid, .steps-grid, .grid-2, .pricing-grid {{ grid-template-columns: 1fr; }}
      .nav-links {{ display: none; }}
    }}
  </style>
</head>
<body>
  <header>
    <div class="container nav">
      <a href="/?ref={safe_ref}" style="display:inline-flex;align-items:center;text-decoration:none;">
        {BELLOSDATA_LOGO_SVG}
      </a>
      <nav class="nav-links">
        <a href="#how-it-works">How It Works</a>
        <a href="#checks">What It Checks</a>
        <a href="#pricing">Pricing</a>
        <a href="#faq">FAQ</a>
        <a class="nav-cta" href="#pricing" onclick="trackEvent('cta_click', {{button_id:'nav_start_free'}})">Start Free</a>
      </nav>
    </div>
  </header>

  <main class="container">
    <section class="hero">
      <div class="hero-grid">
        <div>
          <div class="trust-pill"><span class="dot"></span> Official UK Government Data · Works in ChatGPT &amp; Claude · 10 Free Checks/Month</div>
          <h1>Check if Any UK Company Is Safe to Pay — in 5 Seconds.</h1>
          <p class="lead">
            Don't lose a £5,000 deposit to a supplier facing a hidden winding-up petition. BellosData checks <strong>Companies House</strong>, <strong>The Gazette court notices</strong>, and <strong>Food Hygiene Ratings</strong> together inside ChatGPT, Claude, or Gemini — in plain English, with zero guesswork.
          </p>

          <!-- Wise-Style Pre-Commitment Live Proof Widget -->
          <div class="preview-box">
            <div class="preview-label">
              Try a real UK company check right now (free, no sign-up)
              <span>Live official UK feeds</span>
            </div>
            <form class="preview-form" onsubmit="runLivePreview(event)">
              <input id="previewQuery" class="preview-input" type="text" required placeholder="Type any UK company name or number (e.g. Tesco or 00445790)" />
              <button id="previewBtn" class="btn btn-primary" type="submit">Check Company →</button>
            </form>
            <div id="previewResult" class="preview-result" aria-live="polite"></div>
          </div>

          <div class="micro-trust">
            <span>✓ {free_limit} free checks every month</span>
            <span>✓ No credit card needed</span>
            <span>✓ Sign in with just your email (no passwords or keys)</span>
          </div>
        </div>

        <aside class="proof-card" aria-label="Real UK Risk Example">
          <div class="proof-head">
            <span class="proof-kicker">The Blind Spot Companies House Misses</span>
            <span class="badge-crit">DO NOT PAY · 95 / 100</span>
          </div>
          <div class="compare-grid">
            <div class="compare-box compare-ch">
              <strong style="color:#166534;">Companies House Alone</strong>
              Shows <b>"Active"</b> — looks completely normal at a glance.
            </div>
            <div class="compare-box compare-bd">
              <strong style="color:#991B1B;">BellosData (5 Seconds)</strong>
              Catches <b>2 High Court Winding-Up Petitions</b> published in The Gazette.
            </div>
          </div>
          <ul class="signal-list">
            <li><span>High Court Winding-Up Petition (The Gazette)</span><span class="pts-bad">+55 pts</span></li>
            <li><span>Statutory Accounts Overdue</span><span class="pts-bad">+20 pts</span></li>
            <li><span>Active Lender Charges &amp; Director Resignations</span><span class="pts-bad">+20 pts</span></li>
          </ul>
          <div class="verdict-box">
            <strong>Plain-English Verdict:</strong> Hold your deposit. Ask for full protection or choose an alternative supplier before paying.
          </div>
        </aside>
      </div>

      <div class="trust-bar">
        <span>🏛️ UK Companies House (Live Official Records)</span>
        <span>⚖️ The Gazette (High Court Insolvency Notices)</span>
        <span>🍽️ Food Standards Agency (Hygiene &amp; Closure Warnings)</span>
        <span>🧮 Transparent 0–100 Safety Score (Zero AI Guesswork)</span>
      </div>
    </section>

    <section id="how-it-works">
      <div class="section-head">
        <h2>Add to ChatGPT, Claude, or Gemini in 30 Seconds</h2>
        <p>Built for UK builders, landlords, bookkeepers, credit controllers, and small business owners — zero coding required.</p>
      </div>

      <div class="steps-grid">
        <div class="step-card">
          <div class="step-num">1</div>
          <h3>Copy Your Setup Link</h3>
          <p>Paste the link below into <strong>Settings → Connectors</strong> inside ChatGPT or Claude.</p>
        </div>
        <div class="step-card">
          <div class="step-num">2</div>
          <h3>Sign In With Your Email</h3>
          <p>Click <strong>Connect</strong> and enter your email. No passwords to remember and no technical keys to copy.</p>
        </div>
        <div class="step-card">
          <div class="step-num">3</div>
          <h3>Download Your Free Guide</h3>
          <p>Attach our 1-page Assistant Guide so your AI always checks all 3 UK registries and gives a clear Go / Caution / Do-Not-Pay answer.</p>
        </div>
      </div>

      <div class="setup-bar">
        <div class="copy-box">
          <code id="mcpUrlText">{safe_mcp}</code>
          <button class="btn btn-navy" style="padding:8px 13px;font-size:13px;" type="button" onclick="copyMcpUrl(this)">Copy MCP URL</button>
        </div>
        <div class="dl-row">
          <a class="btn btn-primary" href="/download/skill/free?ref={safe_ref}&amp;client=claude" onclick="trackEvent('cta_click', {{button_id:'download_claude'}})">Download for Claude</a>
          <a class="btn btn-outline" href="/download/skill/free?ref={safe_ref}&amp;client=chatgpt" onclick="trackEvent('cta_click', {{button_id:'download_chatgpt'}})">Download for ChatGPT</a>
          <a class="btn btn-outline" href="/download/skill/free?ref={safe_ref}&amp;client=gemini" onclick="trackEvent('cta_click', {{button_id:'download_gemini'}})">Download for Gemini</a>
        </div>
      </div>
    </section>

    <section id="checks">
      <div class="section-head">
        <h2>4 Instant Safety &amp; Lead Checks — One Plain-English Answer</h2>
        <p>Every score shows exactly which official UK record triggered it and the exact date checked.</p>
      </div>
      <div class="grid-2">
        <div class="feat-card">
          <div class="feat-top">
            <span class="feat-title">Instant Single Company Check</span>
            <span class="tag-free">FREE ({free_limit}/mo) &amp; PRO</span>
          </div>
          <p>Type any UK company name or number to check filing status, overdue accounts, director exits, lender charges, court insolvency notices, and hygiene warnings.</p>
        </div>
        <div class="feat-card">
          <div class="feat-top">
            <span class="feat-title">Check Up to 20 Suppliers at Once</span>
            <span class="tag-pro">PRO</span>
          </div>
          <p>Paste a full list of up to 20 UK suppliers, subcontractors, or tenants and get a ranked safety table sorted highest risk first in under 10 seconds.</p>
        </div>
        <div class="feat-card">
          <div class="feat-top">
            <span class="feat-title">Daily Insolvency &amp; Winding-Up Radar</span>
            <span class="tag-pro">PRO</span>
          </div>
          <p>Scan newly published Gazette winding-up petitions, administrations, and liquidations filtered by UK industry and postcode.</p>
        </div>
        <div class="feat-card">
          <div class="feat-top">
            <span class="feat-title">Food Hygiene Warning Finder</span>
            <span class="tag-pro">PRO</span>
          </div>
          <p>Spot UK restaurants, takeaways, hotels, and care venues with poor hygiene scores (0–2), matched directly to the owning Limited Company.</p>
        </div>
      </div>
    </section>

    <section id="pricing">
      <div class="section-head">
        <h2>Simple UK Pricing — Start Free, Cancel in 1 Click</h2>
        <p>Try free forever with no credit card. Upgrade only when you want unlimited checks, batch screening, or daily insolvency alerts.</p>
      </div>
      <div class="pricing-grid">
        <div class="price-card">
          <div>
            <span class="tag-free">FREE FOREVER</span>
            <h3 style="margin:10px 0 0;">Starter</h3>
            <div class="price-line">
              <span class="price-big">£0</span>
              <span class="price-per">/ month</span>
            </div>
            <div class="trial-note" style="color:var(--muted);">No credit card required</div>
            <ul class="check-list">
              <li>{free_limit} full UK company checks every month</li>
              <li>Works in ChatGPT, Claude &amp; Gemini</li>
              <li>Companies House + Gazette + Food Hygiene</li>
              <li>1-click email sign-in (no passwords)</li>
            </ul>
          </div>
          <a class="btn btn-outline" style="width:100%;" href="/download/skill/free?ref={safe_ref}&amp;client=claude" onclick="trackEvent('cta_click', {{button_id:'pricing_free'}})">Start Free — 10 Checks/Mo</a>
        </div>

        <div class="price-card featured">
          <div>
            <span class="tag-free" style="background:#0F2942;color:#6EE7B7;">FOUNDING MEMBER OFFER</span>
            <h3 style="margin:10px 0 0;">BellosData Pro</h3>
            <div class="price-line">
              <span class="price-big">£19</span>
              <span class="price-strike">£29</span>
              <span class="price-per">/ month</span>
            </div>
            <div class="trial-note">Includes 7-day free trial · Lock £19/mo for life</div>
            <ul class="check-list">
              <li><strong>Unlimited</strong> single UK company checks</li>
              <li><strong>Check 20 suppliers at once</strong> (ranked highest risk first)</li>
              <li><strong>Daily Insolvency &amp; Winding-Up Radar</strong></li>
              <li><strong>Food Hygiene Warning Finder</strong> (matched to Ltd owners)</li>
              <li>Instant Stripe activation · Cancel in 1 click anytime</li>
            </ul>
          </div>
          <a class="btn btn-primary" style="width:100%;" href="{safe_upgrade}" target="_blank" rel="noopener" onclick="trackEvent('cta_click', {{button_id:'start_pro_trial'}})">Upgrade to BellosData Pro (7-Day Free Trial) →</a>
        </div>

        <div class="price-card">
          <div>
            <span class="tag-pro">UK + US EXPANSION</span>
            <h3 style="margin:10px 0 0;">Team &amp; Global</h3>
            <div class="price-line">
              <span class="price-big">£49</span>
              <span class="price-per">/ month</span>
            </div>
            <div class="trial-note" style="color:var(--muted);">Coming soon — early access</div>
            <ul class="check-list">
              <li>Everything in BellosData Pro (UK)</li>
              <li><strong>US Contractor Risk</strong> (EPA ECHO + Federal Awards + OSHA)</li>
              <li>Multi-seat access for finance &amp; ops teams</li>
              <li>Priority email support &amp; custom alerts</li>
            </ul>
          </div>
          <a class="btn btn-outline" style="width:100%;" href="mailto:timi@bellosdata.co.uk?subject=BellosData%20Team%20%26%20US%2BUK%20Early%20Access" onclick="trackEvent('cta_click', {{button_id:'join_team_waitlist'}})">Join Early Access Waitlist</a>
        </div>
      </div>
      <div class="anchor-note">
        Compare to Creditsafe or Red Flag Alert (£500–£2,000+/year with sales calls and annual lock-ins). One avoided bad debt pays for 20+ years of BellosData Pro.
      </div>
    </section>

    <section id="faq">
      <div class="section-head">
        <h2>Common Questions</h2>
      </div>
      <div class="faq-grid">
        <details open>
          <summary>Why isn't checking Companies House alone enough?</summary>
          <p>Companies House often continues listing a business as <em>Active</em> days or weeks after a High Court winding-up petition has been published in The Gazette. Checking all three official UK records together catches distress early—before you send a deposit or grant 30-day credit.</p>
        </details>
        <details>
          <summary>Do I need any technical knowledge to connect this to ChatGPT or Claude?</summary>
          <p>None at all. You copy one link, enter your email address, and download our 1-page guide. There are no API keys, no coding, and no complex setup.</p>
        </details>
        <details>
          <summary>How does the 7-day free trial and cancellation work?</summary>
          <p>Enter the same email at Stripe Checkout that you use to connect BellosData. Your account upgrades to Pro automatically in seconds, and you can cancel in 1 click anytime via Stripe with zero awkward emails or phone calls.</p>
        </details>
        <details>
          <summary>Is BellosData a credit reference agency?</summary>
          <p>No. BellosData is an informational B2B software tool that brings official UK public-sector records (licensed under the Open Government Licence v3.0) into one clear summary for faster research. Always perform independent legal or credit diligence for binding commitments.</p>
        </details>

        <!-- Cleanly tucked away for engineers & AI crawlers so humans stay jargon-free -->
        <details ontoggle="if(this.open) trackEvent('cta_click', {{button_id:'open_dev_tab'}})">
          <summary>For Developers &amp; AI Agents (MCP Endpoint, OAuth 2.1, Cursor JSON &amp; Registry)</summary>
          <p>
            <strong>Stateless Streamable HTTP MCP Endpoint (Spec 2026-07-28):</strong> <code>{safe_mcp}</code><br />
            <strong>Official MCP Registry ID:</strong> <code>io.github.bellosdata/uk-smb-risk-mcp</code> ·
            <strong>GitHub:</strong> <a href="https://github.com/bellosdata/uk-smb-risk-mcp" target="_blank" rel="noopener">bellosdata/uk-smb-risk-mcp</a> ·
            <strong>Machine Docs:</strong> <a href="/llms.txt">/llms.txt</a> · <a href="/.well-known/mcp.json">/.well-known/mcp.json</a>
          </p>
          <pre><code>{cursor_json}</code></pre>
        </details>
      </div>
    </section>
  </main>

  <footer>
    <div class="container footer-flex">
      <div>
        <div style="margin-bottom:6px;">{BELLOSDATA_LOGO_SVG}</div>
        Contains UK public sector information licensed under the <strong>Open Government Licence v3.0</strong> (Companies House, The Gazette, Food Standards Agency).
      </div>
      <div class="footer-links">
        {portal_link_html}
        <a href="/privacy">Privacy Policy</a>
        <a href="/terms">Terms of Service</a>
        <a href="/llms.txt">Agent Docs</a>
        <a href="mailto:timi@bellosdata.co.uk">Support</a>
      </div>
    </div>
  </footer>

  <script>
    var BD_REF = "{safe_ref}";
    var BD_VARIANT = "{safe_variant}";
    var BD_PARAMS = new URLSearchParams(window.location.search);

    function trackEvent(name, extra) {{
      try {{
        var payload = Object.assign({{
          event_name: name,
          path: window.location.pathname,
          source_ref: BD_PARAMS.get('ref') || BD_PARAMS.get('utm_source') || BD_REF || 'direct',
          utm_medium: BD_PARAMS.get('utm_medium') || null,
          utm_campaign: BD_PARAMS.get('utm_campaign') || null,
          experiment_variant: BD_VARIANT
        }}, extra || {{}});
        var blob = new Blob([JSON.stringify(payload)], {{ type: 'application/json' }});
        if (navigator.sendBeacon) {{
          navigator.sendBeacon('/t', blob);
        }} else {{
          fetch('/t', {{ method: 'POST', headers: {{ 'Content-Type': 'application/json' }}, body: JSON.stringify(payload), keepalive: true }});
        }}
      }} catch (e) {{}}
    }}

    function copyMcpUrl(btn) {{
      var text = document.getElementById('mcpUrlText').textContent.trim();
      navigator.clipboard.writeText(text).then(function() {{
        var prev = btn.textContent;
        btn.textContent = 'Copied ✓';
        trackEvent('cta_click', {{ button_id: 'copy_setup_link' }});
        setTimeout(function() {{ btn.textContent = prev; }}, 1800);
      }});
    }}

    async function runLivePreview(ev) {{
      ev.preventDefault();
      var q = document.getElementById('previewQuery').value.trim();
      if (!q) return;
      var btn = document.getElementById('previewBtn');
      var box = document.getElementById('previewResult');
      btn.disabled = true;
      btn.textContent = 'Checking UK records...';
      box.className = 'preview-result show';
      box.innerHTML = '<div style="color:#475569;font-size:14px;">Checking official Companies House, Gazette &amp; Food Hygiene records...</div>';
      try {{
        var resp = await fetch('/api/preview-check', {{
          method: 'POST',
          headers: {{ 'Content-Type': 'application/json' }},
          body: JSON.stringify({{ query: q, source_ref: BD_REF, experiment_variant: BD_VARIANT }})
        }});
        var data = await resp.json();
        if (!resp.ok) {{
          box.innerHTML = '<div style="color:#991B1B;font-size:14px;font-weight:600;">' + (data.detail || 'Could not run check right now.') + '</div>'
            + '<div style="margin-top:8px;"><a class="res-cta" href="#how-it-works">Connect free inside ChatGPT or Claude for {free_limit} checks/month →</a></div>';
        }} else {{
          var pillClass = data.risk_band === 'LOW' ? 'pill-low' : (data.risk_band === 'MODERATE' ? 'pill-mod' : 'pill-high');
          var flagsHtml = (data.plain_reasons && data.plain_reasons.length)
            ? '<div><strong>Findings:</strong> ' + data.plain_reasons.join(' · ') + '</div>'
            : '<div><strong>Findings:</strong> No overdue accounts, court petitions, or severe warnings found.</div>';
          box.innerHTML = '<div class="res-top"><span class="res-company">' + data.company_name + ' (' + data.company_number + ')</span>'
            + '<span class="res-pill ' + pillClass + '">' + data.risk_band + ' · ' + data.risk_score + '/100</span></div>'
            + '<div class="res-meta">'
            + '<div><strong>Companies House Status:</strong> ' + data.company_status + ' &nbsp;|&nbsp; <strong>Active Charges:</strong> ' + data.active_charges + '</div>'
            + flagsHtml
            + '<div><strong>Verdict:</strong> ' + data.plain_verdict + '</div>'
            + '</div>'
            + '<a class="res-cta" href="#how-it-works" onclick="trackEvent(\\'cta_click\\', {{button_id:\\'post_preview_connect\\'}})">Want {free_limit} free checks/month inside ChatGPT or Claude? Set up in 30 seconds ↓</a>';
        }}
      }} catch (err) {{
        box.innerHTML = '<div style="color:#991B1B;font-size:14px;">Connection hiccup — please try again in a second.</div>';
      }} finally {{
        btn.disabled = false;
        btn.textContent = 'Check Company →';
      }}
    }}

    window.addEventListener('DOMContentLoaded', function() {{
      trackEvent('page_view');
    }});
  </script>
</body>
</html>"""


def render_legal_page(*, title: str, heading: str, body_html: str) -> str:
    """Render clean Light-Mode Privacy Policy or Terms of Service pages matching BellosData brand."""
    return f"""<!doctype html>
<html lang="en-GB">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>{escape(title)} — BellosData</title>
  <link rel="icon" type="image/svg+xml" href="/favicon.svg" />
  <style>
    body {{ font-family: Inter, system-ui, -apple-system, sans-serif; background: #F8FAFC; color: #334155; margin: 0; padding: 36px 20px; line-height: 1.65; }}
    .wrap {{ max-width: 760px; margin: 0 auto; background: #FFFFFF; border: 1px solid #E2E8F0; border-radius: 16px; padding: 32px; box-shadow: 0 4px 20px rgba(15,41,66,0.05); }}
    h1, h2 {{ color: #0F2942; }}
    h1 {{ margin-top: 8px; }}
    h2 {{ font-size: 18px; margin-top: 24px; }}
    a {{ color: #059669; font-weight: 600; }}
  </style>
</head>
<body>
  <div class="wrap">
    <p><a href="/">← Back to BellosData</a></p>
    <h1>{escape(heading)}</h1>
    {body_html}
  </div>
</body>
</html>"""
