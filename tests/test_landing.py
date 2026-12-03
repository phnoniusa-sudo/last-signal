"""Landing page is served at GET / with catalog prices and twelve buy buttons."""
from __future__ import annotations

from html.parser import HTMLParser

from backend.landing import usd
from backend.pricing_catalog import (
    BUNDLE_PRICES_USD,
    BUNDLES,
    MODULE_PRICES_USD,
    MODULES,
    TIERS,
    bundle_list_price,
)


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
