"""Landing page is served at GET / with catalog prices and twelve buy buttons."""
from __future__ import annotations

import ast
import re
from html.parser import HTMLParser
from pathlib import Path

from backend.landing import HERO_SENTENCE, TRUST_BADGES, usd
from backend.pricing_catalog import (
    BUNDLE_PRICES_USD,
    BUNDLES,
    MODULE_PRICES_USD,
    MODULES,
    TIERS,
    bundle_list_price,
)

ROOT = Path(__file__).resolve().parents[1]


class BuyButtons(HTMLParser):
    def __init__(self):
        super().__init__()
        self.buttons: list[dict[str, str]] = []

    def handle_starttag(self, tag, attrs):
        if tag != "button":
            return
        d = dict(attrs)
        classes = d.get("class", "").split()
        if "js-buy" in classes:
            self.buttons.append(d)


def _page(sub_env):
    r = sub_env["client"].get("/")
    assert r.status_code == 200
    assert "text/html" in r.headers["content-type"]
    return r.text


def _catalog_amounts():
    amounts = set()
    for tiers in MODULE_PRICES_USD.values():
        for value in tiers.values():
            amounts.add(value)
    for name, value in BUNDLE_PRICES_USD.items():
        amounts.add(value)
        amounts.add(bundle_list_price(name))
        savings = bundle_list_price(name) - value
        if savings:
            amounts.add(savings)
    return amounts


def test_landing_page_renders_module_and_bundle_cards(sub_env):
    html = _page(sub_env)
    for name in ("Red Teaming", "AI Governance", "AI Cybersecurity",
                 "Security Core", "Compliance Plus", "Full Stack"):
        assert name in html
    assert "Detection included" in html
    for module in MODULES:
        for tier in TIERS:
            assert usd(MODULE_PRICES_USD[module][tier]) in html
    for bundle in BUNDLES:
        assert usd(BUNDLE_PRICES_USD[bundle]) in html
        list_price = bundle_list_price(bundle)
        if list_price > BUNDLE_PRICES_USD[bundle]:
            assert usd(list_price) in html


def test_landing_page_has_twelve_buy_buttons_with_correct_payloads(sub_env):
    html = _page(sub_env)
    parser = BuyButtons()
    parser.feed(html)
    expected = []
    for module in MODULES:
        for tier in TIERS:
            expected.append({"module": module, "tier": tier})
    for bundle in BUNDLES:
        expected.append({"module": bundle, "bundle": True})
    assert len(parser.buttons) == 12
    got = []
    for btn in parser.buttons:
        payload = {"module": btn["data-module"]}
        if btn.get("data-bundle") == "true":
            payload["bundle"] = True
        else:
            payload["tier"] = btn["data-tier"]
        got.append(payload)
    assert got == expected
    assert 'fetch("/v1/checkout"' in html
    assert "window.location" in html
    assert "JSON.stringify(payload(btn))" in html


def test_landing_page_has_nav_features_trust_and_faq(sub_env):
    html = _page(sub_env)
    assert 'href="#pricing"' in html and 'id="pricing"' in html
    assert 'href="#features"' in html and 'id="features"' in html
    assert 'href="#faq"' in html and 'id="faq"' in html
    assert "LastSignal" in html
    assert HERO_SENTENCE in html
    assert "See pricing" in html
    for name in ("Red Teaming", "AI Governance", "Detection", "AI Cybersecurity"):
        assert f"<h3>{name}</h3>" in html
    for badge in TRUST_BADGES:
        assert badge in html
    for label in ("NIST AI RMF", "ISO/IEC 42001", "MITRE ATLAS",
                  "OWASP Top 10 for LLM Applications", "EU AI Act", "U.S. state privacy laws"):
        assert label in html
    assert "Mapped to" in html and "Aligned with" in html
    assert html.count("<details>") >= 7
    assert "What is a module?" in html
    assert "What are the tiers?" in html
    assert "What are bundles, and how do discounts work?" in html
    assert "An upgrade inside a bundle charges only the tier price difference." in html
    assert "Detection is included with AI Governance" in html
    assert "Stripe Checkout" in html
    assert "see or store card numbers" in html
    assert "billed monthly" in html
    assert "What happens after I purchase?" in html
    low = html.lower()
    assert "soc 2" not in low and "soc2" not in low
    assert "hipaa" not in low
    assert "iso certified" not in low
    assert "trusted by" not in low


def test_landing_source_has_no_hardcoded_price_literals():
    src = (ROOT / "backend" / "landing.py").read_text()
    assert not re.search(r"\$[\d,]", src)
    amounts = _catalog_amounts()
    forbidden_nums = {int(v) for v in amounts}
    forbidden_strs = {str(int(v)) for v in amounts} | {usd(v) for v in amounts} | {f"{int(v):,}" for v in amounts}
    for node in ast.walk(ast.parse(src)):
        if not isinstance(node, ast.Constant):
            continue
        if isinstance(node.value, bool):
            continue
        if isinstance(node.value, (int, float)) and int(node.value) in forbidden_nums:
            raise AssertionError(f"hardcoded price literal {node.value!r} in landing.py")
        if isinstance(node.value, str) and node.value.strip() in forbidden_strs:
            raise AssertionError(f"hardcoded price string {node.value!r} in landing.py")
