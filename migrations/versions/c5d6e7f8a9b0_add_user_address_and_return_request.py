"""add user_address and return_request tables

Revision ID: c5d6e7f8a9b0
Revises: b4c5d6e7f8a9
Create Date: 2026-07-11 00:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "c5d6e7f8a9b0"
down_revision: Union[str, Sequence[str], None] = "b4c5d6e7f8a9"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    tables = set(inspector.get_table_names())

    if "user_address" not in tables:
        op.create_table(
            "user_address",
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("user_id", sa.Integer(), nullable=False),
            sa.Column("label", sa.String(length=40), nullable=True),
            sa.Column("full_name", sa.String(length=255), nullable=True),
            sa.Column("phone", sa.String(length=40), nullable=True),
            sa.Column("address1", sa.String(length=255), nullable=False),
            sa.Column("address2", sa.String(length=255), nullable=True),
            sa.Column("suburb", sa.String(length=120), nullable=True),
            sa.Column("city", sa.String(length=120), nullable=False),
            sa.Column("province", sa.String(length=120), nullable=True),
            sa.Column("postal_code", sa.String(length=10), nullable=False),
            sa.Column("country", sa.String(length=2), nullable=False),
            sa.Column("is_default", sa.Boolean(), nullable=False),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.ForeignKeyConstraint(["user_id"], ["user.id"]),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index(
            op.f("ix_user_address_user_id"),
            "user_address",
            ["user_id"],
            unique=False,
        )

    if "return_request" not in tables:
        op.create_table(
            "return_request",
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("order_id", sa.Integer(), nullable=False),
            sa.Column("user_id", sa.Integer(), nullable=False),
            sa.Column("reason", sa.String(length=2000), nullable=False),
            sa.Column("status", sa.String(length=32), nullable=False),
            sa.Column("admin_note", sa.String(length=2000), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("updated_at", sa.DateTime(), nullable=False),
            sa.ForeignKeyConstraint(["order_id"], ["order.id"]),
            sa.ForeignKeyConstraint(["user_id"], ["user.id"]),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index(
            op.f("ix_return_request_order_id"),
            "return_request",
            ["order_id"],
            unique=True,
        )
        op.create_index(
            op.f("ix_return_request_user_id"),
            "return_request",
            ["user_id"],
            unique=False,
        )


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    tables = set(inspector.get_table_names())

    if "return_request" in tables:
        op.drop_index(op.f("ix_return_request_user_id"), table_name="return_request")
        op.drop_index(op.f("ix_return_request_order_id"), table_name="return_request")
        op.drop_table("return_request")
    if "user_address" in tables:
        op.drop_index(op.f("ix_user_address_user_id"), table_name="user_address")
        op.drop_table("user_address")
