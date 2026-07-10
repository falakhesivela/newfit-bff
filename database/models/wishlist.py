from datetime import datetime, timezone
from typing import TYPE_CHECKING, Optional

from sqlmodel import Field, Relationship, SQLModel, UniqueConstraint

from database.models.product import ShopProductPublic

if TYPE_CHECKING:
    from database.models.product import Product


class WishlistItem(SQLModel, table=True):
    __tablename__ = "wishlist_item"
    __table_args__ = (
        UniqueConstraint(
            "user_id",
            "product_id",
            name="uq_wishlist_item_user_product",
        ),
    )

    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="user.id", index=True)
    product_id: int = Field(foreign_key="product.id")
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc),
    )
    product: "Product" = Relationship()


class WishlistItemCreate(SQLModel):
    product_id: int


class WishlistItemPublic(SQLModel):
    id: int
    product_id: int
    product: Optional[ShopProductPublic] = None
