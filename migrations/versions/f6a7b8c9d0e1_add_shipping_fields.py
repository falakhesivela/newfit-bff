"""add shipping fields to product and order (Bob Go integration)

Revision ID: f6a7b8c9d0e1
Revises: e5f6a7b8c9d0
Create Date: 2026-07-02 09:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "f6a7b8c9d0e1"
down_revision: Union[str, Sequence[str], None] = "e5f6a7b8c9d0"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _add_column(inspector, table: str, column: sa.Column) -> None:
    existing = {c["name"] for c in inspector.get_columns(table)}
    if column.name not in existing:
        op.add_column(table, column)


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)

    # Product parcel data
    for col in (
        sa.Column("weight_grams", sa.Integer(), nullable=True),
        sa.Column("length_cm", sa.Integer(), nullable=True),
        sa.Column("width_cm", sa.Integer(), nullable=True),
        sa.Column("height_cm", sa.Integer(), nullable=True),
    ):
        _add_column(inspector, "product", col)

    # Order shipping / Bob Go data
    for col in (
        sa.Column(
            "shipping_cents",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("0"),
        ),
        sa.Column("shipping_service_code", sa.String(length=100), nullable=True),
        sa.Column("shipping_service_name", sa.String(length=255), nullable=True),
        sa.Column("shipping_provider", sa.String(length=100), nullable=True),
        sa.Column("bobgo_shipment_id", sa.String(length=255), nullable=True),
        sa.Column("tracking_reference", sa.String(length=255), nullable=True),
        sa.Column("tracking_url", sa.String(length=1024), nullable=True),
        sa.Column("shipment_status", sa.String(length=64), nullable=True),
    ):
        _add_column(inspector, "order", col)

    order_indexes = {ix["name"] for ix in inspector.get_indexes("order")}
    if "ix_order_bobgo_shipment_id" not in order_indexes:
        op.create_index(
            op.f("ix_order_bobgo_shipment_id"),
            "order",
            ["bobgo_shipment_id"],
            unique=False,
        )
    if "ix_order_tracking_reference" not in order_indexes:
        op.create_index(
            op.f("ix_order_tracking_reference"),
            "order",
            ["tracking_reference"],
            unique=False,
        )


def downgrade() -> None:
    op.drop_index(op.f("ix_order_tracking_reference"), table_name="order")
    op.drop_index(op.f("ix_order_bobgo_shipment_id"), table_name="order")
    for name in (
        "shipment_status",
        "tracking_url",
        "tracking_reference",
        "bobgo_shipment_id",
        "shipping_provider",
        "shipping_service_name",
        "shipping_service_code",
        "shipping_cents",
    ):
        op.drop_column("order", name)
    for name in ("height_cm", "width_cm", "length_cm", "weight_grams"):
        op.drop_column("product", name)
