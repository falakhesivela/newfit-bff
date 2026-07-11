from datetime import datetime, timezone
from typing import Optional

from sqlmodel import Field, SQLModel


class UserAddressBase(SQLModel):
    """A saved delivery address. Field names mirror ShippingAddress (and the
    order's shipping_address JSON) so a saved address can be dropped straight
    into checkout."""

    label: Optional[str] = Field(default=None, max_length=40)
    full_name: Optional[str] = Field(default=None, max_length=255)
    phone: Optional[str] = Field(default=None, max_length=40)
    address1: str = Field(max_length=255)
    address2: Optional[str] = Field(default=None, max_length=255)
    suburb: Optional[str] = Field(default=None, max_length=120)
    city: str = Field(max_length=120)
    province: Optional[str] = Field(default=None, max_length=120)
    postal_code: str = Field(max_length=10)
    country: str = Field(default="ZA", min_length=2, max_length=2)


class UserAddress(UserAddressBase, table=True):
    __tablename__ = "user_address"

    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="user.id", index=True)
    is_default: bool = Field(default=False)
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc),
    )


class UserAddressCreate(UserAddressBase):
    is_default: bool = False


class UserAddressUpdate(SQLModel):
    label: Optional[str] = Field(default=None, max_length=40)
    full_name: Optional[str] = Field(default=None, max_length=255)
    phone: Optional[str] = Field(default=None, max_length=40)
    address1: Optional[str] = Field(default=None, max_length=255)
    address2: Optional[str] = Field(default=None, max_length=255)
    suburb: Optional[str] = Field(default=None, max_length=120)
    city: Optional[str] = Field(default=None, max_length=120)
    province: Optional[str] = Field(default=None, max_length=120)
    postal_code: Optional[str] = Field(default=None, max_length=10)
    country: Optional[str] = Field(default=None, min_length=2, max_length=2)
    is_default: Optional[bool] = None


class UserAddressPublic(UserAddressBase):
    id: int
    is_default: bool
