"""Subscriptions CRUD, RBAC, and validation tests (SQLite)."""
from __future__ import annotations

import uuid

import pytest
from sqlalchemy import text
from sqlalchemy.orm import Session

from backend.db.models import Customer, Subscription
from backend.security import issue_token

def test_crud_happy_path(sub_env):
    c = sub_env["client"]
    add, auth = sub_env["add_customer"], sub_env["auth"]
    user = add(email="owner@example.com")
    h = auth(user)
    body = {
        "modules": {"red_teaming": "base", "ai_cybersecurity": "base"},
        "bundle": "security_core",
        "gateway": "stripe",
    }
    r = c.post("/v1/subscriptions", headers=h, json=body)
    assert r.status_code == 201, r.text
    data = r.json()
    assert data["status"] == "active"
    assert data["bundle"] == "security_core"
    assert data["gateway"] == data["payment_method"] == "stripe"
    assert data["monthly_price_usd"] == "1050.00"
    assert data["customer_id"] == str(user.id)
    sid = data["id"]

    listed = c.get("/v1/subscriptions", headers=h).json()
    assert listed["count"] == 1 and listed["items"][0]["id"] == sid

    got = c.get(f"/v1/subscriptions/{sid}", headers=h)
    assert got.status_code == 200 and got.json()["monthly_price_usd"] == "1050.00"

    # Upgrade one module inside the bundle: + (1500-500) = 2050
    patched = c.patch(f"/v1/subscriptions/{sid}", headers=h, json={"set_tiers": {"red_teaming": "pro"}})
    assert patched.status_code == 200, patched.text
    assert patched.json()["modules"]["red_teaming"] == "pro"
    assert patched.json()["monthly_price_usd"] == "2050.00"

    # Change gateway (payment_method alias) and add a module outside the bundle
    patched = c.patch(f"/v1/subscriptions/{sid}", headers=h, json={
        "payment_method": "ach",
        "set_tiers": {"ai_governance": "base"},
    })
    assert patched.status_code == 200, patched.text
    assert patched.json()["gateway"] == "ach"
    assert patched.json()["monthly_price_usd"] == "3050.00"  # 2050 + 1000

    # Remove the extra module again
    patched = c.patch(f"/v1/subscriptions/{sid}", headers=h, json={"remove_modules": ["ai_governance"]})
    assert patched.json()["monthly_price_usd"] == "2050.00"

    canceled = c.delete(f"/v1/subscriptions/{sid}", headers=h)
    assert canceled.status_code == 200
    assert canceled.json()["status"] == "canceled"
    # still listed, but canceled; further customer patches are rejected
    assert c.patch(f"/v1/subscriptions/{sid}", headers=h, json={"gateway": "stripe"}).status_code == 409


def test_admin_lists_all_and_can_create_for_another_customer(sub_env):
    c, add, auth = sub_env["client"], sub_env["add_customer"], sub_env["auth"]
    alice = add(email="alice@example.com")
    bob = add(email="bob@example.com")
    admin = add(email="ops@example.com", role="admin")
    body = {"modules": {"ai_governance": "base"}, "bundle": "compliance_plus", "gateway": "chargebee"}
    assert c.post("/v1/subscriptions", headers=auth(alice), json=body).status_code == 201
    # admin creates a subscription for bob
    r = c.post("/v1/subscriptions", headers=auth(admin), json={**body, "customer_id": str(bob.id), "gateway": "solana_pay"})
    assert r.status_code == 201, r.text
    assert r.json()["customer_id"] == str(bob.id) and r.json()["gateway"] == "solana_pay"
    all_items = c.get("/v1/subscriptions", headers=auth(admin)).json()
    assert all_items["count"] == 2
    # alice only sees her own
    mine = c.get("/v1/subscriptions", headers=auth(alice)).json()
    assert mine["count"] == 1 and mine["items"][0]["customer_id"] == str(alice.id)
    # alice cannot see bob's id
    bob_id = [i["id"] for i in all_items["items"] if i["customer_id"] == str(bob.id)][0]
    assert c.get(f"/v1/subscriptions/{bob_id}", headers=auth(alice)).status_code == 404
    # a regular customer cannot create for someone else
    assert c.post("/v1/subscriptions", headers=auth(alice),
                  json={**body, "customer_id": str(bob.id)}).status_code == 403


def test_read_only_can_read_but_not_write(sub_env):
    c, add, auth = sub_env["client"], sub_env["add_customer"], sub_env["auth"]
    owner = add(email="owner2@example.com")
    viewer = add(email="viewer@example.com", role="read_only")
    # seed a subscription as the owner, then also one... wait, viewer should see only their own.
    # Give the viewer a subscription created by admin.
    admin = add(email="admin2@example.com", role="admin")
    created = c.post("/v1/subscriptions", headers=auth(admin), json={
        "modules": {"ai_governance": "pro"}, "gateway": "stripe", "customer_id": str(viewer.id),
    })
    assert created.status_code == 201, created.text
    sid = created.json()["id"]
    assert created.json()["monthly_price_usd"] == "2000.00"
    h = auth(viewer)
    assert c.get("/v1/subscriptions", headers=h).json()["count"] == 1
    assert c.get(f"/v1/subscriptions/{sid}", headers=h).status_code == 200
    assert c.post("/v1/subscriptions", headers=h, json={
        "modules": {"ai_governance": "base"}, "gateway": "stripe",
    }).status_code == 403
    assert c.patch(f"/v1/subscriptions/{sid}", headers=h, json={"set_tiers": {"ai_governance": "enterprise"}}).status_code == 403
    assert c.delete(f"/v1/subscriptions/{sid}", headers=h).status_code == 403
    # owner cannot see the viewer's subscription
    assert c.get(f"/v1/subscriptions/{sid}", headers=auth(owner)).status_code == 404


def test_rbac_unauthenticated_and_forged_admin(sub_env):
    c, add, auth = sub_env["client"], sub_env["add_customer"], sub_env["auth"]
    user = add(email="plain@example.com")
    assert c.get("/v1/subscriptions").status_code == 401
    assert c.post("/v1/subscriptions", json={"modules": {"ai_governance": "base"}, "gateway": "stripe"}).status_code == 401
    # a customer token that claims admin is rejected
    forged = issue_token(sub_env["settings"], str(user.id), role="admin")
    assert c.get("/v1/subscriptions", headers={"Authorization": f"Bearer {forged}"}).status_code == 403


def test_validation_errors(sub_env):
    c, add, auth = sub_env["client"], sub_env["add_customer"], sub_env["auth"]
    h = auth(add(email="val@example.com"))
    assert c.post("/v1/subscriptions", headers=h, json={
        "modules": {"red_teaming": "base"}, "bundle": "security_core", "gateway": "stripe",
    }).status_code == 422
    assert c.post("/v1/subscriptions", headers=h, json={
        "modules": {"detection": "base"}, "gateway": "stripe",
    }).status_code == 422
    assert c.post("/v1/subscriptions", headers=h, json={
        "modules": {"red_teaming": "ultra"}, "gateway": "stripe",
    }).status_code == 422
    assert c.post("/v1/subscriptions", headers=h, json={
        "modules": {"red_teaming": "base"}, "gateway": "paypal",
    }).status_code == 422
    assert c.post("/v1/subscriptions", headers=h, json={
        "modules": {"red_teaming": "base"},
    }).status_code == 422  # missing gateway
    # cannot drop a required bundle module without clearing the bundle
    r = c.post("/v1/subscriptions", headers=h, json={
        "modules": {"red_teaming": "base", "ai_cybersecurity": "base"},
        "bundle": "security_core", "gateway": "stripe",
    })
    sid = r.json()["id"]
    assert c.patch(f"/v1/subscriptions/{sid}", headers=h,
                   json={"remove_modules": ["ai_cybersecurity"]}).status_code == 422
    # clearing the bundle then removing is allowed (a la carte red_teaming base = 500)
    ok = c.patch(f"/v1/subscriptions/{sid}", headers=h,
                 json={"bundle": None, "remove_modules": ["ai_cybersecurity"]})
    assert ok.status_code == 200, ok.text
    assert ok.json()["bundle"] is None and ok.json()["monthly_price_usd"] == "500.00"


def test_quote_and_catalog_endpoints(sub_env):
    c = sub_env["client"]
    cat = c.get("/v1/pricing")
    assert cat.status_code == 200
    assert cat.json()["modules"]["red_teaming"]["pro"] == "1500"
    q = c.post("/v1/pricing/quote", json={
        "modules": {"red_teaming": "pro", "ai_cybersecurity": "base"},
        "bundle": "security_core",
    })
    assert q.status_code == 200 and q.json()["monthly_price_usd"] == "2050.00"
    bad = c.post("/v1/pricing/quote", json={"modules": {"nope": "base"}})
    assert bad.status_code == 422


def test_swagger_lists_new_endpoints(sub_env):
    paths = sub_env["client"].get("/openapi.json").json()["paths"]
    for p in ("/v1/subscriptions", "/v1/subscriptions/{subscription_id}", "/v1/pricing", "/v1/pricing/quote"):
        assert p in paths
    assert "post" in paths["/v1/subscriptions"]
    assert "get" in paths["/v1/subscriptions"]
    assert "patch" in paths["/v1/subscriptions/{subscription_id}"]
    assert "delete" in paths["/v1/subscriptions/{subscription_id}"]
