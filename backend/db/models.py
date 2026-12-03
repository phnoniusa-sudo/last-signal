"""SQLAlchemy models for the four subscription-platform tables.

The existing local portal still uses backend.repository.SQLiteRepository
(customers.customer_id as cus_..., password_hash, entitlements, ...). That
schema is unchanged. These models are the Alembic-managed Postgres target
(with SQLite-compatible types for tests).

customers.id is a UUID, as specified. Existing portal accounts use a
legacy cus_* id; that value is stored in customers.legacy_customer_id so
the existing JWT `sub` can be resolved without rewriting auth.
customers.role (admin | customer | read_only) is also an extension so
RBAC can be stored and issued in the JWT. Password hashes stay in the
legacy repository.
"""
from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    BigInteger, CheckConstraint, DateTime, ForeignKey, Index, Numeric,
    String, Uuid, func,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

from backend.db.types import ModulesJSON
from backend.pricing_catalog import (
    BUNDLES, GATEWAYS, INVOICE_STATUSES, SUBSCRIPTION_STATUSES,
)


class Base(DeclarativeBase):
    pass


_GATEWAY_CHECK = "(" + ", ".join(repr(g) for g in GATEWAYS) + ")"
_STATUS_CHECK = "(" + ", ".join(repr(s) for s in SUBSCRIPTION_STATUSES) + ")"
_INVOICE_CHECK = "(" + ", ".join(repr(s) for s in INVOICE_STATUSES) + ")"
_BUNDLE_CHECK = "(" + ", ".join(repr(b) for b in BUNDLES) + ")"
_ROLE_CHECK = "('admin', 'customer', 'read_only')"


class Customer(Base):
    __tablename__ = "customers"
    __table_args__ = (
        CheckConstraint(f"role IN {_ROLE_CHECK}", name="ck_customers_role"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    email: Mapped[str] = mapped_column(String(254), nullable=False, unique=True, index=True)
    company_name: Mapped[str | None] = mapped_column(String(200), nullable=True)
    registration_date: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(),
    )
    # Extensions beyond the four specified columns (see module docstring).
    role: Mapped[str] = mapped_column(String(32), nullable=False, default="customer", server_default="customer")
    legacy_customer_id: Mapped[str | None] = mapped_column(String(40), nullable=True, unique=True)

    subscriptions: Mapped[list[Subscription]] = relationship(back_populates="customer")


class Subscription(Base):
    __tablename__ = "subscriptions"
    __table_args__ = (
        CheckConstraint(f"gateway IN {_GATEWAY_CHECK}", name="ck_subscriptions_gateway"),
        CheckConstraint(f"status IN {_STATUS_CHECK}", name="ck_subscriptions_status"),
        CheckConstraint(f"bundle IS NULL OR bundle IN {_BUNDLE_CHECK}", name="ck_subscriptions_bundle"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    customer_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("customers.id", ondelete="CASCADE"), nullable=False, index=True,
    )
    modules: Mapped[dict] = mapped_column(ModulesJSON, nullable=False)
    bundle: Mapped[str | None] = mapped_column(String(64), nullable=True)
    gateway: Mapped[str] = mapped_column(String(32), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="active", server_default="active")
    # Stripe linkage (migration 002). checkout session id makes webhook retries idempotent.
    stripe_checkout_session_id: Mapped[str | None] = mapped_column(String(255), nullable=True, unique=True)
    stripe_subscription_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now(),
    )

    customer: Mapped[Customer] = relationship(back_populates="subscriptions")


class Invoice(Base):
    __tablename__ = "invoices"
    __table_args__ = (
        CheckConstraint(f"source_gateway IN {_GATEWAY_CHECK}", name="ck_invoices_source_gateway"),
        CheckConstraint(f"payment_status IN {_INVOICE_CHECK}", name="ck_invoices_payment_status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    customer_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("customers.id", ondelete="CASCADE"), nullable=False, index=True,
    )
    subscription_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("subscriptions.id", ondelete="SET NULL"), nullable=True,
    )
    invoice_date: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    currency: Mapped[str] = mapped_column(String(8), nullable=False, default="USD", server_default="USD")
    payment_status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending", server_default="pending")
    source_gateway: Mapped[str] = mapped_column(String(32), nullable=False)
    # For Solana Pay quotes: unconfirmed invoices expire after 30 minutes.
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class UsageLog(Base):
    __tablename__ = "usage_logs"
    __table_args__ = (
        Index("ix_usage_logs_customer_timestamp", "customer_id", "timestamp"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    customer_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("customers.id", ondelete="CASCADE"), nullable=False,
    )
    module_name: Mapped[str] = mapped_column(String(64), nullable=False)
    action: Mapped[str] = mapped_column(String(64), nullable=False)
    timestamp: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(),
    )
