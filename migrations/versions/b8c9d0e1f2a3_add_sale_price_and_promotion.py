"""add sale_price_cents and promotion table

Revision ID: b8c9d0e1f2a3
Revises: a7b8c9d0e1f2
Create Date: 2026-07-10 11:30:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "b8c9d0e1f2a3"
down_revision: Union[str, Sequence[str], None] = "a7b8c9d0e1f2"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    tables = set(inspector.get_table_names())

    if "product" in tables:
        columns = {col["name"] for col in inspector.get_columns("product")}
        if "sale_price_cents" not in columns:
            op.add_column(
                "product",
                sa.Column("sale_price_cents", sa.Integer(), nullable=True),
            )

    if "promotion" not in tables:
        op.create_table(
            "promotion",
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("name", sa.String(length=255), nullable=False),
            sa.Column("slug", sa.String(length=255), nullable=False),
            sa.Column("placement", sa.String(length=32), nullable=False),
            sa.Column("title", sa.String(length=255), nullable=False),
            sa.Column("subtitle", sa.Text(), nullable=True),
            sa.Column("cta_label", sa.String(length=100), nullable=True),
            sa.Column("cta_href", sa.String(length=500), nullable=True),
            sa.Column("image_url", sa.String(length=1000), nullable=True),
            sa.Column("starts_at", sa.DateTime(), nullable=True),
            sa.Column("ends_at", sa.DateTime(), nullable=True),
            sa.Column("is_active", sa.Boolean(), nullable=False),
            sa.Column("sort_order", sa.Integer(), nullable=False),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("updated_at", sa.DateTime(), nullable=False),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("slug"),
        )
        op.create_index(
            op.f("ix_promotion_name"), "promotion", ["name"], unique=False
        )
        op.create_index(
            op.f("ix_promotion_slug"), "promotion", ["slug"], unique=True
        )
        op.create_index(
            op.f("ix_promotion_placement"),
            "promotion",
            ["placement"],
            unique=False,
        )


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    tables = set(inspector.get_table_names())

    if "promotion" in tables:
        op.drop_index(op.f("ix_promotion_placement"), table_name="promotion")
        op.drop_index(op.f("ix_promotion_slug"), table_name="promotion")
        op.drop_index(op.f("ix_promotion_name"), table_name="promotion")
        op.drop_table("promotion")

    if "product" in tables:
        columns = {col["name"] for col in inspector.get_columns("product")}
        if "sale_price_cents" in columns:
            op.drop_column("product", "sale_price_cents")
