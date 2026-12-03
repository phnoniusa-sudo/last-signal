"""Alembic upgrade / downgrade against SQLite."""
from __future__ import annotations

import os
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, inspect

ROOT = Path(__file__).resolve().parents[1]
TABLES = {"customers", "subscriptions", "invoices", "usage_logs"}


def _cfg() -> Config:
    return Config(str(ROOT / "alembic.ini"))


def _assert_schema(engine):
    insp = inspect(engine)
    names = set(insp.get_table_names())
    assert TABLES <= names
    email_idxs = insp.get_indexes("customers")
    assert any(i["unique"] and i["column_names"] == ["email"] or
               (i["column_names"] == ["email"]) for i in email_idxs)
    cols = {c["name"] for c in insp.get_columns("customers")}
    assert {"id", "email", "company_name", "registration_date", "role", "legacy_customer_id"} <= cols
    sub_cols = {c["name"] for c in insp.get_columns("subscriptions")}
    assert {"id", "customer_id", "modules", "bundle", "gateway", "status", "created_at", "updated_at"} <= sub_cols
    inv_cols = {c["name"] for c in insp.get_columns("invoices")}
    assert {"id", "customer_id", "subscription_id", "invoice_date", "amount", "currency",
            "payment_status", "source_gateway", "expires_at"} <= inv_cols
    usage_idxs = insp.get_indexes("usage_logs")
    assert any(i["column_names"] == ["customer_id", "timestamp"] for i in usage_idxs)
    fks = insp.get_foreign_keys("subscriptions")
    assert any(fk["referred_table"] == "customers" and "customer_id" in fk["constrained_columns"] for fk in fks)


def test_upgrade_downgrade_sqlite(tmp_path):
    db = tmp_path / "alembic.sqlite"
    url = f"sqlite:///{db}"
    prev = os.environ.get("DATABASE_URL")
    os.environ["DATABASE_URL"] = url
    cfg = _cfg()
    try:
        command.upgrade(cfg, "head")
        engine = create_engine(url)
        _assert_schema(engine)
        command.upgrade(cfg, "head")
        command.downgrade(cfg, "base")
        remaining = set(inspect(engine).get_table_names())
        assert TABLES.isdisjoint(remaining)
        command.upgrade(cfg, "head")
        _assert_schema(engine)
        engine.dispose()
    finally:
        if prev is None:
            os.environ.pop("DATABASE_URL", None)
        else:
            os.environ["DATABASE_URL"] = prev
