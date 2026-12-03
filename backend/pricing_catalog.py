"""LastSignal module and bundle prices (USD per month). The ONLY price catalog.

This catalog fully replaced the old $99 plan / $20 report / $5 fact check / $100-$500 assessment
model and the SIGNAL staking discount (owner decision t913u, 2026-12-02). Tiers are base / pro /
enterprise. Detection is included in AI Governance; it is not sold separately.

Bundles (owner-specified, t913u). A bundle price covers its member modules at the BASE tier:
- security_core   = red_teaming base + ai_cybersecurity base, list $1500, priced $1050
- compliance_plus = ai_governance base only, list $1000, priced $1000 (single module, no discount)
- full_stack      = all three modules at base, list $2500, priced $1750

A module upgraded inside a bundle adds only (tier price - base price). A module outside the bundle
is charged at its full tier price. A bundle whose member module is missing is rejected; clear
`bundle` first to buy a la carte.
"""
from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP
from typing import Iterable, Mapping

TWOPLACES = Decimal("0.01")

# Canonical module and tier identifiers.
MODULES = ("red_teaming", "ai_governance", "ai_cybersecurity")
TIERS = ("base", "pro", "enterprise")
BUNDLES = ("security_core", "compliance_plus", "full_stack")

# USD / month. Detection is not a separate module; it is included in ai_governance.
MODULE_PRICES_USD: dict[str, dict[str, Decimal]] = {
    "red_teaming": {
        "base": Decimal("500"),
        "pro": Decimal("1500"),
        "enterprise": Decimal("3000"),
    },
    "ai_governance": {  # Detection is bundled inside Governance
        "base": Decimal("1000"),
        "pro": Decimal("2000"),
        "enterprise": Decimal("5000"),
    },
    "ai_cybersecurity": {
        "base": Decimal("1000"),
        "pro": Decimal("2500"),
        "enterprise": Decimal("4000"),
    },
}

BUNDLE_MODULES: dict[str, frozenset[str]] = {
    "security_core": frozenset({"red_teaming", "ai_cybersecurity"}),
    "compliance_plus": frozenset({"ai_governance"}),
    "full_stack": frozenset({"red_teaming", "ai_governance", "ai_cybersecurity"}),
}

# Bundle price (what the customer pays for the members at base tier).
BUNDLE_PRICES_USD: dict[str, Decimal] = {
    "security_core": Decimal("1050"),
    "compliance_plus": Decimal("1000"),
    "full_stack": Decimal("1750"),
}


def bundle_list_price(bundle: str) -> Decimal:
    """Sum of the member modules' base-tier prices (what buying them separately costs)."""
    return sum((MODULE_PRICES_USD[m]["base"] for m in BUNDLE_MODULES[bundle]), Decimal("0"))


def module_lookup_key(module: str, tier: str) -> str:
    return f"ls_{module}_{tier}"


def bundle_lookup_key(bundle: str) -> str:
    return f"ls_bundle_{bundle}"


ALL_LOOKUP_KEYS = tuple([module_lookup_key(m, t) for m in MODULES for t in TIERS] +
                        [bundle_lookup_key(b) for b in BUNDLES])

GATEWAYS = ("stripe", "chargebee", "solana_pay", "ach")
SUBSCRIPTION_STATUSES = ("active", "canceled", "past_due")
INVOICE_STATUSES = ("pending", "paid", "expired", "failed")

# Solana Pay quotes expire after this many minutes if unconfirmed.
SOLANA_QUOTE_TTL_MINUTES = 30


class PricingError(ValueError):
    """Invalid modules, tiers, or bundle combination."""


def _money(v: Decimal) -> Decimal:
    return v.quantize(TWOPLACES, rounding=ROUND_HALF_UP)


def validate_modules(modules: Mapping[str, str]) -> dict[str, str]:
    if not isinstance(modules, Mapping) or not modules:
        raise PricingError("modules must be a non-empty object of module -> tier")
    out: dict[str, str] = {}
    for raw_name, raw_tier in modules.items():
        name, tier = str(raw_name).strip(), str(raw_tier).strip()
        if name not in MODULE_PRICES_USD:
            raise PricingError(f"unknown module {name!r}; expected one of {list(MODULES)}")
        if tier not in MODULE_PRICES_USD[name]:
            raise PricingError(f"unknown tier {tier!r} for {name}; expected one of {list(TIERS)}")
        out[name] = tier
    return out


def validate_bundle(bundle: str | None) -> str | None:
    if bundle is None or bundle == "":
        return None
    if bundle not in BUNDLE_PRICES_USD:
        raise PricingError(f"unknown bundle {bundle!r}; expected one of {list(BUNDLES)} or null")
    return bundle


def validate_gateway(gateway: str) -> str:
    if gateway not in GATEWAYS:
        raise PricingError(f"unknown gateway {gateway!r}; expected one of {list(GATEWAYS)}")
    return gateway


def assert_bundle_membership(modules: Mapping[str, str], bundle: str | None) -> None:
    """A set bundle requires every member module to be present (any tier)."""
    if not bundle:
        return
    missing = BUNDLE_MODULES[bundle] - set(modules)
    if missing:
        raise PricingError(
            f"bundle {bundle} requires modules {sorted(BUNDLE_MODULES[bundle])}; missing {sorted(missing)}"
        )


def monthly_price(modules: Mapping[str, str], bundle: str | None = None) -> Decimal:
    """Return the monthly USD price for a module map and optional bundle."""
    mods = validate_modules(modules)
    bun = validate_bundle(bundle)
    assert_bundle_membership(mods, bun)
    if bun is None:
        total = sum((MODULE_PRICES_USD[m][t] for m, t in mods.items()), Decimal("0"))
        return _money(total)
    total = BUNDLE_PRICES_USD[bun]
    members = BUNDLE_MODULES[bun]
    for name, tier in mods.items():
        if name in members:
            if tier != "base":
                # Upgrade-in-bundle: pay only the difference above the base tier.
                total += MODULE_PRICES_USD[name][tier] - MODULE_PRICES_USD[name]["base"]
        else:
            total += MODULE_PRICES_USD[name][tier]
    return _money(total)


def price_cents(modules: Mapping[str, str], bundle: str | None = None) -> int:
    return int(monthly_price(modules, bundle) * 100)


def billing_lines(modules: Mapping[str, str], bundle: str | None = None) -> list[dict]:
    """Recurring monthly line items for a subscription checkout.

    Each line is {"lookup_key": ...} (a catalog price) or {"inline": {"name", "unit_amount_cents"}}
    for the upgrade-inside-a-bundle difference."""
    mods = validate_modules(modules)
    bun = validate_bundle(bundle)
    assert_bundle_membership(mods, bun)
    lines: list[dict] = []
    if bun:
        lines.append({"lookup_key": bundle_lookup_key(bun)})
    for name, tier in sorted(mods.items()):
        if bun and name in BUNDLE_MODULES[bun]:
            if tier != "base":
                delta = MODULE_PRICES_USD[name][tier] - MODULE_PRICES_USD[name]["base"]
                lines.append({"inline": {"name": f"LastSignal {name} {tier} upgrade (difference over base)",
                                         "unit_amount_cents": int(delta * 100)}})
        else:
            lines.append({"lookup_key": module_lookup_key(name, tier)})
    return lines


def quote(modules: Mapping[str, str], bundle: str | None = None) -> dict:
    """Computed price plus a line-item breakdown (for the quote endpoint and tests)."""
    mods = validate_modules(modules)
    bun = validate_bundle(bundle)
    assert_bundle_membership(mods, bun)
    price = monthly_price(mods, bun)
    lines: list[dict] = []
    if bun:
        lines.append({
            "kind": "bundle", "bundle": bun, "modules": sorted(BUNDLE_MODULES[bun]),
            "amount_usd": str(BUNDLE_PRICES_USD[bun]),
            "list_price_usd": str(bundle_list_price(bun)),
            "note": "bundle price is for member modules at the base tier",
        })
        for name, tier in sorted(mods.items()):
            if name in BUNDLE_MODULES[bun] and tier != "base":
                delta = _money(MODULE_PRICES_USD[name][tier] - MODULE_PRICES_USD[name]["base"])
                lines.append({
                    "kind": "bundle_upgrade", "module": name, "tier": tier,
                    "amount_usd": str(delta),
                    "note": "upgrade inside a bundle is (tier price - base price) only",
                })
            elif name not in BUNDLE_MODULES[bun]:
                lines.append({
                    "kind": "a_la_carte", "module": name, "tier": tier,
                    "amount_usd": str(_money(MODULE_PRICES_USD[name][tier])),
                })
    else:
        for name, tier in sorted(mods.items()):
            lines.append({
                "kind": "a_la_carte", "module": name, "tier": tier,
                "amount_usd": str(_money(MODULE_PRICES_USD[name][tier])),
            })
    return {
        "modules": mods,
        "bundle": bun,
        "monthly_price_usd": str(price),
        "currency": "USD",
        "lines": lines,
    }


def catalog() -> dict:
    return {
        "currency": "USD",
        "period": "month",
        "tiers": list(TIERS),
        "modules": {
            name: {tier: str(price) for tier, price in tiers.items()}
            for name, tiers in MODULE_PRICES_USD.items()
        },
        "notes": {
            "ai_governance": "Detection is bundled inside AI Governance; it is not sold separately.",
        },
        "bundles": {
            name: {
                "list_price_usd": str(bundle_list_price(name)),
                "price_usd": str(BUNDLE_PRICES_USD[name]),
                "savings_usd": str(bundle_list_price(name) - BUNDLE_PRICES_USD[name]),
                "modules": sorted(BUNDLE_MODULES[name]),
                "priced_on": "base tiers only",
            }
            for name in BUNDLES
        },
        "upgrade_rule": (
            "Upgrading one module inside a bundle adds only (tier price - base price) for that module."
        ),
        "gateways": list(GATEWAYS),
    }


def module_names() -> Iterable[str]:
    return MODULES
