from datetime import datetime, timezone
from typing import TYPE_CHECKING, Optional

from pydantic import field_validator
from sqlmodel import Field, Relationship, SQLModel

if TYPE_CHECKING:
    from database.models.cart import CartItem
    from database.models.order import Order
    from database.models.token import RefreshToken


class UserBase(SQLModel):
    email: str = Field(unique=True, index=True, max_length=255)
    full_name: Optional[str] = Field(default=None, max_length=255)
    is_admin: bool = Field(default=False)
    is_active: bool = Field(default=True)


class User(UserBase, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    hashed_password: str
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc),
    )
    refresh_tokens: list["RefreshToken"] = Relationship(back_populates="user")
    cart_items: list["CartItem"] = Relationship(back_populates="user")
    orders: list["Order"] = Relationship(back_populates="user")


class UserCreate(UserBase):
    password: str = Field(min_length=8, max_length=72)

    @field_validator("password")
    @classmethod
    def validate_password_bytes(cls, value: str) -> str:
        if len(value.encode("utf-8")) > 72:
            raise ValueError("Password cannot be longer than 72 bytes")
        return value


class UserPublic(UserBase):
    id: int
    created_at: datetime


class UserAdminUpdate(SQLModel):
    is_admin: Optional[bool] = None
    is_active: Optional[bool] = None


class UserProfileUpdate(SQLModel):
    full_name: Optional[str] = Field(default=None, max_length=255)


class PasswordChangeRequest(SQLModel):
    current_password: str
    new_password: str = Field(min_length=8, max_length=72)


class PasswordResetRequest(SQLModel):
    email: str = Field(max_length=255)


class PasswordResetConfirm(SQLModel):
    token: str = Field(max_length=255)
    new_password: str = Field(min_length=8, max_length=72)
