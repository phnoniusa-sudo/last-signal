"""JWT helpers.

Tokens are minted offline by whoever holds JWT_SECRET; this module has no HTTP
issuer and the API does not expose a register or login route.
"""
from __future__ import annotations

import time
import uuid

import jwt

ROLES = ("admin", "customer", "read_only")


def issue_token(settings, customer_id: str, role: str = "customer") -> str:
    if role not in ROLES:
        raise ValueError(f"role must be one of {ROLES}")
    now = int(time.time())
    return jwt.encode({"sub": customer_id, "iat": now, "exp": now + settings.jwt_ttl_seconds,
                       "iss": settings.jwt_issuer, "aud": settings.jwt_audience, "jti": uuid.uuid4().hex,
                       "role": role},
                      settings.jwt_secret, algorithm="HS256")


def decode_token(settings, token: str) -> str:
    return decode_claims(settings, token)["sub"]


def decode_claims(settings, token: str) -> dict:
    """Return {sub, role}. A missing role claim defaults to customer so existing tokens still work."""
    claims = jwt.decode(token, settings.jwt_secret, algorithms=["HS256"], audience=settings.jwt_audience,
                        issuer=settings.jwt_issuer, options={"require": ["exp", "sub", "iat"]})
    role = claims.get("role") or "customer"
    if role not in ROLES:
        raise jwt.InvalidTokenError("invalid role claim")
    return {"sub": claims["sub"], "role": role}
