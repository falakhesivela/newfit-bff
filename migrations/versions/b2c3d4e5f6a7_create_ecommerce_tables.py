"""create ecommerce tables (category, cart_item, order, order_item)

Revision ID: b2c3d4e5f6a7
Revises: a1b2c3d4e5f6
Create Date: 2026-06-13 18:20:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "b2c3d4e5f6a7"
down_revision: Union[str, Sequence[str], None] = "a1b2c3d4e5f6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    tables = set(inspector.get_table_names())

    if "category" not in tables:
        op.create_table(
            "category",
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("name", sa.String(length=255), nullable=False),
            sa.Column("slug", sa.String(length=255), nullable=False),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index(
            op.f("ix_category_name"), "category", ["name"], unique=False
        )
        op.create_index(
            op.f("ix_category_slug"), "category", ["slug"], unique=True
        )

    if "product" in tables:
        product_columns = {
            column["name"] for column in inspector.get_columns("product")
        }
        if "category_id" not in product_columns:
            op.add_column(
                "product",
                sa.Column("category_id", sa.Integer(), nullable=True),
            )
            op.create_foreign_key(
                "fk_product_category_id",
                "product",
                "category",
                ["category_id"],
                ["id"],
            )

    if "cart_item" not in tables:
        op.create_table(
            "cart_item",
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("user_id", sa.Integer(), nullable=False),
            sa.Column("product_id", sa.Integer(), nullable=False),
            sa.Column("quantity", sa.Integer(), nullable=False),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.ForeignKeyConstraint(["user_id"], ["user.id"]),
            sa.ForeignKeyConstraint(["product_id"], ["product.id"]),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint(
                "user_id", "product_id", name="uq_cart_item_user_product"
            ),
        )
        op.create_index(
            op.f("ix_cart_item_user_id"), "cart_item", ["user_id"], unique=False
        )

    if "order" not in tables:
        op.create_table(
            "order",
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("user_id", sa.Integer(), nullable=False),
            sa.Column("status", sa.String(length=32), nullable=False),
            sa.Column("total_cents", sa.Integer(), nullable=False),
            sa.Column("currency", sa.String(length=3), nullable=False),
            sa.Column(
                "stripe_payment_intent_id",
                sa.String(length=255),
                nullable=True,
            ),
            sa.Column("shipping_address", sa.JSON(), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("updated_at", sa.DateTime(), nullable=False),
            sa.ForeignKeyConstraint(["user_id"], ["user.id"]),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index(
            op.f("ix_order_user_id"), "order", ["user_id"], unique=False
        )
        op.create_index(
            op.f("ix_order_stripe_payment_intent_id"),
            "order",
            ["stripe_payment_intent_id"],
            unique=False,
        )

    if "order_item" not in tables:
        op.create_table(
            "order_item",
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("order_id", sa.Integer(), nullable=False),
            sa.Column("product_id", sa.Integer(), nullable=True),
            sa.Column("product_name", sa.String(length=255), nullable=False),
            sa.Column("unit_price_cents", sa.Integer(), nullable=False),
            sa.Column("quantity", sa.Integer(), nullable=False),
            sa.ForeignKeyConstraint(["order_id"], ["order.id"]),
            sa.ForeignKeyConstraint(["product_id"], ["product.id"]),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index(
            op.f("ix_order_item_order_id"),
            "order_item",
            ["order_id"],
            unique=False,
        )


def downgrade() -> None:
    op.drop_index(op.f("ix_order_item_order_id"), table_name="order_item")
    op.drop_table("order_item")

    op.drop_index(op.f("ix_order_stripe_payment_intent_id"), table_name="order")
    op.drop_index(op.f("ix_order_user_id"), table_name="order")
    op.drop_table("order")

    op.drop_index(op.f("ix_cart_item_user_id"), table_name="cart_item")
    op.drop_table("cart_item")

    op.drop_constraint("fk_product_category_id", "product", type_="foreignkey")
    op.drop_column("product", "category_id")

    op.drop_index(op.f("ix_category_slug"), table_name="category")
    op.drop_index(op.f("ix_category_name"), table_name="category")
    op.drop_table("category")
