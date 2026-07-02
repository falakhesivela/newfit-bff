from datetime import datetime, timezone
from enum import Enum
from typing import TYPE_CHECKING, Optional

from pydantic import field_validator
from sqlalchemy import JSON, Column
from sqlmodel import Field, Relationship, SQLModel

from database.models.product_image import ProductImageCreate, ProductImagePublic

if TYPE_CHECKING:
    from database.models.category import Category
    from database.models.product_image import ProductImage


class ProductBadge(str, Enum):
    new = "New"
    bestseller = "Bestseller"
    limited = "Limited"


class ProductBase(SQLModel):
    name: str = Field(index=True, max_length=255)
    slug: str = Field(unique=True, index=True, max_length=255)
    description: Optional[str] = Field(default=None)
    price_cents: int = Field(ge=0)
    currency: str = Field(default="ZAR", min_length=3, max_length=3)
    stock: int = Field(default=0, ge=0)
    is_active: bool = Field(default=True)
    category_id: Optional[int] = Field(default=None, foreign_key="category.id")
    color: Optional[str] = Field(default=None, max_length=100)
    badge: Optional[str] = Field(default=None, max_length=32)
    materials: Optional[str] = Field(default=None, max_length=500)
    details: list[str] = Field(default_factory=list, sa_column=Column(JSON))
    sizes: list[str] = Field(
        default_factory=lambda: ["One Size"],
        sa_column=Column(JSON),
    )
    # Shipping parcel data (used for Bob Go rates/shipments). Optional: when
    # unset, the Bob Go service falls back to a configured default parcel.
    weight_grams: Optional[int] = Field(default=None, ge=0)
    length_cm: Optional[int] = Field(default=None, ge=0)
    width_cm: Optional[int] = Field(default=None, ge=0)
    height_cm: Optional[int] = Field(default=None, ge=0)

    @field_validator("currency")
    @classmethod
    def normalize_currency(cls, value: str) -> str:
        return value.upper()


class Product(ProductBase, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc),
    )
    updated_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc),
    )
    category: Optional["Category"] = Relationship(back_populates="products")
    images: list["ProductImage"] = Relationship(
        back_populates="product",
        sa_relationship_kwargs={
            "cascade": "all, delete-orphan",
            "order_by": "ProductImage.sort_order",
        },
    )


class ProductCreate(ProductBase):
    images: list[ProductImageCreate] = Field(default_factory=list)


class ProductPublic(ProductBase):
    id: int
    created_at: datetime
    updated_at: datetime
    images: list[ProductImagePublic] = Field(default_factory=list)


class ShopProductPublic(SQLModel):
    id: int
    slug: str
    name: str
    price_cents: int
    currency: str
    category: Optional[str] = None
    color: Optional[str] = None
    badge: Optional[str] = None
    description: Optional[str] = None
    details: list[str] = Field(default_factory=list)
    materials: Optional[str] = None
    sizes: list[str] = Field(default_factory=list)
    image: Optional[str] = None
    images: list[ProductImagePublic] = Field(default_factory=list)
    stock: int
    is_active: bool


class ProductUpdate(SQLModel):
    name: Optional[str] = Field(default=None, max_length=255)
    slug: Optional[str] = Field(default=None, max_length=255)
    description: Optional[str] = None
    price_cents: Optional[int] = Field(default=None, ge=0)
    currency: Optional[str] = Field(default=None, min_length=3, max_length=3)
    stock: Optional[int] = Field(default=None, ge=0)
    is_active: Optional[bool] = None
    category_id: Optional[int] = None
    color: Optional[str] = Field(default=None, max_length=100)
    badge: Optional[str] = Field(default=None, max_length=32)
    materials: Optional[str] = Field(default=None, max_length=500)
    details: Optional[list[str]] = None
    sizes: Optional[list[str]] = None
    weight_grams: Optional[int] = Field(default=None, ge=0)
    length_cm: Optional[int] = Field(default=None, ge=0)
    width_cm: Optional[int] = Field(default=None, ge=0)
    height_cm: Optional[int] = Field(default=None, ge=0)
    images: Optional[list[ProductImageCreate]] = None
