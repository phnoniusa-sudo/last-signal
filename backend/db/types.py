"""Portable column types: JSONB on Postgres, JSON on SQLite."""
from __future__ import annotations

from sqlalchemy import JSON
from sqlalchemy.dialects.postgresql import JSONB

# Used for subscriptions.modules (module -> tier map).
ModulesJSON = JSON().with_variant(JSONB(), "postgresql")
