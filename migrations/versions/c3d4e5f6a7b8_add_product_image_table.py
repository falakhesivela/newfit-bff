"""add product_image table and migrate image_url

Revision ID: c3d4e5f6a7b8
Revises: b2c3d4e5f6a7
Create Date: 2026-06-13 19:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "c3d4e5f6a7b8"
down_revision: Union[str, Sequence[str], None] = "b2c3d4e5f6a7"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    tables = set(inspector.get_table_names())

    if "product_image" not in tables:
        op.create_table(
            "product_image",
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("product_id", sa.Integer(), nullable=False),
            sa.Column("url", sa.String(length=2048), nullable=False),
            sa.Column("alt_text", sa.String(length=255), nullable=True),
            sa.Column(
                "sort_order",
                sa.Integer(),
                nullable=False,
                server_default=sa.text("0"),
            ),
            sa.Column(
                "is_primary",
                sa.Boolean(),
                nullable=False,
                server_default=sa.text("false"),
            ),
            sa.ForeignKeyConstraint(["product_id"], ["product.id"]),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index(
            op.f("ix_product_image_product_id"),
            "product_image",
            ["product_id"],
            unique=False,
        )

    if "product" in tables:
        product_columns = {
            column["name"] for column in inspector.get_columns("product")
        }
        if "image_url" in product_columns:
            op.execute(
                """
                INSERT INTO product_image (product_id, url, alt_text, sort_order, is_primary)
                SELECT id, image_url, NULL, 0, true
                FROM product
                WHERE image_url IS NOT NULL AND image_url != ''
                """
            )
            op.drop_column("product", "image_url")


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    tables = set(inspector.get_table_names())

    if "product" in tables:
        product_columns = {
            column["name"] for column in inspector.get_columns("product")
        }
        if "image_url" not in product_columns:
            op.add_column(
                "product",
                sa.Column("image_url", sa.String(length=2048), nullable=True),
            )
            op.execute(
                """
                UPDATE product p
                SET image_url = pi.url
                FROM product_image pi
                WHERE pi.product_id = p.id AND pi.is_primary = true
                """
            )

    if "product_image" in tables:
        op.drop_index(
            op.f("ix_product_image_product_id"), table_name="product_image"
        )
        op.drop_table("product_image")
