"""extend shop schema with product fields, cart size, paystack reference

Revision ID: e5f6a7b8c9d0
Revises: d4e5f6a7b8c9
Create Date: 2026-06-13 21:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "e5f6a7b8c9d0"
down_revision: Union[str, Sequence[str], None] = "d4e5f6a7b8c9"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    tables = set(inspector.get_table_names())

    if "product" in tables:
        product_columns = {
            column["name"] for column in inspector.get_columns("product")
        }
        if "color" not in product_columns:
            op.add_column(
                "product",
                sa.Column("color", sa.String(length=100), nullable=True),
            )
        if "badge" not in product_columns:
            op.add_column(
                "product",
                sa.Column("badge", sa.String(length=32), nullable=True),
            )
        if "materials" not in product_columns:
            op.add_column(
                "product",
                sa.Column("materials", sa.String(length=500), nullable=True),
            )
        if "details" not in product_columns:
            op.add_column(
                "product",
                sa.Column("details", sa.JSON(), nullable=False, server_default="[]"),
            )
        if "sizes" not in product_columns:
            op.add_column(
                "product",
                sa.Column(
                    "sizes",
                    sa.JSON(),
                    nullable=False,
                    server_default='["One Size"]',
                ),
            )

    if "cart_item" in tables:
        cart_columns = {
            column["name"] for column in inspector.get_columns("cart_item")
        }
        if "size" not in cart_columns:
            op.add_column(
                "cart_item",
                sa.Column(
                    "size",
                    sa.String(length=32),
                    nullable=False,
                    server_default="One Size",
                ),
            )

        constraints = {
            constraint["name"]
            for constraint in inspector.get_unique_constraints("cart_item")
        }
        if "uq_cart_item_user_product" in constraints:
            op.drop_constraint(
                "uq_cart_item_user_product", "cart_item", type_="unique"
            )
        if "uq_cart_item_user_product_size" not in constraints:
            op.create_unique_constraint(
                "uq_cart_item_user_product_size",
                "cart_item",
                ["user_id", "product_id", "size"],
            )

    if "order" in tables:
        order_columns = {
            column["name"] for column in inspector.get_columns("order")
        }
        if "stripe_payment_intent_id" in order_columns:
            op.drop_index(
                op.f("ix_order_stripe_payment_intent_id"), table_name="order"
            )
            op.alter_column(
                "order",
                "stripe_payment_intent_id",
                new_column_name="paystack_reference",
                existing_type=sa.String(length=255),
                existing_nullable=True,
            )
            op.create_index(
                op.f("ix_order_paystack_reference"),
                "order",
                ["paystack_reference"],
                unique=False,
            )
        elif "paystack_reference" not in order_columns:
            op.add_column(
                "order",
                sa.Column("paystack_reference", sa.String(length=255), nullable=True),
            )
            op.create_index(
                op.f("ix_order_paystack_reference"),
                "order",
                ["paystack_reference"],
                unique=False,
            )

    if "order_item" in tables:
        order_item_columns = {
            column["name"] for column in inspector.get_columns("order_item")
        }
        if "size" not in order_item_columns:
            op.add_column(
                "order_item",
                sa.Column(
                    "size",
                    sa.String(length=32),
                    nullable=False,
                    server_default="One Size",
                ),
            )


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    tables = set(inspector.get_table_names())

    if "order_item" in tables:
        order_item_columns = {
            column["name"] for column in inspector.get_columns("order_item")
        }
        if "size" in order_item_columns:
            op.drop_column("order_item", "size")

    if "order" in tables:
        order_columns = {
            column["name"] for column in inspector.get_columns("order")
        }
        if "paystack_reference" in order_columns:
            op.drop_index(op.f("ix_order_paystack_reference"), table_name="order")
            op.alter_column(
                "order",
                "paystack_reference",
                new_column_name="stripe_payment_intent_id",
                existing_type=sa.String(length=255),
                existing_nullable=True,
            )
            op.create_index(
                op.f("ix_order_stripe_payment_intent_id"),
                "order",
                ["stripe_payment_intent_id"],
                unique=False,
            )

    if "cart_item" in tables:
        constraints = {
            constraint["name"]
            for constraint in inspector.get_unique_constraints("cart_item")
        }
        if "uq_cart_item_user_product_size" in constraints:
            op.drop_constraint(
                "uq_cart_item_user_product_size", "cart_item", type_="unique"
            )
        if "uq_cart_item_user_product" not in constraints:
            op.create_unique_constraint(
                "uq_cart_item_user_product",
                "cart_item",
                ["user_id", "product_id"],
            )
        cart_columns = {
            column["name"] for column in inspector.get_columns("cart_item")
        }
        if "size" in cart_columns:
            op.drop_column("cart_item", "size")

    if "product" in tables:
        product_columns = {
            column["name"] for column in inspector.get_columns("product")
        }
        for column_name in ("sizes", "details", "materials", "badge", "color"):
            if column_name in product_columns:
                op.drop_column("product", column_name)
