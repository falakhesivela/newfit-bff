"""add product colors and cart/order color selection

Revision ID: c9d0e1f2a3b4
Revises: b8c9d0e1f2a3
Create Date: 2026-07-10 14:00:00.000000

"""

import json
import re
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "c9d0e1f2a3b4"
down_revision: Union[str, Sequence[str], None] = "b8c9d0e1f2a3"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_HEX_COLOR = re.compile(r"^#(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{6})$")


def _normalize_hex(value: str) -> str:
    if len(value) == 4:
        return f"#{value[1] * 2}{value[2] * 2}{value[3] * 2}".lower()
    return value.lower()


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    tables = set(inspector.get_table_names())

    if "product" in tables:
        product_columns = {
            column["name"] for column in inspector.get_columns("product")
        }
        if "colors" not in product_columns:
            op.add_column(
                "product",
                sa.Column("colors", sa.JSON(), nullable=False, server_default="[]"),
            )

        if "color" in product_columns:
            rows = bind.execute(
                sa.text("SELECT id, color FROM product WHERE color IS NOT NULL")
            ).fetchall()
            for row in rows:
                raw_color = row.color
                if not raw_color or not _HEX_COLOR.match(raw_color):
                    continue
                colors = json.dumps([_normalize_hex(raw_color)])
                bind.execute(
                    sa.text("UPDATE product SET colors = :colors WHERE id = :id"),
                    {"colors": colors, "id": row.id},
                )
            op.drop_column("product", "color")

    if "cart_item" in tables:
        cart_columns = {
            column["name"] for column in inspector.get_columns("cart_item")
        }
        if "color" not in cart_columns:
            op.add_column(
                "cart_item",
                sa.Column(
                    "color",
                    sa.String(length=32),
                    nullable=False,
                    server_default="",
                ),
            )

        constraints = {
            constraint["name"]
            for constraint in inspector.get_unique_constraints("cart_item")
        }
        if "uq_cart_item_user_product_size" in constraints:
            op.drop_constraint(
                "uq_cart_item_user_product_size", "cart_item", type_="unique"
            )
        if "uq_cart_item_user_product_size_color" not in constraints:
            op.create_unique_constraint(
                "uq_cart_item_user_product_size_color",
                "cart_item",
                ["user_id", "product_id", "size", "color"],
            )

    if "order_item" in tables:
        order_item_columns = {
            column["name"] for column in inspector.get_columns("order_item")
        }
        if "color" not in order_item_columns:
            op.add_column(
                "order_item",
                sa.Column("color", sa.String(length=32), nullable=True),
            )


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    tables = set(inspector.get_table_names())

    if "order_item" in tables:
        order_item_columns = {
            column["name"] for column in inspector.get_columns("order_item")
        }
        if "color" in order_item_columns:
            op.drop_column("order_item", "color")

    if "cart_item" in tables:
        constraints = {
            constraint["name"]
            for constraint in inspector.get_unique_constraints("cart_item")
        }
        if "uq_cart_item_user_product_size_color" in constraints:
            op.drop_constraint(
                "uq_cart_item_user_product_size_color", "cart_item", type_="unique"
            )
        if "uq_cart_item_user_product_size" not in constraints:
            op.create_unique_constraint(
                "uq_cart_item_user_product_size",
                "cart_item",
                ["user_id", "product_id", "size"],
            )
        cart_columns = {
            column["name"] for column in inspector.get_columns("cart_item")
        }
        if "color" in cart_columns:
            op.drop_column("cart_item", "color")

    if "product" in tables:
        product_columns = {
            column["name"] for column in inspector.get_columns("product")
        }
        if "color" not in product_columns:
            op.add_column(
                "product",
                sa.Column("color", sa.String(length=100), nullable=True),
            )
        if "colors" in product_columns:
            rows = bind.execute(
                sa.text("SELECT id, colors FROM product WHERE colors IS NOT NULL")
            ).fetchall()
            for row in rows:
                colors = row.colors or []
                if isinstance(colors, list) and colors:
                    bind.execute(
                        sa.text("UPDATE product SET color = :color WHERE id = :id"),
                        {"color": colors[0], "id": row.id},
                    )
            op.drop_column("product", "colors")
