import re
from datetime import datetime, timezone
from enum import Enum
from typing import Optional

from pydantic import field_validator, model_validator
from sqlmodel import Field, SQLModel

_CODE_PATTERN = re.compile(r"^[A-Z0-9][A-Z0-9_-]{1,39}$")


class DiscountType(str, Enum):
    percent = "percent"
    fixed = "fixed"


def _normalize_code(value: str) -> str:
    code = value.strip().upper()
    if not _CODE_PATTERN.match(code):
        raise ValueError(
            "Codes are 2-40 characters: letters, numbers, hyphens, underscores."
        )
    return code


class DiscountCodeBase(SQLModel):
    code: str = Field(unique=True, index=True, max_length=40)
    description: Optional[str] = Field(default=None, max_length=255)
    # Stored as a plain string ("percent" | "fixed") like Order.status.
    discount_type: str = Field(default=DiscountType.percent.value, max_length=16)
    # percent: 1-100; fixed: amount in cents.
    value: int = Field(gt=0)
    min_subtotal_cents: int = Field(default=0, ge=0)
    max_uses: Optional[int] = Field(default=None, ge=1)
    starts_at: Optional[datetime] = Field(default=None)
    ends_at: Optional[datetime] = Field(default=None)
    is_active: bool = Field(default=True)

    @field_validator("code")
    @classmethod
    def validate_code(cls, value: str) -> str:
        return _normalize_code(value)

    @field_validator("discount_type")
    @classmethod
    def validate_discount_type(cls, value: str) -> str:
        if value not in (DiscountType.percent.value, DiscountType.fixed.value):
            raise ValueError("discount_type must be 'percent' or 'fixed'")
        return value

    @model_validator(mode="after")
    def validate_value_range(self):
        if self.discount_type == DiscountType.percent.value and self.value > 100:
            raise ValueError("Percentage discounts cannot exceed 100")
        return self


class DiscountCode(DiscountCodeBase, table=True):
    __tablename__ = "discount_code"

    id: Optional[int] = Field(default=None, primary_key=True)
    times_used: int = Field(default=0, ge=0)
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc),
    )
    updated_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc),
    )


class DiscountCodeCreate(DiscountCodeBase):
    pass


class DiscountCodePublic(DiscountCodeBase):
    id: int
    times_used: int
    created_at: datetime
    updated_at: datetime


class DiscountCodeUpdate(SQLModel):
    code: Optional[str] = Field(default=None, max_length=40)
    description: Optional[str] = Field(default=None, max_length=255)
    discount_type: Optional[str] = Field(default=None, max_length=16)
    value: Optional[int] = Field(default=None, gt=0)
    min_subtotal_cents: Optional[int] = Field(default=None, ge=0)
    max_uses: Optional[int] = Field(default=None, ge=1)
    starts_at: Optional[datetime] = None
    ends_at: Optional[datetime] = None
    is_active: Optional[bool] = None

    @field_validator("code")
    @classmethod
    def validate_code(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        return _normalize_code(value)

    @field_validator("discount_type")
    @classmethod
    def validate_discount_type(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        if value not in (DiscountType.percent.value, DiscountType.fixed.value):
            raise ValueError("discount_type must be 'percent' or 'fixed'")
        return value


class DiscountValidateRequest(SQLModel):
    code: str = Field(max_length=40)
    subtotal_cents: int = Field(ge=0)


class DiscountValidateResponse(SQLModel):
    code: str
    description: Optional[str] = None
    discount_type: str
    value: int
    discount_cents: int
