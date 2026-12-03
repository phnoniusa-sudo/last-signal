"""Additive: Stripe checkout session / subscription ids on subscriptions (webhook idempotency).

Revision ID: 002_stripe_linkage
Revises: 001_subscription_platform
Create Date: 2026-12-02
"""
from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "002_stripe_linkage"
down_revision: Union[str, None] = "001_subscription_platform"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("subscriptions") as b:
        b.add_column(sa.Column("stripe_checkout_session_id", sa.String(255), nullable=True))
        b.add_column(sa.Column("stripe_subscription_id", sa.String(255), nullable=True))
        b.create_unique_constraint("uq_subscriptions_stripe_checkout_session_id", ["stripe_checkout_session_id"])


def downgrade() -> None:
    with op.batch_alter_table("subscriptions") as b:
        b.drop_constraint("uq_subscriptions_stripe_checkout_session_id", type_="unique")
        b.drop_column("stripe_subscription_id")
        b.drop_column("stripe_checkout_session_id")
