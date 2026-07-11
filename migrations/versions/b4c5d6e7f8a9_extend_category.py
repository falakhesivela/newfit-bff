"""add description, image_url, sort_order to category

Revision ID: b4c5d6e7f8a9
Revises: a3b4c5d6e7f8
Create Date: 2026-07-11 00:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "b4c5d6e7f8a9"
down_revision: Union[str, Sequence[str], None] = "a3b4c5d6e7f8"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if "category" not in set(inspector.get_table_names()):
        return
    columns = {col["name"] for col in inspector.get_columns("category")}

    if "description" not in columns:
        op.add_column(
            "category",
            sa.Column("description", sa.String(length=500), nullable=True),
        )
    if "image_url" not in columns:
        op.add_column(
            "category",
            sa.Column("image_url", sa.String(length=1000), nullable=True),
        )
    if "sort_order" not in columns:
        op.add_column(
            "category",
            sa.Column(
                "sort_order", sa.Integer(), nullable=False, server_default="0"
            ),
        )


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if "category" not in set(inspector.get_table_names()):
        return
    columns = {col["name"] for col in inspector.get_columns("category")}
    for column in ("sort_order", "image_url", "description"):
        if column in columns:
            op.drop_column("category", column)
