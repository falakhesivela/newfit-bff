"""add product variant_stock for per size/color inventory

Revision ID: d0e1f2a3b4c5
Revises: c9d0e1f2a3b4
Create Date: 2026-07-10 15:15:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "d0e1f2a3b4c5"
down_revision: Union[str, Sequence[str], None] = "c9d0e1f2a3b4"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    tables = set(inspector.get_table_names())

    if "product" not in tables:
        return

    product_columns = {
        column["name"] for column in inspector.get_columns("product")
    }
    if "variant_stock" not in product_columns:
        op.add_column(
            "product",
            sa.Column(
                "variant_stock",
                sa.JSON(),
                nullable=False,
                server_default="{}",
            ),
        )


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    tables = set(inspector.get_table_names())

    if "product" not in tables:
        return

    product_columns = {
        column["name"] for column in inspector.get_columns("product")
    }
    if "variant_stock" in product_columns:
        op.drop_column("product", "variant_stock")
