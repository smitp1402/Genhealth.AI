"""add review state to orders

Revision ID: 0002
Revises: 0001
Create Date: 2026-11-29
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "orders",
        sa.Column("review_state", sa.String(20), nullable=False, server_default="confirmed"),
    )
    op.alter_column("orders", "review_state", server_default=None)
    op.add_column("orders", sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True))
    op.create_index("ix_orders_review_state", "orders", ["review_state"])


def downgrade() -> None:
    op.drop_index("ix_orders_review_state", table_name="orders")
    op.drop_column("orders", "reviewed_at")
    op.drop_column("orders", "review_state")
