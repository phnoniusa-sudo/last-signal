"""Public catalog shape and auth gates."""
from __future__ import annotations


def test_pricing_lists_three_modules_and_three_bundles(sub_env):
    cat = sub_env["client"].get("/v1/pricing").json()
    assert set(cat["modules"]) == {"red_teaming", "ai_governance", "ai_cybersecurity"}
    for name, tiers in cat["modules"].items():
        assert set(tiers) == {"base", "pro", "enterprise"}
    bundles = cat["bundles"]
    assert bundles["security_core"]["price_usd"] == "1050"
    assert bundles["compliance_plus"]["price_usd"] == "1000"
    assert bundles["full_stack"]["price_usd"] == "1750"
    assert bundles["security_core"]["list_price_usd"] == "1500"
    assert bundles["full_stack"]["list_price_usd"] == "2500"


def test_protected_routes_require_a_token(sub_env):
    c = sub_env["client"]
    assert c.get("/v1/subscriptions").status_code == 401
    assert c.post("/v1/subscriptions", json={"modules": {"ai_governance": "base"}, "gateway": "stripe"}).status_code == 401
    assert c.get("/v1/pricing").status_code == 200  # public


def test_quote_is_public(sub_env):
    r = sub_env["client"].post("/v1/pricing/quote", json={
        "modules": {"red_teaming": "base", "ai_cybersecurity": "base"}, "bundle": "security_core",
    })
    assert r.status_code == 200 and r.json()["monthly_price_usd"] == "1050.00"
