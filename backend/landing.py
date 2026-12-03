"""Public LastSignal landing page. Prices come only from pricing_catalog."""
from __future__ import annotations

import html

from backend.pricing_catalog import (
    BUNDLE_MODULES,
    BUNDLE_PRICES_USD,
    BUNDLES,
    MODULE_PRICES_USD,
    MODULES,
    TIERS,
    bundle_list_price,
)

MODULE_LABELS = {
    "red_teaming": "Red Teaming",
    "ai_governance": "AI Governance",
    "ai_cybersecurity": "AI Cybersecurity",
}
MODULE_TAGS = {
    "red_teaming": "Defensive security review",
    "ai_governance": "Detection included",
    "ai_cybersecurity": "Security for AI systems",
}
MODULE_BLURBS = {
    "red_teaming": (
        "A defensive review of the materials you upload: an attack surface map, "
        "an OWASP Top 10 checklist, and a prioritised report."
    ),
    "ai_governance": (
        "Structured AI governance reports with findings ranked by severity and a "
        "mapping to common frameworks. Detection is included in every tier."
    ),
    "ai_cybersecurity": (
        "Security coverage for the AI systems you build and run: risk review, "
        "hardening guidance and ongoing checks."
    ),
}
BUNDLE_LABELS = {
    "security_core": "Security Core",
    "compliance_plus": "Compliance Plus",
    "full_stack": "Full Stack",
}
TIER_LABELS = {"base": "Base", "pro": "Pro", "enterprise": "Enterprise"}

HERO_SENTENCE = (
    "LastSignal provides security and governance work for AI systems, "
    "for small and mid-size businesses, on demand."
)

FEATURES = [
    {
        "name": "Red Teaming",
        "tag": "Defensive security review",
        "bullets": [
            "A defensive review of the code, configs, API specs, dependency lists and architecture notes you upload.",
            "An attack surface map, injection and authentication checks, and a prioritised report.",
            "Checks mapped to the OWASP Top 10.",
            "Not a penetration test; no traffic is sent to your systems.",
        ],
    },
    {
        "name": "AI Governance",
        "tag": "Governance reports",
        "bullets": [
            "Structured AI governance reports with findings ranked by severity.",
            "Mapping to frameworks such as NIST AI RMF, ISO/IEC 42001 and the EU AI Act.",
            "Delivered as a draft for human review. Informational, not legal advice.",
            "Detection is included in every tier.",
        ],
    },
    {
        "name": "Detection",
        "tag": "Included with AI Governance",
        "bullets": [
            "Included with every AI Governance subscription, at every tier.",
            "Not sold as a standalone module.",
            "Comes with AI Governance whether you buy that module on its own or in a bundle that includes it.",
        ],
    },
    {
        "name": "AI Cybersecurity",
        "tag": "Security for AI systems",
        "bullets": [
            "Security coverage for the AI systems you build and run.",
            "Risk review, hardening guidance and ongoing checks.",
            "Scope grows with the tier you choose.",
        ],
    },
]

FRAMEWORKS = [
    ("Mapped to", "NIST AI RMF"),
    ("Mapped to", "ISO/IEC 42001"),
    ("Mapped to", "MITRE ATLAS"),
    ("Mapped to", "OWASP Top 10 for LLM Applications"),
    ("Aligned with", "the EU AI Act"),
    ("Aligned with", "U.S. state privacy laws"),
]

TRUST_BADGES = [
    "Payments by Stripe",
    "Encrypted in transit (HTTPS)",
    "No card data stored by us",
]


def usd(value) -> str:
    """Format a catalog Decimal as a dollar amount."""
    if value == int(value):
        return f"${int(value):,}"
    return f"${value:,.2f}"


def bundle_includes(name: str) -> str:
    members = [MODULE_LABELS[m] for m in MODULES if m in BUNDLE_MODULES[name]]
    detection = ", Detection included" if "ai_governance" in BUNDLE_MODULES[name] else ""
    if len(members) == 1:
        return f"{members[0]} (Base){detection}"
    if len(members) == 2:
        return f"{members[0]} (Base) + {members[1]} (Base){detection}"
    listed = ", ".join(members[:-1]) + f" and {members[-1]}"
    return f"{listed}, all at Base{detection}"


def _esc(s: str) -> str:
    return html.escape(s, quote=True)


def _faq_items() -> list[tuple[str, str]]:
    core, plus, stack = (BUNDLE_PRICES_USD[b] for b in ("security_core", "compliance_plus", "full_stack"))
    core_list, plus_list, stack_list = (bundle_list_price(b) for b in ("security_core", "compliance_plus", "full_stack"))
    return [
        (
            "What is a module?",
            "LastSignal is sold as three monthly modules: Red Teaming, AI Governance and "
            "AI Cybersecurity. You can subscribe to a module on its own, or as part of a bundle.",
        ),
        (
            "What are the tiers?",
            "Each module is offered in three tiers: Base, Pro and Enterprise. Every plan is "
            "billed monthly. Current prices for each tier are listed in the pricing section.",
        ),
        (
            "What are bundles, and how do discounts work?",
            "A bundle covers its member modules at the Base tier, often for less than buying "
            f"those modules separately. Security Core includes Red Teaming and AI Cybersecurity "
            f"at Base for {usd(core)} a month (list {usd(core_list)}). Compliance Plus is "
            f"AI Governance at Base for {usd(plus)} a month"
            + (f" (list {usd(plus_list)})" if plus_list > plus else "")
            + ", with no bundle discount because it is a single module. Full Stack includes all "
            f"three modules at Base for {usd(stack)} a month (list {usd(stack_list)}). An upgrade "
            "inside a bundle charges only the tier price difference.",
        ),
        (
            "Is Detection included?",
            "Yes. Detection is included with AI Governance at every tier, and it is not sold "
            "separately. Bundles that include AI Governance (Compliance Plus and Full Stack) "
            "include Detection as well.",
        ),
        (
            "How do I pay?",
            "You pay by card through Stripe Checkout. We don't see or store card numbers.",
        ),
        (
            "How does monthly billing and cancellation work?",
            "Subscriptions are billed monthly. This site does not yet include a self-serve "
            "cancel button. Contact us to cancel and we will stop the subscription.",
        ),
        (
            "What happens after I purchase?",
            "After you complete checkout you are taken to a confirmation page that shows the "
            "plan you purchased. Your subscription is recorded and becomes active shortly, and "
            "a receipt is sent to the email you use at checkout.",
        ),
    ]


def render_landing() -> str:
    module_cards = []
    for key in MODULES:
        rows = []
        for tier in TIERS:
            price = usd(MODULE_PRICES_USD[key][tier])
            rows.append(
                "<div class='tier'>"
                f"<span class='tier-name'>{_esc(TIER_LABELS[tier])}</span>"
                f"<span class='tier-price'>{_esc(price)} <small>/ month</small></span>"
                f"<button type='button' class='js-buy' data-module='{_esc(key)}' "
                f"data-tier='{_esc(tier)}'>Buy</button>"
                "</div>"
            )
        note = ""
        if key == "ai_governance":
            note = "<p class='note'>Detection is included in every tier; it is not sold separately.</p>"
        module_cards.append(
            "<article class='card'>"
            f"<h3>{_esc(MODULE_LABELS[key])}</h3>"
            f"<div class='tag'>{_esc(MODULE_TAGS[key])}</div>"
            f"<p>{_esc(MODULE_BLURBS[key])}</p>"
            + "".join(rows)
            + note
            + "<p class='buy-error' hidden></p>"
            "</article>"
        )

    bundle_cards = []
    for key in BUNDLES:
        price = BUNDLE_PRICES_USD[key]
        list_price = bundle_list_price(key)
        savings = list_price - price
        list_line = ""
        if savings > 0:
            list_line = (
                f"<p class='list'>List {_esc(usd(list_price))} · "
                f"you save {_esc(usd(savings))}</p>"
            )
            note = "Upgrading a module inside a bundle costs only the difference between tiers."
        else:
            note = "A single module, so there is no bundle discount."
        bundle_cards.append(
            "<article class='card bundle'>"
            f"<h3>{_esc(BUNDLE_LABELS[key])}</h3>"
            f"<p class='includes'>{_esc(bundle_includes(key))}</p>"
            f"<p class='price'>{_esc(usd(price))} <small>/ month</small></p>"
            + list_line
            + f"<button type='button' class='js-buy' data-module='{_esc(key)}' "
            f"data-bundle='true'>Buy</button>"
            f"<p class='note'>{_esc(note)}</p>"
            "<p class='buy-error' hidden></p>"
            "</article>"
        )

    feature_cards = []
    for feat in FEATURES:
        items = "".join(f"<li>{_esc(b)}</li>" for b in feat["bullets"])
        feature_cards.append(
            "<article class='card feature'>"
            f"<h3>{_esc(feat['name'])}</h3>"
            f"<div class='tag'>{_esc(feat['tag'])}</div>"
            f"<ul>{items}</ul>"
            "</article>"
        )

    framework_chips = "".join(
        "<li>"
        f"<span class='chip-label'>{_esc(kind)}</span> {_esc(name)}"
        "</li>"
        for kind, name in FRAMEWORKS
    )
    badges = "".join(f"<li>{_esc(b)}</li>" for b in TRUST_BADGES)
    faq_html = "".join(
        f"<details><summary>{_esc(q)}</summary><p>{_esc(a)}</p></details>"
        for q, a in _faq_items()
    )

    mark = (
        "<svg class='mark' viewBox='0 0 32 32' width='28' height='28' aria-hidden='true'>"
        "<circle cx='8' cy='16' r='3' fill='currentColor'/>"
        "<path d='M14 10a8.5 8.5 0 0 1 0 12' fill='none' stroke='currentColor' "
        "stroke-width='2' stroke-linecap='round'/>"
        "<path d='M19 6a13 13 0 0 1 0 20' fill='none' stroke='currentColor' "
        "stroke-width='2' stroke-linecap='round'/>"
        "</svg>"
    )

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>LastSignal</title>
  <style>
    :root {{ --bg:#0A0B0D; --panel:#111316; --line:#1F2328; --text:#E6E8EA;
             --muted:#9AA3AB; --teal:#14B8A6; --err:#F87171; --nav-h:3.6rem; }}
    * {{ box-sizing: border-box; }}
    html {{ scroll-behavior: smooth; }}
    body {{ margin:0; font-family: system-ui, -apple-system, 'Segoe UI', sans-serif;
            background:var(--bg); color:var(--text); line-height:1.55; }}
    a {{ color:var(--teal); }}
    .nav {{ position:sticky; top:0; z-index:20; background:rgba(10,11,13,0.92);
            border-bottom:1px solid var(--line); backdrop-filter:blur(8px); }}
    .nav-inner {{ max-width:1080px; margin:0 auto; min-height:var(--nav-h);
                  padding:0.65rem 1.25rem; display:flex; flex-wrap:wrap; gap:0.75rem 1.25rem;
                  align-items:center; justify-content:space-between; }}
    .wordmark {{ display:flex; align-items:center; gap:0.55rem; color:var(--text);
                 text-decoration:none; font-weight:700; letter-spacing:-0.02em; }}
    .wordmark .mark {{ color:var(--teal); flex:0 0 auto; }}
    .nav-links {{ display:flex; flex-wrap:wrap; gap:0.35rem 1.1rem; }}
    .nav-links a {{ color:var(--muted); text-decoration:none; font-size:0.95rem; font-weight:500; }}
    .nav-links a:hover, .wordmark:hover {{ color:var(--teal); }}
    main {{ max-width:1080px; margin:0 auto; padding:1.5rem 1.25rem 4rem; }}
    section {{ padding-top:2rem; scroll-margin-top:calc(var(--nav-h) + 0.75rem); }}
    h1 {{ font-size:2rem; letter-spacing:-0.02em; margin:0 0 1rem; max-width:22ch; line-height:1.15; }}
    h2 {{ font-size:1.35rem; margin:0 0 0.35rem; }}
    .lead, .sub {{ color:var(--muted); max-width:56ch; }}
    .lead {{ margin:0 0 1.5rem; font-size:1.05rem; }}
    .sub {{ margin:0 0 1.1rem; }}
    .eyebrow {{ color:var(--teal); font-size:0.78rem; font-weight:600;
                text-transform:uppercase; letter-spacing:0.08em; margin-bottom:0.3rem; }}
    .hero {{ padding:2rem 0 1rem; }}
    .cta {{ display:inline-block; background:var(--teal); color:#04110F; font-weight:600;
            padding:0.75rem 1.25rem; border-radius:10px; text-decoration:none; }}
    .cta:hover {{ filter:brightness(1.08); }}
    .grid {{ display:grid; grid-template-columns:1fr; gap:0.9rem; }}
    .card {{ background:var(--panel); border:1px solid var(--line); border-radius:14px; padding:1.15rem; }}
    .card h3 {{ margin:0 0 0.15rem; font-size:1.1rem; }}
    .tag {{ color:var(--teal); font-size:0.8rem; font-weight:600; margin-bottom:0.55rem; }}
    .card p {{ color:var(--muted); margin:0 0 0.7rem; font-size:0.95rem; }}
    .card ul {{ margin:0.35rem 0 0; padding:0 0 0 1.1rem; color:var(--muted); font-size:0.93rem; }}
    .card li {{ margin:0.3rem 0; }}
    .tier {{ display:flex; flex-wrap:wrap; align-items:center; gap:0.5rem 0.75rem;
             padding:0.55rem 0; border-top:1px solid var(--line); color:var(--muted); }}
    .tier-name {{ flex:1 1 6rem; color:var(--text); font-weight:600; }}
    .tier-price, .price {{ color:var(--text); font-weight:700; }}
    .price {{ font-size:1.6rem; margin:0.2rem 0 0.35rem !important; color:var(--text); }}
    small {{ font-size:0.8rem; color:var(--muted); font-weight:500; }}
    .includes {{ margin-bottom:0.4rem !important; }}
    .list {{ font-size:0.88rem; margin:0 0 0.8rem !important; }}
    .note {{ color:#7C858D; font-size:0.82rem; margin:0.7rem 0 0 !important; }}
    .buy-error {{ color:var(--err); font-size:0.88rem; margin:0.6rem 0 0 !important; }}
    .js-buy {{ background:var(--teal); color:#04110F; font-weight:600; border:0;
               border-radius:8px; padding:0.45rem 0.9rem; cursor:pointer; }}
    .js-buy:hover {{ filter:brightness(1.08); }}
    .js-buy:disabled {{ opacity:0.55; cursor:wait; }}
    .card.bundle .js-buy {{ margin-top:0.2rem; }}
    .js-buy:focus-visible, .cta:focus-visible, .nav a:focus-visible, summary:focus-visible {{
      outline:2px solid var(--teal); outline-offset:3px; }}
    .bundles-head {{ margin-top:2rem; }}
    .trust-frameworks, .trust-badges {{ list-style:none; margin:0; padding:0;
      display:flex; flex-wrap:wrap; gap:0.55rem; }}
    .trust-frameworks {{ margin-bottom:1rem; }}
    .trust-frameworks li, .trust-badges li {{
      background:var(--panel); border:1px solid var(--line); border-radius:999px;
      padding:0.4rem 0.8rem; font-size:0.88rem; color:var(--text); }}
    .chip-label {{ color:var(--teal); font-weight:600; margin-right:0.2rem; }}
    .trust-badges li {{ border-color:var(--teal); color:var(--teal); font-weight:600; }}
    details {{ background:var(--panel); border:1px solid var(--line); border-radius:12px;
               padding:0.85rem 1rem; margin:0 0 0.55rem; }}
    summary {{ cursor:pointer; font-weight:600; }}
    details p {{ color:var(--muted); margin:0.7rem 0 0; font-size:0.95rem; }}
    footer {{ margin-top:3rem; padding-top:1.5rem; border-top:1px solid var(--line);
              color:var(--muted); font-size:0.88rem; text-align:center; }}
    @media (min-width:800px) {{
      h1 {{ font-size:2.7rem; }}
      .hero {{ padding:3rem 0 1.25rem; }}
      .grid.three, .grid.pricing {{ grid-template-columns:repeat(3, 1fr); }}
      .grid.features {{ grid-template-columns:repeat(2, 1fr); }}
    }}
    @media (min-width:1100px) {{
      .grid.features {{ grid-template-columns:repeat(4, 1fr); }}
    }}
    @media (prefers-reduced-motion: reduce) {{ html {{ scroll-behavior:auto; }} }}
  </style>
</head>
<body>
  <header class="nav">
    <div class="nav-inner">
      <a class="wordmark" href="#top">{mark}<span>LastSignal</span></a>
      <nav class="nav-links" aria-label="Page">
        <a href="#pricing">Pricing</a>
        <a href="#features">Features</a>
        <a href="#faq">FAQ</a>
      </nav>
    </div>
  </header>
  <main id="top">
    <section class="hero" aria-labelledby="hero-title">
      <h1 id="hero-title">{_esc(HERO_SENTENCE)}</h1>
      <a class="cta" href="#pricing">See pricing</a>
    </section>
    <section id="features">
      <div class="eyebrow">Features</div>
      <h2>Four domains, one place to start</h2>
      <p class="sub">Red Teaming, AI Governance, Detection and AI Cybersecurity. Detection is included with AI Governance.</p>
      <div class="grid features">{''.join(feature_cards)}</div>
    </section>
    <section id="trust">
      <div class="eyebrow">Standards</div>
      <h2>Mapped to widely used frameworks</h2>
      <p class="sub">Our work is mapped to or aligned with these frameworks and standards. These are not certifications or audits.</p>
      <ul class="trust-frameworks">{framework_chips}</ul>
      <ul class="trust-badges">{badges}</ul>
    </section>
    <section id="pricing">
      <div class="eyebrow">Pricing</div>
      <h2>Three modules, three tiers each</h2>
      <p class="sub">Pick a module and the tier that fits. Every module is billed monthly.</p>
      <div class="grid three pricing">{''.join(module_cards)}</div>
      <div class="bundles-head">
        <h2>Bundles</h2>
        <p class="sub">A bundle covers its modules at the Base tier for less than buying them one by one.</p>
      </div>
      <div class="grid three pricing">{''.join(bundle_cards)}</div>
    </section>
    <section id="faq">
      <div class="eyebrow">FAQ</div>
      <h2>Common questions</h2>
      {faq_html}
    </section>
    <footer>getlastsignal.com · Outputs are informational and are not legal advice.</footer>
  </main>
  <script>
    (function () {{
      function payload(btn) {{
        var body = {{ module: btn.getAttribute("data-module") }};
        if (btn.getAttribute("data-bundle") === "true") body.bundle = true;
        else body.tier = btn.getAttribute("data-tier");
        return body;
      }}
      function errorText(data, status) {{
        var d = data && data.detail;
        if (typeof d === "string" && d) return d;
        if (Array.isArray(d) && d.length) {{
          return d.map(function (x) {{ return x.msg || x; }}).join(" ");
        }}
        if (status === 429) return "Too many attempts. Please wait a moment and try again.";
        return "We couldn't start checkout. Please try again.";
      }}
      function setError(btn, msg) {{
        var host = btn.closest("article") || btn.parentElement;
        var box = host && host.querySelector(".buy-error");
        if (box) {{ box.hidden = !msg; box.textContent = msg || ""; }}
      }}
      document.addEventListener("click", function (ev) {{
        var btn = ev.target.closest(".js-buy");
        if (!btn) return;
        ev.preventDefault();
        document.querySelectorAll(".buy-error").forEach(function (el) {{
          el.hidden = true; el.textContent = "";
        }});
        btn.disabled = true;
        fetch("/v1/checkout", {{
          method: "POST",
          headers: {{ "content-type": "application/json" }},
          body: JSON.stringify(payload(btn))
        }}).then(function (res) {{
          return res.json().then(function (data) {{
            return {{ ok: res.ok, status: res.status, data: data }};
          }}).catch(function () {{
            return {{ ok: res.ok, status: res.status, data: {{}} }};
          }});
        }}).then(function (r) {{
          if (!r.ok || !r.data.url) {{
            setError(btn, errorText(r.data, r.status));
            btn.disabled = false;
            return;
          }}
          window.location = r.data.url;
        }}).catch(function () {{
          setError(btn, "We couldn't start checkout. Please try again.");
          btn.disabled = false;
        }});
      }});
    }})();
  </script>
</body>
</html>
"""
