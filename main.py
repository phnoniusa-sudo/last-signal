"""LastSignal API: subscriptions, pricing, JWT RBAC, and rate limiting.

Start with `uvicorn main:app --host 0.0.0.0 --port 8080`. There is no public
registration, login, or token-minting route. Caller identity comes from a
Bearer JWT minted offline with JWT_SECRET.
"""
from __future__ import annotations

import logging
import os
import time
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse

from backend.config import Settings
from backend.landing import render_landing
from backend.db.session import make_session_factory
from backend.ratelimit import RateLimiter
from backend.stripe_api import router as stripe_router
from backend.subscriptions_api import router as subscriptions_router

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
log = logging.getLogger("lastsignal")
ROOT = Path(__file__).resolve().parent


def upgrade_schema(database_url: str) -> None:
    """Apply Alembic migrations (revision 001_subscription_platform) to the configured database."""
    from alembic import command
    from alembic.config import Config

    os.environ["DATABASE_URL"] = database_url
    cfg = Config(str(ROOT / "alembic.ini"))
    command.upgrade(cfg, "head")


def create_app(settings: Settings | None = None, session_factory=None, limiter: RateLimiter | None = None) -> FastAPI:
    settings = settings or Settings.from_env()
    if session_factory is None:
        upgrade_schema(settings.database_url)
        session_factory = make_session_factory(settings.database_url, create_all=False)
    limiter = limiter or RateLimiter()

    app = FastAPI(title="LastSignal API", version="0.1.0", docs_url="/docs", redoc_url=None)
    app.state.settings = settings
    app.state.session_factory = session_factory
    app.state.limiter = limiter
    app.include_router(subscriptions_router)
    app.include_router(stripe_router)

    @app.middleware("http")
    async def ip_rate_limit(request: Request, call_next):
        ip = request.client.host if request.client else "unknown"
        ok, retry = limiter.hit(f"ip:{ip}", settings.ip_rate_limit, settings.rate_window_seconds)
        if not ok:
            return JSONResponse({"detail": "rate limit exceeded (ip)"}, status_code=429,
                                headers={"Retry-After": str(retry)})
        return await call_next(request)

    @app.get("/health")
    def health():
        return {"status": "ok"}

    @app.get("/", response_class=HTMLResponse, summary="LastSignal landing page")
    def root():
        return HTMLResponse(render_landing())

    return app


# uvicorn main:app. Tests import create_app and build their own app; skip the default here.
import sys
app = create_app() if "pytest" not in sys.modules else None
