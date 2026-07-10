from datetime import datetime, timezone
from enum import Enum
from typing import Optional

from sqlmodel import Field, SQLModel


class PromotionPlacement(str, Enum):
    announcement = "announcement"
    hero = "hero"
    sale_collection = "sale_collection"


class PromotionBase(SQLModel):
    name: str = Field(index=True, max_length=255)
    slug: str = Field(unique=True, index=True, max_length=255)
    placement: str = Field(max_length=32, index=True)
    title: str = Field(max_length=255)
    subtitle: Optional[str] = Field(default=None)
    cta_label: Optional[str] = Field(default=None, max_length=100)
    cta_href: Optional[str] = Field(default=None, max_length=500)
    image_url: Optional[str] = Field(default=None, max_length=1000)
    starts_at: Optional[datetime] = Field(default=None)
    ends_at: Optional[datetime] = Field(default=None)
    is_active: bool = Field(default=True)
    sort_order: int = Field(default=0)


class Promotion(PromotionBase, table=True):
    __tablename__ = "promotion"

    id: Optional[int] = Field(default=None, primary_key=True)
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc),
    )
    updated_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc),
    )


class PromotionCreate(PromotionBase):
    pass


class PromotionPublic(PromotionBase):
    id: int
    created_at: datetime
    updated_at: datetime


class PromotionUpdate(SQLModel):
    name: Optional[str] = Field(default=None, max_length=255)
    slug: Optional[str] = Field(default=None, max_length=255)
    placement: Optional[str] = Field(default=None, max_length=32)
    title: Optional[str] = Field(default=None, max_length=255)
    subtitle: Optional[str] = None
    cta_label: Optional[str] = Field(default=None, max_length=100)
    cta_href: Optional[str] = Field(default=None, max_length=500)
    image_url: Optional[str] = Field(default=None, max_length=1000)
    starts_at: Optional[datetime] = None
    ends_at: Optional[datetime] = None
    is_active: Optional[bool] = None
    sort_order: Optional[int] = None
