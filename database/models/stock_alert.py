from datetime import datetime, timezone
from typing import Optional

from pydantic import field_validator
from sqlmodel import Field, SQLModel, UniqueConstraint


class StockAlert(SQLModel, table=True):
    """A shopper's request to be emailed when a product (optionally a specific
    size/color variant) comes back in stock."""

    __tablename__ = "stock_alert"
    __table_args__ = (
        UniqueConstraint(
            "email", "product_id", "size", "color", name="uq_stock_alert"
        ),
    )

    id: Optional[int] = Field(default=None, primary_key=True)
    email: str = Field(index=True, max_length=255)
    product_id: int = Field(foreign_key="product.id", index=True)
    size: Optional[str] = Field(default=None, max_length=32)
    color: Optional[str] = Field(default=None, max_length=32)
    notified: bool = Field(default=False)
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc),
    )


class StockAlertCreate(SQLModel):
    email: str = Field(max_length=255)
    size: Optional[str] = Field(default=None, max_length=32)
    color: Optional[str] = Field(default=None, max_length=32)

    @field_validator("email")
    @classmethod
    def validate_email(cls, value: str) -> str:
        email = value.strip().lower()
        if "@" not in email or "." not in email.split("@")[-1]:
            raise ValueError("Enter a valid email address")
        return email
