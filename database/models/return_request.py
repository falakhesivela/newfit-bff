from datetime import datetime, timezone
from enum import Enum
from typing import Optional

from sqlmodel import Field, SQLModel


class ReturnStatus(str, Enum):
    requested = "requested"
    approved = "approved"
    declined = "declined"
    # Items received back and the refund/exchange settled (handled manually).
    completed = "completed"


class ReturnRequest(SQLModel, table=True):
    __tablename__ = "return_request"

    id: Optional[int] = Field(default=None, primary_key=True)
    # One return request per order.
    order_id: int = Field(foreign_key="order.id", index=True, unique=True)
    user_id: int = Field(foreign_key="user.id", index=True)
    reason: str = Field(max_length=2000)
    status: str = Field(default=ReturnStatus.requested.value, max_length=32)
    admin_note: Optional[str] = Field(default=None, max_length=2000)
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc),
    )
    updated_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc),
    )


class ReturnRequestCreate(SQLModel):
    reason: str = Field(min_length=10, max_length=2000)


class ReturnRequestPublic(SQLModel):
    id: int
    order_id: int
    status: str
    reason: str
    admin_note: Optional[str] = None
    created_at: datetime
    updated_at: datetime


class AdminReturnRequestPublic(ReturnRequestPublic):
    user_email: str
    order_total_cents: int = 0
    currency: str = "ZAR"


class ReturnRequestUpdate(SQLModel):
    status: ReturnStatus
    admin_note: Optional[str] = Field(default=None, max_length=2000)


class AdminReturnListResponse(SQLModel):
    items: list[AdminReturnRequestPublic] = []
    total: int = 0
