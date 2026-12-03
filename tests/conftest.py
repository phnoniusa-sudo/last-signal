"""Test helpers for the public LastSignal API subset. No network, no secrets."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.config import Settings
from backend.db.models import Base, Customer
from backend.db.session import make_engine, make_session_factory
from backend.security import issue_token
from main import create_app

TEST_JWT = "test-only-jwt-secret-" + "x" * 32


def make_settings(**kw) -> Settings:
    base = dict(jwt_secret=TEST_JWT, database_url="sqlite://")
    base.update(kw)
    return Settings(**base)


@pytest.fixture
def sub_env():
    url = "sqlite://"
    engine = make_engine(url)
    Base.metadata.create_all(engine)
    factory = make_session_factory(engine=engine, create_all=False)
    settings = make_settings(database_url=url)
    app = create_app(settings, session_factory=factory)
    client = TestClient(app)

    def add_customer(*, email: str, role: str = "customer", company_name: str | None = "Acme") -> Customer:
        with Session(engine) as s:
            row = Customer(email=email, role=role, company_name=company_name)
            s.add(row)
            s.commit()
            s.refresh(row)
            s.expunge(row)
            return row

    def auth(customer: Customer, role: str | None = None) -> dict:
        token = issue_token(settings, str(customer.id), role=role or customer.role)
        return {"Authorization": f"Bearer {token}"}

    yield {"client": client, "settings": settings, "engine": engine,
           "add_customer": add_customer, "auth": auth, "app": app}
    engine.dispose()
