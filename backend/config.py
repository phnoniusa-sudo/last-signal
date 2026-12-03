"""Settings from environment variables. No secrets are stored in this repository."""
from __future__ import annotations

import logging
import os
import secrets
from dataclasses import dataclass

log = logging.getLogger("lastsignal")

DEFAULT_SQLITE_URL = "sqlite:////tmp/lastsignal.db"


@dataclass
class Settings:
    jwt_secret: str
    jwt_ttl_seconds: int = 1800
    jwt_issuer: str = "lastsignal.io"
    jwt_audience: str = "lastsignal-api"
    ip_rate_limit: int = 120          # requests per window per client IP
    user_rate_limit: int = 60         # requests per window per customer
    rate_window_seconds: int = 60
    database_url: str = DEFAULT_SQLITE_URL
    jwt_secret_ephemeral: bool = False
    stripe_secret_key: str = ""
    stripe_webhook_secret: str = ""
    public_base_url: str = "https://last-signal.fly.dev"
    checkout_rate_limit: int = 20     # checkout starts per window per client IP

    @classmethod
    def from_env(cls) -> "Settings":
        secret = (os.environ.get("JWT_SECRET") or "").strip()
        ephemeral = False
        if not secret:
            secret = secrets.token_urlsafe(48)
            ephemeral = True
            log.warning(
                "JWT_SECRET is not set; generated an ephemeral secret for this process. "
                "Tokens will not survive a restart. Set JWT_SECRET in the environment."
            )
        elif secret.upper().startswith("PLACEHOLDER") or len(secret) < 32:
            raise RuntimeError("JWT_SECRET must be 32+ characters and must not be a placeholder")
        url = (os.environ.get("DATABASE_URL") or "").strip()
        if not url:
            url = DEFAULT_SQLITE_URL
            log.warning("DATABASE_URL is not set; using SQLite at /tmp/lastsignal.db")
        return cls(
            jwt_secret=secret, database_url=url, jwt_secret_ephemeral=ephemeral,
            stripe_secret_key=(os.environ.get("STRIPE_SECRET_KEY") or "").strip(),
            stripe_webhook_secret=(os.environ.get("STRIPE_WEBHOOK_SECRET") or "").strip(),
            public_base_url=(os.environ.get("PUBLIC_BASE_URL") or "https://last-signal.fly.dev").strip().rstrip("/"),
        )
