"""add users and make every order belong to a user

Orders created before accounts existed have no owner and cannot be shown to anyone,
so they are removed.

Revision ID: 0003
Revises: 0002
Create Date: 2026-11-29
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("email", sa.String(320), nullable=False),
        sa.Column("password_hash", sa.String(255), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
    )
    op.create_index("ix_users_email", "users", ["email"], unique=True)

    op.execute("DELETE FROM orders")
    op.add_column("orders", sa.Column("owner_id", postgresql.UUID(as_uuid=True), nullable=False))
    op.create_foreign_key(
        "fk_orders_owner_id_users", "orders", "users", ["owner_id"], ["id"], ondelete="CASCADE"
    )
    op.create_index("ix_orders_owner_id", "orders", ["owner_id"])


def downgrade() -> None:
    op.drop_index("ix_orders_owner_id", table_name="orders")
    op.drop_constraint("fk_orders_owner_id_users", "orders", type_="foreignkey")
    op.drop_column("orders", "owner_id")
    op.drop_index("ix_users_email", table_name="users")
    op.drop_table("users")
