import json
"""Unit tests for the platform price calculator (no database)."""
from decimal import Decimal

import pytest

from backend.pricing_catalog import (
    BUNDLE_MODULES, BUNDLE_PRICES_USD, MODULE_PRICES_USD,
    PricingError, monthly_price, quote, catalog, validate_modules,
)


def test_a_la_carte_sums_tier_prices():
    assert monthly_price({"red_teaming": "base", "ai_cybersecurity": "pro"}) == Decimal("3000")
    # 500 + 1000 + 1000
    assert monthly_price({
        "red_teaming": "base", "ai_governance": "base", "ai_cybersecurity": "base",
    }) == Decimal("2500")


def test_bundle_base_prices():
    assert monthly_price({"red_teaming": "base", "ai_cybersecurity": "base"}, "security_core") == Decimal("1050")
    assert monthly_price({"ai_governance": "base"}, "compliance_plus") == Decimal("1000")
    assert monthly_price({
        "red_teaming": "base", "ai_governance": "base", "ai_cybersecurity": "base",
    }, "full_stack") == Decimal("1750")


def test_upgrade_inside_bundle_is_only_the_difference():
    # security_core $1050 + (red_teaming pro 1500 - base 500) = 2050
    assert monthly_price(
        {"red_teaming": "pro", "ai_cybersecurity": "base"}, "security_core",
    ) == Decimal("2050")
    # full_stack $1750 + (governance enterprise 5000 - 1000) = 5750
    assert monthly_price({
        "red_teaming": "base", "ai_governance": "enterprise", "ai_cybersecurity": "base",
    }, "full_stack") == Decimal("5750")
    # two upgrades on security_core: 1050 + 1000 + (2500-1000) = 3550
    assert monthly_price(
        {"red_teaming": "pro", "ai_cybersecurity": "pro"}, "security_core",
    ) == Decimal("3550")


def test_extra_module_outside_bundle_is_full_price():
    # compliance_plus ($1000) + red_teaming base ($500) = 1500
    assert monthly_price(
        {"ai_governance": "base", "red_teaming": "base"}, "compliance_plus",
    ) == Decimal("1500")


def test_bundle_requires_its_member_modules():
    with pytest.raises(PricingError, match="requires modules"):
        monthly_price({"red_teaming": "base"}, "security_core")
    with pytest.raises(PricingError, match="requires modules"):
        monthly_price({"red_teaming": "base"}, "full_stack")


def test_unknown_module_or_tier_or_bundle():
    with pytest.raises(PricingError, match="unknown module"):
        monthly_price({"detection": "base"})
    with pytest.raises(PricingError, match="unknown tier"):
        monthly_price({"red_teaming": "full"})
    with pytest.raises(PricingError, match="unknown bundle"):
        monthly_price({"red_teaming": "base"}, "enterprise_pack")
    with pytest.raises(PricingError, match="non-empty"):
        validate_modules({})


def test_quote_and_catalog_shape():
    q = quote({"red_teaming": "pro", "ai_cybersecurity": "base"}, "security_core")
    assert q["monthly_price_usd"] == "2050.00"
    kinds = {line["kind"] for line in q["lines"]}
    assert "bundle" in kinds and "bundle_upgrade" in kinds
    cat = catalog()
    assert cat["modules"]["ai_governance"]["base"] == "1000"
    assert "Detection" in cat["notes"]["ai_governance"]
    b = cat["bundles"]
    assert (b["security_core"]["list_price_usd"], b["security_core"]["price_usd"]) == ("1500", "1050")
    assert (b["compliance_plus"]["list_price_usd"], b["compliance_plus"]["price_usd"]) == ("1000", "1000")
    assert (b["full_stack"]["list_price_usd"], b["full_stack"]["price_usd"]) == ("2500", "1750")
    assert BUNDLE_MODULES["security_core"] == {"red_teaming", "ai_cybersecurity"}
    assert BUNDLE_MODULES["compliance_plus"] == {"ai_governance"}
    assert "assum" not in json.dumps(cat).lower()  # bundle membership is owner-decided, not an assumption
    assert set(BUNDLE_MODULES) == set(BUNDLE_PRICES_USD) == {"security_core", "compliance_plus", "full_stack"}
    assert MODULE_PRICES_USD["red_teaming"]["enterprise"] == Decimal("3000")
