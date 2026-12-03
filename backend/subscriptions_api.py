"""Subscriptions CRUD and pricing quote endpoints (/v1/...)."""
from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy.orm import Session

from backend.db.models import Subscription
from backend.pricing_catalog import (
    PricingError, catalog, monthly_price, quote as build_quote,
    validate_bundle, validate_gateway, validate_modules, assert_bundle_membership,
)
from backend.rbac import Actor, current_actor, get_db, http_pricing_error, require_write

router = APIRouter(tags=["subscriptions"])


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _serialize(row: Subscription) -> dict[str, Any]:
    modules = dict(row.modules or {})
    try:
        price = str(monthly_price(modules, row.bundle))
    except PricingError:
        price = None
    return {
        "id": str(row.id),
        "customer_id": str(row.customer_id),
        "modules": modules,
        "bundle": row.bundle,
        "gateway": row.gateway,
        "payment_method": row.gateway,  # alias used in the product brief
        "status": row.status,
        "monthly_price_usd": price,
        "currency": "USD",
        "created_at": row.created_at.isoformat() if row.created_at else None,
        "updated_at": row.updated_at.isoformat() if row.updated_at else None,
    }


def _visible_query(session: Session, actor: Actor):
    q = session.query(Subscription)
    if actor.role != "admin":
        q = q.filter(Subscription.customer_id == actor.customer_id)
    return q


def _get_or_404(session: Session, actor: Actor, sub_id: uuid.UUID) -> Subscription:
    row = session.get(Subscription, sub_id)
    if row is None:
        raise HTTPException(404, "subscription not found")
    if actor.role != "admin" and row.customer_id != actor.customer_id:
        raise HTTPException(404, "subscription not found")
    return row


class SubscriptionCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    modules: dict[str, str]
    bundle: str | None = None
    gateway: str | None = None
    payment_method: str | None = None  # alias for gateway
    customer_id: uuid.UUID | None = None  # admin only: create for another customer


class SubscriptionPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    modules: dict[str, str] | None = None          # full replacement of the module map
    set_tiers: dict[str, str] | None = None        # add or change individual modules
    remove_modules: list[str] | None = None
    bundle: str | None = Field(default=None)       # pass JSON null to clear
    bundle_set: bool = Field(default=False, exclude=True)
    gateway: str | None = None
    payment_method: str | None = None

    @model_validator(mode="before")
    @classmethod
    def _note_bundle_key(cls, data):
        if isinstance(data, dict) and "bundle" in data:
            data = dict(data)
            data["bundle_set"] = True
        return data


class QuoteIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    modules: dict[str, str]
    bundle: str | None = None


@router.get("/v1/pricing", summary="Module, tier, and bundle price catalog")
def pricing_catalog():
    return catalog()


@router.post("/v1/pricing/quote", summary="Compute a monthly price without opening a subscription")
def pricing_quote(body: QuoteIn):
    try:
        return build_quote(body.modules, body.bundle)
    except PricingError as e:
        raise http_pricing_error(e)


@router.post("/v1/subscriptions", status_code=201, summary="Create a subscription")
def create_subscription(
    body: SubscriptionCreate,
    actor: Actor = Depends(require_write),
    session: Session = Depends(get_db),
):
    gateway = body.gateway or body.payment_method
    if not gateway:
        raise HTTPException(422, "gateway (or payment_method) is required")
    if body.customer_id is not None and actor.role != "admin":
        raise HTTPException(403, "only an admin can create a subscription for another customer")
    owner = body.customer_id if (body.customer_id is not None and actor.role == "admin") else actor.customer_id
    try:
        modules = validate_modules(body.modules)
        bundle = validate_bundle(body.bundle)
        assert_bundle_membership(modules, bundle)
        gateway = validate_gateway(gateway)
        price = monthly_price(modules, bundle)
    except PricingError as e:
        raise http_pricing_error(e)
    row = Subscription(
        customer_id=owner,
        modules=modules,
        bundle=bundle,
        gateway=gateway,
        status="active",
        created_at=_now(),
        updated_at=_now(),
    )
    session.add(row)
    session.flush()
    out = _serialize(row)
    assert out["monthly_price_usd"] == str(price)
    return out


@router.get("/v1/subscriptions", summary="List subscriptions")
def list_subscriptions(
    actor: Actor = Depends(current_actor),
    session: Session = Depends(get_db),
):
    rows = _visible_query(session, actor).order_by(Subscription.created_at.desc()).all()
    return {"items": [_serialize(r) for r in rows], "count": len(rows)}


@router.get("/v1/subscriptions/{subscription_id}", summary="Get a subscription")
def get_subscription(
    subscription_id: uuid.UUID,
    actor: Actor = Depends(current_actor),
    session: Session = Depends(get_db),
):
    return _serialize(_get_or_404(session, actor, subscription_id))


@router.patch("/v1/subscriptions/{subscription_id}", summary="Update modules, tiers, bundle, or gateway")
def patch_subscription(
    subscription_id: uuid.UUID,
    body: SubscriptionPatch,
    actor: Actor = Depends(require_write),
    session: Session = Depends(get_db),
):
    row = _get_or_404(session, actor, subscription_id)
    if row.status == "canceled" and actor.role != "admin":
        raise HTTPException(409, "canceled subscriptions cannot be changed")
    try:
        modules = dict(row.modules or {})
        if body.modules is not None:
            modules = validate_modules(body.modules)
        if body.set_tiers:
            modules.update(validate_modules(body.set_tiers) if body.set_tiers else {})
            # validate_modules rejects empty; set_tiers may be a subset — validate each
            # The update above already validated set_tiers if we call validate_modules on it.
        if body.remove_modules:
            for name in body.remove_modules:
                modules.pop(name, None)
        modules = validate_modules(modules)
        bundle = validate_bundle(body.bundle) if body.bundle_set else row.bundle
        assert_bundle_membership(modules, bundle)
        gateway = row.gateway
        raw_gw = body.gateway or body.payment_method
        if raw_gw:
            gateway = validate_gateway(raw_gw)
        monthly_price(modules, bundle)  # raise if inconsistent
    except PricingError as e:
        raise http_pricing_error(e)
    row.modules = modules
    row.bundle = bundle
    row.gateway = gateway
    row.updated_at = _now()
    session.flush()
    return _serialize(row)


@router.delete("/v1/subscriptions/{subscription_id}", summary="Soft-cancel a subscription")
def cancel_subscription(
    subscription_id: uuid.UUID,
    actor: Actor = Depends(require_write),
    session: Session = Depends(get_db),
):
    row = _get_or_404(session, actor, subscription_id)
    row.status = "canceled"
    row.updated_at = _now()
    session.flush()
    return _serialize(row)
