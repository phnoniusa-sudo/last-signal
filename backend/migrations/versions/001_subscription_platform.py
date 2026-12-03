"""Four subscription-platform tables: customers, subscriptions, invoices, usage_logs.

Revision ID: 001_subscription_platform
Revises:
Create Date: 2026-12-02

Target is Postgres. Types use variants so the same revision upgrades and
downgrades against SQLite in tests. Do not apply this revision to the
existing local-portal LASTSIGNAL_DB SQLite (different customers schema).
"""
from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

# revision identifiers, used by Alembic.
revision: str = "001_subscription_platform"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# JSONB on Postgres, JSON everywhere else (including SQLite).
MODULES_JSON = sa.JSON().with_variant(JSONB(), "postgresql")
# SQLite autoincrement only works with INTEGER primary keys.
USAGE_ID = sa.BigInteger().with_variant(sa.Integer(), "sqlite")


def upgrade() -> None:
    op.create_table(
        "customers",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("email", sa.String(254), nullable=False),
        sa.Column("company_name", sa.String(200), nullable=True),
        sa.Column("registration_date", sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.text("CURRENT_TIMESTAMP")),
        # Extensions: RBAC role, and a link to the existing portal's cus_* id.
        sa.Column("role", sa.String(32), nullable=False, server_default="customer"),
        sa.Column("legacy_customer_id", sa.String(40), nullable=True),
        sa.CheckConstraint("role IN ('admin', 'customer', 'read_only')", name="ck_customers_role"),
        sa.UniqueConstraint("email", name="uq_customers_email"),
        sa.UniqueConstraint("legacy_customer_id", name="uq_customers_legacy_customer_id"),
    )
    op.create_index("ix_customers_email", "customers", ["email"], unique=True)

    op.create_table(
        "subscriptions",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("customer_id", sa.Uuid(as_uuid=True), sa.ForeignKey("customers.id", ondelete="CASCADE"),
                  nullable=False),
        sa.Column("modules", MODULES_JSON, nullable=False),
        sa.Column("bundle", sa.String(64), nullable=True),
        sa.Column("gateway", sa.String(32), nullable=False),
        sa.Column("status", sa.String(32), nullable=False, server_default="active"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.text("CURRENT_TIMESTAMP")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.text("CURRENT_TIMESTAMP")),
        sa.CheckConstraint(
            "gateway IN ('stripe', 'chargebee', 'solana_pay', 'ach')",
            name="ck_subscriptions_gateway",
        ),
        sa.CheckConstraint(
            "status IN ('active', 'canceled', 'past_due')",
            name="ck_subscriptions_status",
        ),
        sa.CheckConstraint(
            "bundle IS NULL OR bundle IN ('security_core', 'compliance_plus', 'full_stack')",
            name="ck_subscriptions_bundle",
        ),
    )
    op.create_index("ix_subscriptions_customer_id", "subscriptions", ["customer_id"])

    op.create_table(
        "invoices",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("customer_id", sa.Uuid(as_uuid=True), sa.ForeignKey("customers.id", ondelete="CASCADE"),
                  nullable=False),
        sa.Column("subscription_id", sa.Uuid(as_uuid=True),
                  sa.ForeignKey("subscriptions.id", ondelete="SET NULL"), nullable=True),
        sa.Column("invoice_date", sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.text("CURRENT_TIMESTAMP")),
        sa.Column("amount", sa.Numeric(12, 2), nullable=False),
        sa.Column("currency", sa.String(8), nullable=False, server_default="USD"),
        sa.Column("payment_status", sa.String(32), nullable=False, server_default="pending"),
        sa.Column("source_gateway", sa.String(32), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "source_gateway IN ('stripe', 'chargebee', 'solana_pay', 'ach')",
            name="ck_invoices_source_gateway",
        ),
        sa.CheckConstraint(
            "payment_status IN ('pending', 'paid', 'expired', 'failed')",
            name="ck_invoices_payment_status",
        ),
    )
    op.create_index("ix_invoices_customer_id", "invoices", ["customer_id"])

    op.create_table(
        "usage_logs",
        sa.Column("id", USAGE_ID, primary_key=True, autoincrement=True, nullable=False),
        sa.Column("customer_id", sa.Uuid(as_uuid=True), sa.ForeignKey("customers.id", ondelete="CASCADE"),
                  nullable=False),
        sa.Column("module_name", sa.String(64), nullable=False),
        sa.Column("action", sa.String(64), nullable=False),
        sa.Column("timestamp", sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.text("CURRENT_TIMESTAMP")),
    )
    op.create_index("ix_usage_logs_customer_timestamp", "usage_logs", ["customer_id", "timestamp"])


def downgrade() -> None:
    op.drop_index("ix_usage_logs_customer_timestamp", table_name="usage_logs")
    op.drop_table("usage_logs")
    op.drop_index("ix_invoices_customer_id", table_name="invoices")
    op.drop_table("invoices")
    op.drop_index("ix_subscriptions_customer_id", table_name="subscriptions")
    op.drop_table("subscriptions")
    op.drop_index("ix_customers_email", table_name="customers")
    op.drop_table("customers")
