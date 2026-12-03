"""Stripe Checkout (test or live, decided by the key in STRIPE_SECRET_KEY).

POST /v1/checkout           public (IP rate limited + checkout_rate_limit); starts a Checkout Session.
POST /v1/webhook/stripe     Stripe-signed; creates customer + subscription on checkout.session.completed.
GET  /v1/checkout/success   HTML confirmation page.

Prices are resolved from Stripe by lookup_key (ls_<module>_<tier>, ls_bundle_<name>), the same keys
as pricing_catalog. The amount Stripe holds must equal pricing_catalog; a mismatch is refused.
"""
from __future__ import annotations

import html
import logging
from datetime import datetime, timezone

import stripe
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.exc import IntegrityError

from backend.db.models import Customer, Subscription
from backend.pricing_catalog import (
    BUNDLE_MODULES, BUNDLE_PRICES_USD, BUNDLES, MODULE_PRICES_USD, MODULES, TIERS,
    bundle_lookup_key, module_lookup_key,
)

log = logging.getLogger("lastsignal")
router = APIRouter(tags=["checkout"])


class CheckoutRequest(BaseModel):
    """{"module":"red_teaming","tier":"pro"} or {"module":"full_stack","bundle":true}.

    bundle=true means `module` holds the bundle name (tier is base; bundles are base-tier only).
    """
    model_config = ConfigDict(extra="forbid")
    module: str = Field(..., examples=["red_teaming", "full_stack"])
    tier: str = Field("base", examples=["base", "pro", "enterprise"])
    bundle: bool = False
    customer_email: str | None = Field(None, max_length=254)


def resolve_item(module: str, tier: str, bundle: bool) -> dict:
    """Validate against pricing_catalog. Returns lookup_key, expected cents, metadata, modules, bundle."""
    module, tier = (module or "").strip().lower(), (tier or "base").strip().lower()
    if bundle:
        if module not in BUNDLES:
            raise HTTPException(422, f"unknown bundle {module!r}; expected one of {list(BUNDLES)}")
        if tier != "base":
            raise HTTPException(422, "bundles are sold at the base tier only")
        return {"lookup_key": bundle_lookup_key(module),
                "cents": int(BUNDLE_PRICES_USD[module] * 100),
                "metadata": {"bundle": module, "module": module, "tier": "base", "is_bundle": "true"},
                "modules": {m: "base" for m in sorted(BUNDLE_MODULES[module])}, "bundle": module,
                "label": module}
    if module not in MODULES:
        raise HTTPException(422, f"unknown module {module!r}; expected one of {list(MODULES)} (or set bundle=true)")
    if tier not in TIERS:
        raise HTTPException(422, f"unknown tier {tier!r}; expected one of {list(TIERS)}")
    return {"lookup_key": module_lookup_key(module, tier),
            "cents": int(MODULE_PRICES_USD[module][tier] * 100),
            "metadata": {"module": module, "tier": tier, "is_bundle": "false"},
            "modules": {module: tier}, "bundle": None, "label": f"{module} ({tier})"}


def _plain(obj) -> dict:
    """Stripe objects are not dicts in stripe>=15; convert (plain dicts pass through)."""
    return obj.to_dict() if hasattr(obj, "to_dict") else obj


def _settings(request: Request):
    return request.app.state.settings


def _price_for(item: dict, api_key: str):
    prices = stripe.Price.list(lookup_keys=[item["lookup_key"]], active=True, limit=1, api_key=api_key).data
    if not prices:
        raise HTTPException(502, "price is not available")
    p = prices[0]
    rec = _plain(p.recurring) if p.recurring else {}
    if p.unit_amount != item["cents"] or p.currency != "usd" or rec.get("interval") != "month":
        log.error("Stripe price %s does not match the catalog", item["lookup_key"])
        raise HTTPException(502, "price is not available")
    return p


@router.post("/v1/checkout", summary="Start a Stripe Checkout session (public)")
def create_checkout(body: CheckoutRequest, request: Request):
    s = _settings(request)
    if not s.stripe_secret_key:
        raise HTTPException(503, "checkout is not configured")
    ok, retry = request.app.state.limiter.hit(
        f"checkout:{request.client.host if request.client else 'unknown'}", s.checkout_rate_limit, s.rate_window_seconds)
    if not ok:
        return JSONResponse({"detail": "rate limit exceeded (checkout)"}, status_code=429,
                            headers={"Retry-After": str(retry)})
    item = resolve_item(body.module, body.tier, body.bundle)
    try:
        price = _price_for(item, s.stripe_secret_key)
        params = dict(
            mode="subscription",
            line_items=[{"price": price.id, "quantity": 1}],
            success_url=f"{s.public_base_url}/v1/checkout/success?session_id={{CHECKOUT_SESSION_ID}}",
            cancel_url=f"{s.public_base_url}/v1/pricing",
            metadata=item["metadata"],
            subscription_data={"metadata": item["metadata"]},
            api_key=s.stripe_secret_key,
        )
        if body.customer_email:
            params["customer_email"] = body.customer_email
        session = stripe.checkout.Session.create(**params)
    except HTTPException:
        raise
    except stripe.StripeError as e:
        log.error("Stripe checkout error: %s", type(e).__name__)
        raise HTTPException(502, "could not start checkout")
    return {"url": session.url, "session_id": session.id}


@router.post("/v1/webhook/stripe", summary="Stripe webhook (signature verified)", include_in_schema=False)
async def stripe_webhook(request: Request):
    s = _settings(request)
    if not s.stripe_webhook_secret:
        raise HTTPException(503, "webhook is not configured")
    payload = await request.body()
    sig = request.headers.get("stripe-signature", "")
    try:
        event = stripe.Webhook.construct_event(payload, sig, s.stripe_webhook_secret)
    except (ValueError, stripe.SignatureVerificationError):
        raise HTTPException(400, "invalid signature")
    if event["type"] != "checkout.session.completed":
        return {"received": True, "handled": False}
    sess = _plain(event["data"]["object"])
    result = _record_purchase(request, sess)
    return {"received": True, "handled": True, **result}


def _record_purchase(request: Request, sess) -> dict:
    meta = sess.get("metadata") or {}
    bundle = meta.get("bundle") if meta.get("is_bundle") == "true" else None
    try:
        item = resolve_item(meta.get("module", ""), meta.get("tier", "base"), bundle is not None)
    except HTTPException:
        log.error("checkout.session.completed %s has unusable metadata", sess.get("id"))
        raise HTTPException(400, "unrecognized plan metadata")
    email = ((sess.get("customer_details") or {}).get("email") or sess.get("customer_email") or "").strip().lower()
    if not email:
        raise HTTPException(400, "no customer email on session")
    factory = request.app.state.session_factory
    with factory() as db:
        existing = db.query(Subscription).filter_by(stripe_checkout_session_id=sess["id"]).one_or_none()
        if existing:
            return {"subscription_id": str(existing.id), "duplicate": True}
        try:
            cust = db.query(Customer).filter_by(email=email).one_or_none()
            if cust is None:
                cust = Customer(email=email, role="customer")
                db.add(cust)
                db.flush()
            sub = Subscription(
                customer_id=cust.id, modules=item["modules"], bundle=item["bundle"], gateway="stripe",
                status="active", stripe_checkout_session_id=sess["id"],
                stripe_subscription_id=sess.get("subscription") if isinstance(sess.get("subscription"), str) else None,
            )
            db.add(sub)
            db.commit()
            return {"subscription_id": str(sub.id), "duplicate": False}
        except IntegrityError:
            db.rollback()  # concurrent retry won the race
            existing = db.query(Subscription).filter_by(stripe_checkout_session_id=sess["id"]).one_or_none()
            if existing:
                return {"subscription_id": str(existing.id), "duplicate": True}
            raise


def _page(title: str, body: str, status: int = 200) -> HTMLResponse:
    doc = ("<!doctype html><html lang=en><head><meta charset=utf-8>"
           "<meta name=viewport content='width=device-width,initial-scale=1'>"
           f"<title>{html.escape(title)}</title><style>body{{font-family:system-ui,sans-serif;max-width:34rem;"
           "margin:4rem auto;padding:0 1rem;color:#111}.card{border:1px solid #ddd;border-radius:12px;padding:1.5rem}"
           "</style></head><body><div class=card>" + body + "</div></body></html>")
    return HTMLResponse(doc, status_code=status)


@router.get("/v1/checkout/success", response_class=HTMLResponse, summary="Purchase confirmation page")
def checkout_success(request: Request, session_id: str = ""):
    s = _settings(request)
    if not session_id.startswith("cs_") or not s.stripe_secret_key:
        return _page("Checkout", "<h1>Checkout</h1><p>We couldn't find that checkout session.</p>", 404)
    try:
        sess = _plain(stripe.checkout.Session.retrieve(session_id, api_key=s.stripe_secret_key))
    except stripe.StripeError:
        return _page("Checkout", "<h1>Checkout</h1><p>We couldn't find that checkout session.</p>", 404)
    meta = sess.get("metadata") or {}
    plan = meta.get("bundle") or meta.get("module") or "your plan"
    tier = "" if meta.get("is_bundle") == "true" else meta.get("tier", "")
    plan_txt = plan.replace("_", " ").title() + (f" ({tier})" if tier else "")
    paid = sess.get("status") == "complete"
    amount = sess.get("amount_total")
    amt = f"<p>Amount: ${amount / 100:,.2f} per month</p>" if isinstance(amount, int) else ""
    head = "Thank you, your purchase is confirmed" if paid else "Your checkout is not complete yet"
    return _page("LastSignal checkout",
                 f"<h1>{html.escape(head)}</h1><p>Plan: <b>{html.escape(plan_txt)}</b></p>"
                 f"<p>Status: {html.escape(str(sess.get('status', 'unknown')))}"
                 f" / payment {html.escape(str(sess.get('payment_status', 'unknown')))}</p>{amt}"
                 "<p>Your subscription will be active shortly. A receipt is sent to your email.</p>")
