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


def usd(value) -> str:
    """Format a catalog Decimal as a dollar amount, e.g. $1,050."""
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

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>LastSignal</title>
  <style>
    :root {{ --bg:#0A0B0D; --panel:#111316; --line:#1F2328; --text:#E6E8EA;
             --muted:#9AA3AB; --teal:#14B8A6; --err:#F87171; }}
    * {{ box-sizing: border-box; }}
    body {{ margin:0; font-family: Inter, system-ui, -apple-system, 'Segoe UI', sans-serif;
            background:var(--bg); color:var(--text); line-height:1.5; }}
    main {{ max-width:1080px; margin:0 auto; padding:2rem 1.25rem 4rem; }}
    h1 {{ font-size:2rem; letter-spacing:-0.02em; margin:0 0 0.75rem; max-width:22ch; }}
    h2 {{ font-size:1.35rem; margin:0 0 0.35rem; }}
    .lead, .sub {{ color:var(--muted); max-width:56ch; }}
    .lead {{ margin:0 0 2.25rem; }}
    .sub {{ margin:0 0 1.1rem; }}
    .eyebrow {{ color:var(--teal); font-size:0.78rem; font-weight:600;
                text-transform:uppercase; letter-spacing:0.08em; margin-bottom:0.3rem; }}
    section {{ padding-top:1.75rem; }}
    .grid {{ display:grid; grid-template-columns:1fr; gap:0.9rem; }}
    .card {{ background:var(--panel); border:1px solid var(--line); border-radius:14px; padding:1.15rem; }}
    .card h3 {{ margin:0 0 0.15rem; font-size:1.1rem; }}
    .tag {{ color:var(--teal); font-size:0.8rem; font-weight:600; margin-bottom:0.55rem; }}
    .card p {{ color:var(--muted); margin:0 0 0.7rem; font-size:0.95rem; }}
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
    footer {{ margin-top:3rem; padding-top:1.5rem; border-top:1px solid var(--line);
              color:var(--muted); font-size:0.88rem; text-align:center; }}
    @media (min-width:800px) {{
      h1 {{ font-size:2.7rem; }}
      .grid {{ grid-template-columns:repeat(3, 1fr); }}
    }}
  </style>
</head>
<body>
  <main>
    <h1>Security and governance work, on demand.</h1>
    <p class="lead">LastSignal offers red teaming, AI governance and AI cybersecurity as monthly
      modules, each in three tiers, with bundles for the common combinations.</p>
    <section id="modules">
      <div class="eyebrow">Modules</div>
      <h2>Three modules, three tiers each</h2>
      <p class="sub">Pick a module and the tier that fits. Every module is billed monthly.</p>
      <div class="grid">{''.join(module_cards)}</div>
    </section>
    <section id="bundles">
      <div class="eyebrow">Bundles</div>
      <h2>Bundles</h2>
      <p class="sub">A bundle covers its modules at the Base tier for less than buying them one by one.</p>
      <div class="grid">{''.join(bundle_cards)}</div>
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
