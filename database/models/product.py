import re
from datetime import datetime, timezone
from enum import Enum
from typing import TYPE_CHECKING, Optional

from pydantic import field_validator
from sqlalchemy import JSON, Column
from sqlmodel import Field, Relationship, SQLModel

_HEX_COLOR = re.compile(r"^#(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{6})$")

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
    # When set and lower than price_cents, this is the charged/display sale price.
    sale_price_cents: Optional[int] = Field(default=None, ge=0)
    currency: str = Field(default="ZAR", min_length=3, max_length=3)
    stock: int = Field(default=0, ge=0)
    # Per size/color quantities keyed as "SIZE|color" (color may be empty).
    # When empty, ``stock`` is the sole inventory source (legacy / single-SKU).
    variant_stock: dict[str, int] = Field(
        default_factory=dict,
        sa_column=Column(JSON),
    )
    is_active: bool = Field(default=True)
    category_id: Optional[int] = Field(default=None, foreign_key="category.id")
    colors: list[str] = Field(default_factory=list, sa_column=Column(JSON))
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

    @field_validator("colors")
    @classmethod
    def validate_colors(cls, values: list[str]) -> list[str]:
        normalized: list[str] = []
        for value in values:
            if not _HEX_COLOR.match(value):
                raise ValueError(
                    f"Invalid color '{value}'. Use hex format like #C4A484."
                )
            if len(value) == 4:
                normalized.append(
                    f"#{value[1] * 2}{value[2] * 2}{value[3] * 2}".lower()
                )
            else:
                normalized.append(value.lower())
        return normalized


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
    sale_price_cents: Optional[int] = None
    effective_price_cents: int
    is_on_sale: bool = False
    currency: str
    category: Optional[str] = None
    colors: list[str] = Field(default_factory=list)
    badge: Optional[str] = None
    description: Optional[str] = None
    details: list[str] = Field(default_factory=list)
    materials: Optional[str] = None
    sizes: list[str] = Field(default_factory=list)
    image: Optional[str] = None
    images: list[ProductImagePublic] = Field(default_factory=list)
    stock: int
    variant_stock: dict[str, int] = Field(default_factory=dict)
    is_active: bool


class ShopProductListResponse(SQLModel):
    items: list[ShopProductPublic] = Field(default_factory=list)
    total: int = 0
    limit: Optional[int] = None
    offset: int = 0


class ProductUpdate(SQLModel):
    name: Optional[str] = Field(default=None, max_length=255)
    slug: Optional[str] = Field(default=None, max_length=255)
    description: Optional[str] = None
    price_cents: Optional[int] = Field(default=None, ge=0)
    sale_price_cents: Optional[int] = Field(default=None, ge=0)
    currency: Optional[str] = Field(default=None, min_length=3, max_length=3)
    stock: Optional[int] = Field(default=None, ge=0)
    variant_stock: Optional[dict[str, int]] = None
    is_active: Optional[bool] = None
    category_id: Optional[int] = None
    colors: Optional[list[str]] = None
    badge: Optional[str] = Field(default=None, max_length=32)
    materials: Optional[str] = Field(default=None, max_length=500)
    details: Optional[list[str]] = None
    sizes: Optional[list[str]] = None
    weight_grams: Optional[int] = Field(default=None, ge=0)
    length_cm: Optional[int] = Field(default=None, ge=0)
    width_cm: Optional[int] = Field(default=None, ge=0)
    height_cm: Optional[int] = Field(default=None, ge=0)
    images: Optional[list[ProductImageCreate]] = None

    @field_validator("colors")
    @classmethod
    def validate_colors(cls, values: Optional[list[str]]) -> Optional[list[str]]:
        if values is None:
            return None
        return ProductBase.validate_colors(values)
