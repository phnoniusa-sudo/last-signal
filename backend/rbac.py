"""JWT actor + RBAC dependency for the subscription API.

Reuses backend.security.decode_claims. A missing role claim is treated as
`customer`, so tokens issued before this change still work. The IP rate
limiter already applied by the app middleware still applies; this
dependency also records a per-user hit, same window as the rest of the API.
"""
from __future__ import annotations

import uuid
from collections.abc import Iterator
from dataclasses import dataclass

from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from backend.db.models import Customer
from backend.pricing_catalog import PricingError
from backend.security import ROLES, decode_claims

_bearer = HTTPBearer(auto_error=False)


@dataclass
class Actor:
    """The authenticated caller for subscription routes."""
    customer_id: uuid.UUID          # SQLAlchemy customers.id
    role: str
    email: str
    legacy_customer_id: str | None


def get_db(request: Request) -> Iterator[Session]:
    factory = getattr(request.app.state, "session_factory", None)
    if factory is None:
        raise HTTPException(503, "subscription database is not configured")
    session = factory()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def _provision_from_repo(request: Request, session: Session, legacy_id: str) -> Customer | None:
    """If this JWT names a legacy portal customer, create a matching UUID row."""
    repo = getattr(request.app.state, "repo", None)
    if repo is None:
        return None
    row = repo.get_customer(legacy_id)
    if not row:
        return None
    existing = session.query(Customer).filter(Customer.email == row["email"]).one_or_none()
    if existing:
        if not existing.legacy_customer_id:
            existing.legacy_customer_id = legacy_id
            session.flush()
        return existing
    c = Customer(
        id=uuid.uuid4(),
        email=row["email"],
        company_name=row.get("company") or None,
        role="customer",
        legacy_customer_id=legacy_id,
    )
    session.add(c)
    session.flush()
    return c


def current_actor(
    request: Request,
    cred: HTTPAuthorizationCredentials | None = Depends(_bearer),
    session: Session = Depends(get_db),
) -> Actor:
    if not cred or cred.scheme.lower() != "bearer":
        raise HTTPException(401, "missing bearer token")
    settings = request.app.state.settings
    try:
        claims = decode_claims(settings, cred.credentials)
    except Exception:
        raise HTTPException(401, "invalid or expired token")
    role = claims["role"]
    if role not in ROLES:
        raise HTTPException(401, "invalid role claim")
    sub = claims["sub"]
    customer = None
    try:
        cid = uuid.UUID(str(sub))
        customer = session.get(Customer, cid)
    except ValueError:
        customer = session.query(Customer).filter(Customer.legacy_customer_id == sub).one_or_none()
        if customer is None:
            customer = _provision_from_repo(request, session, sub)
    if customer is None:
        raise HTTPException(401, "unknown customer")
    stored = customer.role or "customer"
    # A JWT cannot self-elevate: admin/read_only in the token is honored only
    # when the stored role matches. A stored admin/read_only is honored even
    # if the token still says customer (e.g. issued before a role change).
    if role in {"admin", "read_only"} and stored != role:
        raise HTTPException(403, f"{role} role is not granted to this account")
    effective = stored if stored in {"admin", "read_only"} else role
    request.state.customer_id = str(customer.id)
    limiter = request.app.state.limiter
    ok, retry = limiter.hit(f"user:{customer.id}", settings.user_rate_limit, settings.rate_window_seconds)
    if not ok:
        raise HTTPException(429, "rate limit exceeded (user)", headers={"Retry-After": str(retry)})
    return Actor(customer_id=customer.id, role=effective, email=customer.email,
                 legacy_customer_id=customer.legacy_customer_id)


def require_roles(*allowed: str):
    allowed_set = set(allowed)

    def _dep(actor: Actor = Depends(current_actor)) -> Actor:
        if actor.role not in allowed_set:
            raise HTTPException(403, "insufficient role")
        return actor
    return _dep


require_any = current_actor
require_write = require_roles("admin", "customer")


def http_pricing_error(exc: PricingError) -> HTTPException:
    return HTTPException(422, str(exc))
