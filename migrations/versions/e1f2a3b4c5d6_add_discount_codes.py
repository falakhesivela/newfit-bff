"""add discount_code table and order discount fields

Revision ID: e1f2a3b4c5d6
Revises: d0e1f2a3b4c5
Create Date: 2026-07-10 00:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "e1f2a3b4c5d6"
down_revision: Union[str, Sequence[str], None] = "d0e1f2a3b4c5"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    tables = set(inspector.get_table_names())

    if "discount_code" not in tables:
        op.create_table(
            "discount_code",
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("code", sa.String(length=40), nullable=False),
            sa.Column("description", sa.String(length=255), nullable=True),
            sa.Column("discount_type", sa.String(length=16), nullable=False),
            sa.Column("value", sa.Integer(), nullable=False),
            sa.Column("min_subtotal_cents", sa.Integer(), nullable=False),
            sa.Column("max_uses", sa.Integer(), nullable=True),
            sa.Column("starts_at", sa.DateTime(), nullable=True),
            sa.Column("ends_at", sa.DateTime(), nullable=True),
            sa.Column("is_active", sa.Boolean(), nullable=False),
            sa.Column("times_used", sa.Integer(), nullable=False),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("updated_at", sa.DateTime(), nullable=False),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("code"),
        )
        op.create_index(
            op.f("ix_discount_code_code"), "discount_code", ["code"], unique=True
        )

    if "order" in tables:
        columns = {col["name"] for col in inspector.get_columns("order")}
        if "discount_code" not in columns:
            op.add_column(
                "order",
                sa.Column("discount_code", sa.String(length=40), nullable=True),
            )
        if "discount_cents" not in columns:
            op.add_column(
                "order",
                sa.Column(
                    "discount_cents",
                    sa.Integer(),
                    nullable=False,
                    server_default="0",
                ),
            )


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    tables = set(inspector.get_table_names())

    if "order" in tables:
        columns = {col["name"] for col in inspector.get_columns("order")}
        if "discount_cents" in columns:
            op.drop_column("order", "discount_cents")
        if "discount_code" in columns:
            op.drop_column("order", "discount_code")

    if "discount_code" in tables:
        op.drop_index(op.f("ix_discount_code_code"), table_name="discount_code")
        op.drop_table("discount_code")
