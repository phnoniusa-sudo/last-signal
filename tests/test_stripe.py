"""Stripe checkout + webhook with mocked Stripe API (signatures are real HMACs; no network)."""
from __future__ import annotations

import hashlib
import hmac
import json
import time
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

import backend.stripe_api as sa
from backend.db.models import Base, Customer, Subscription
from backend.db.session import make_engine, make_session_factory
from backend.pricing_catalog import ALL_LOOKUP_KEYS, MODULE_PRICES_USD, BUNDLE_PRICES_USD
from main import create_app
from tests.conftest import make_settings

WHSEC = "whsec_testsecret"


@pytest.fixture
def env(monkeypatch):
    engine = make_engine("sqlite://")
    Base.metadata.create_all(engine)
    factory = make_session_factory(engine=engine, create_all=False)
    app = create_app(make_settings(stripe_secret_key="sk_test_x", stripe_webhook_secret=WHSEC), session_factory=factory)
    cents = {}
    for m, t in MODULE_PRICES_USD.items():
        for tier, v in t.items():
            cents[f"ls_{m}_{tier}"] = int(v * 100)
    for b, v in BUNDLE_PRICES_USD.items():
        cents[f"ls_bundle_{b}"] = int(v * 100)
    assert set(cents) == set(ALL_LOOKUP_KEYS)
    created = []

    def price_list(lookup_keys, **kw):
        k = lookup_keys[0]
        p = SimpleNamespace(id="price_" + k, unit_amount=cents[k], currency="usd", recurring={"interval": "month"})
        return SimpleNamespace(data=[p])

    def session_create(**kw):
        created.append(kw)
        return SimpleNamespace(id="cs_test_123", url="https://checkout.stripe.com/c/pay/cs_test_123")

    monkeypatch.setattr(sa.stripe.Price, "list", price_list)
    monkeypatch.setattr(sa.stripe.checkout.Session, "create", session_create)
    yield {"client": TestClient(app), "engine": engine, "created": created, "cents": cents}
    engine.dispose()


def signed(payload: dict, secret=WHSEC, ts=None):
    body = json.dumps(payload)
    ts = ts or int(time.time())
    sig = hmac.new(secret.encode(), f"{ts}.{body}".encode(), hashlib.sha256).hexdigest()
    return body, {"stripe-signature": f"t={ts},v1={sig}", "content-type": "application/json"}


def event(session_id="cs_test_1", module="red_teaming", tier="pro", bundle=False, email="Buyer@Example.com", evt="evt_1"):
    meta = {"module": module, "tier": tier, "is_bundle": "true" if bundle else "false"}
    if bundle:
        meta["bundle"] = module
    return {"id": evt, "object": "event", "type": "checkout.session.completed",
            "data": {"object": {"id": session_id, "object": "checkout.session", "metadata": meta,
                                "customer_details": {"email": email}, "subscription": "sub_123"}}}


def test_checkout_module_resolves_price_and_session_params(env):
    r = env["client"].post("/v1/checkout", json={"module": "red_teaming", "tier": "pro"})
    assert r.status_code == 200
    assert r.json() == {"url": "https://checkout.stripe.com/c/pay/cs_test_123", "session_id": "cs_test_123"}
    kw = env["created"][0]
    assert kw["mode"] == "subscription"
    assert kw["line_items"] == [{"price": "price_ls_red_teaming_pro", "quantity": 1}]
    assert kw["success_url"] == "https://last-signal.fly.dev/v1/checkout/success?session_id={CHECKOUT_SESSION_ID}"
    assert kw["metadata"]["module"] == "red_teaming" and kw["metadata"]["tier"] == "pro"


def test_checkout_bundle_and_all_twelve_keys(env):
    r = env["client"].post("/v1/checkout", json={"module": "full_stack", "bundle": True, "customer_email": "a@b.co"})
    assert r.status_code == 200
    kw = env["created"][-1]
    assert kw["line_items"][0]["price"] == "price_ls_bundle_full_stack"
    assert kw["metadata"]["bundle"] == "full_stack" and kw["customer_email"] == "a@b.co"
    n = 1
    for m in MODULE_PRICES_USD:
        for t in ("base", "pro", "enterprise"):
            assert env["client"].post("/v1/checkout", json={"module": m, "tier": t}).status_code == 200
            n += 1
    assert n == 10


@pytest.mark.parametrize("body", [
    {"module": "nope", "tier": "base"}, {"module": "red_teaming", "tier": "gold"},
    {"module": "full_stack", "bundle": False}, {"module": "red_teaming", "bundle": True},
    {"module": "full_stack", "bundle": True, "tier": "pro"}, {"tier": "base"},
])
def test_checkout_validation(env, body):
    assert env["client"].post("/v1/checkout", json=body).status_code == 422


def test_checkout_refuses_price_mismatch(env, monkeypatch):
    bad = SimpleNamespace(id="p", unit_amount=1, currency="usd", recurring={"interval": "month"})
    monkeypatch.setattr(sa.stripe.Price, "list", lambda **kw: SimpleNamespace(data=[bad]))
    assert env["client"].post("/v1/checkout", json={"module": "red_teaming"}).status_code == 502


def test_webhook_rejects_bad_signature(env):
    body, h = signed(event(), secret="whsec_wrong")
    assert env["client"].post("/v1/webhook/stripe", content=body, headers=h).status_code == 400
    assert env["client"].post("/v1/webhook/stripe", content=body).status_code == 400


def test_webhook_creates_customer_and_subscription_idempotently(env):
    body, h = signed(event())
    r = env["client"].post("/v1/webhook/stripe", content=body, headers=h)
    assert r.status_code == 200 and r.json()["duplicate"] is False
    r2 = env["client"].post("/v1/webhook/stripe", content=body, headers=h)
    assert r2.status_code == 200 and r2.json()["duplicate"] is True
    with Session(env["engine"]) as s:
        assert s.query(Customer).count() == 1 and s.query(Subscription).count() == 1
        sub = s.query(Subscription).one()
        assert sub.modules == {"red_teaming": "pro"} and sub.bundle is None
        assert sub.gateway == "stripe" and sub.status == "active" and sub.stripe_subscription_id == "sub_123"
        assert s.query(Customer).one().email == "buyer@example.com"


def test_webhook_bundle_and_existing_customer(env):
    for sid, mod, b in (("cs_a", "security_core", True), ("cs_b", "ai_governance", False)):
        body, h = signed(event(session_id=sid, module=mod, tier="base", bundle=b))
        assert env["client"].post("/v1/webhook/stripe", content=body, headers=h).status_code == 200
    with Session(env["engine"]) as s:
        assert s.query(Customer).count() == 1 and s.query(Subscription).count() == 2
        core = s.query(Subscription).filter_by(bundle="security_core").one()
        assert core.modules == {"ai_cybersecurity": "base", "red_teaming": "base"}


def test_webhook_ignores_other_events(env):
    body, h = signed({"id": "evt_2", "object": "event", "type": "invoice.paid", "data": {"object": {}}})
    r = env["client"].post("/v1/webhook/stripe", content=body, headers=h)
    assert r.status_code == 200 and r.json()["handled"] is False


def test_success_page(env, monkeypatch):
    sess = {"id": "cs_test_1", "status": "complete", "payment_status": "paid", "amount_total": 150000,
            "metadata": {"module": "red_teaming", "tier": "pro", "is_bundle": "false"}}
    monkeypatch.setattr(sa.stripe.checkout.Session, "retrieve", lambda sid, **kw: sess)
    r = env["client"].get("/v1/checkout/success?session_id=cs_test_1")
    assert r.status_code == 200 and "Red Teaming (pro)" in r.text and "$1,500.00" in r.text and "complete" in r.text
    assert env["client"].get("/v1/checkout/success").status_code == 404
