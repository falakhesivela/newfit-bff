from datetime import datetime, timezone
from typing import TYPE_CHECKING, Optional

from sqlmodel import Field, Relationship, SQLModel, UniqueConstraint

from database.models.product import ShopProductPublic

if TYPE_CHECKING:
    from database.models.product import Product
    from database.models.user import User


class CartItemBase(SQLModel):
    product_id: int = Field(foreign_key="product.id")
    size: str = Field(default="One Size", max_length=32)
    color: str = Field(default="", max_length=32)
    quantity: int = Field(default=1, ge=1)


class CartItem(CartItemBase, table=True):
    __tablename__ = "cart_item"
    __table_args__ = (
        UniqueConstraint(
            "user_id",
            "product_id",
            "size",
            "color",
            name="uq_cart_item_user_product_size_color",
        ),
    )

    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="user.id", index=True)
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc),
    )
    user: "User" = Relationship(back_populates="cart_items")
    product: "Product" = Relationship()


class CartItemCreate(SQLModel):
    product_id: int
    size: str = Field(default="One Size", max_length=32)
    color: str = Field(default="", max_length=32)
    quantity: int = Field(default=1, ge=1)


class CartItemUpdate(SQLModel):
    quantity: int = Field(ge=1)


class CartItemPublic(CartItemBase):
    id: int
    product: Optional[ShopProductPublic] = None
