"""add review, newsletter_subscriber, and stock_alert tables

Revision ID: a3b4c5d6e7f8
Revises: f2a3b4c5d6e7
Create Date: 2026-07-11 00:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "a3b4c5d6e7f8"
down_revision: Union[str, Sequence[str], None] = "f2a3b4c5d6e7"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    tables = set(inspector.get_table_names())

    if "review" not in tables:
        op.create_table(
            "review",
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("product_id", sa.Integer(), nullable=False),
            sa.Column("user_id", sa.Integer(), nullable=False),
            sa.Column("rating", sa.Integer(), nullable=False),
            sa.Column("title", sa.String(length=120), nullable=True),
            sa.Column("body", sa.Text(), nullable=False),
            sa.Column("is_approved", sa.Boolean(), nullable=False),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.ForeignKeyConstraint(["product_id"], ["product.id"]),
            sa.ForeignKeyConstraint(["user_id"], ["user.id"]),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint(
                "product_id", "user_id", name="uq_review_product_user"
            ),
        )
        op.create_index(
            op.f("ix_review_product_id"), "review", ["product_id"], unique=False
        )
        op.create_index(
            op.f("ix_review_user_id"), "review", ["user_id"], unique=False
        )

    if "newsletter_subscriber" not in tables:
        op.create_table(
            "newsletter_subscriber",
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("email", sa.String(length=255), nullable=False),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("email"),
        )
        op.create_index(
            op.f("ix_newsletter_subscriber_email"),
            "newsletter_subscriber",
            ["email"],
            unique=True,
        )

    if "stock_alert" not in tables:
        op.create_table(
            "stock_alert",
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("email", sa.String(length=255), nullable=False),
            sa.Column("product_id", sa.Integer(), nullable=False),
            sa.Column("size", sa.String(length=32), nullable=True),
            sa.Column("color", sa.String(length=32), nullable=True),
            sa.Column("notified", sa.Boolean(), nullable=False),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.ForeignKeyConstraint(["product_id"], ["product.id"]),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint(
                "email", "product_id", "size", "color", name="uq_stock_alert"
            ),
        )
        op.create_index(
            op.f("ix_stock_alert_email"), "stock_alert", ["email"], unique=False
        )
        op.create_index(
            op.f("ix_stock_alert_product_id"),
            "stock_alert",
            ["product_id"],
            unique=False,
        )


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    tables = set(inspector.get_table_names())

    if "stock_alert" in tables:
        op.drop_index(op.f("ix_stock_alert_product_id"), table_name="stock_alert")
        op.drop_index(op.f("ix_stock_alert_email"), table_name="stock_alert")
        op.drop_table("stock_alert")
    if "newsletter_subscriber" in tables:
        op.drop_index(
            op.f("ix_newsletter_subscriber_email"),
            table_name="newsletter_subscriber",
        )
        op.drop_table("newsletter_subscriber")
    if "review" in tables:
        op.drop_index(op.f("ix_review_user_id"), table_name="review")
        op.drop_index(op.f("ix_review_product_id"), table_name="review")
        op.drop_table("review")
