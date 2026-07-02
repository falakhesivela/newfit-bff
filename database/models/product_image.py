from typing import TYPE_CHECKING, Optional

from sqlmodel import Field, Relationship, SQLModel

if TYPE_CHECKING:
    from database.models.product import Product


class ProductImageBase(SQLModel):
    url: str = Field(max_length=2048)
    alt_text: Optional[str] = Field(default=None, max_length=255)
    sort_order: int = Field(default=0, ge=0)
    is_primary: bool = Field(default=False)


class ProductImage(ProductImageBase, table=True):
    __tablename__ = "product_image"

    id: Optional[int] = Field(default=None, primary_key=True)
    product_id: int = Field(foreign_key="product.id", index=True)
    product: "Product" = Relationship(back_populates="images")


class ProductImageCreate(ProductImageBase):
    pass


class ProductImagePublic(ProductImageBase):
    id: int


class ProductImageUpdate(SQLModel):
    url: Optional[str] = Field(default=None, max_length=2048)
    alt_text: Optional[str] = Field(default=None, max_length=255)
    sort_order: Optional[int] = Field(default=None, ge=0)
    is_primary: Optional[bool] = None
