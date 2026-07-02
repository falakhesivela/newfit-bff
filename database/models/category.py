from typing import TYPE_CHECKING, Optional

from sqlmodel import Field, Relationship, SQLModel

if TYPE_CHECKING:
    from database.models.product import Product


class CategoryBase(SQLModel):
    name: str = Field(index=True, max_length=255)
    slug: str = Field(unique=True, index=True, max_length=255)


class Category(CategoryBase, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    products: list["Product"] = Relationship(back_populates="category")


class CategoryCreate(CategoryBase):
    pass


class CategoryPublic(CategoryBase):
    id: int


class CategoryUpdate(SQLModel):
    name: Optional[str] = Field(default=None, max_length=255)
    slug: Optional[str] = Field(default=None, max_length=255)
