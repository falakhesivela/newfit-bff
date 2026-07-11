from datetime import datetime, timezone
from enum import Enum
from typing import TYPE_CHECKING, Optional

from sqlalchemy import JSON, Column
from sqlmodel import Field, Relationship, SQLModel

if TYPE_CHECKING:
    from database.models.product import Product
    from database.models.user import User


class OrderStatus(str, Enum):
    pending = "pending"
    paid = "paid"
    shipped = "shipped"
    delivered = "delivered"
    cancelled = "cancelled"
    # Payment succeeded but stock sold out before fulfillment; the charge was
    # returned via Paystack. Set automatically, never by an admin.
    refunded = "refunded"


class OrderItemBase(SQLModel):
    product_id: Optional[int] = Field(default=None, foreign_key="product.id")
    product_name: str = Field(max_length=255)
    unit_price_cents: int = Field(ge=0)
    quantity: int = Field(ge=1)
    size: str = Field(default="One Size", max_length=32)
    color: Optional[str] = Field(default=None, max_length=32)


class OrderItem(OrderItemBase, table=True):
    __tablename__ = "order_item"

    id: Optional[int] = Field(default=None, primary_key=True)
    order_id: int = Field(foreign_key="order.id", index=True)
    order: "Order" = Relationship(back_populates="items")
    product: Optional["Product"] = Relationship()


class OrderItemPublic(OrderItemBase):
    id: int


class OrderBase(SQLModel):
    currency: str = Field(default="ZAR", min_length=3, max_length=3)
    shipping_address: Optional[dict] = Field(default=None, sa_column=Column(JSON))
    # Discount applied to the merchandise subtotal (never shipping).
    discount_code: Optional[str] = Field(default=None, max_length=40)
    discount_cents: int = Field(default=0, ge=0)
    # Shipping / Bob Go fields
    shipping_cents: int = Field(default=0, ge=0)
    shipping_service_code: Optional[str] = Field(default=None, max_length=100)
    shipping_service_name: Optional[str] = Field(default=None, max_length=255)
    shipping_provider: Optional[str] = Field(default=None, max_length=100)


class Order(OrderBase, table=True):
    __tablename__ = "order"

    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="user.id", index=True)
    status: str = Field(default=OrderStatus.pending.value, max_length=32)
    total_cents: int = Field(default=0, ge=0)
    paystack_reference: Optional[str] = Field(
        default=None, max_length=255, index=True
    )
    bobgo_shipment_id: Optional[str] = Field(default=None, max_length=255, index=True)
    tracking_reference: Optional[str] = Field(default=None, max_length=255, index=True)
    tracking_url: Optional[str] = Field(default=None, max_length=1024)
    shipment_status: Optional[str] = Field(default=None, max_length=64)
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc),
    )
    updated_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc),
    )

    user: "User" = Relationship(back_populates="orders")
    items: list["OrderItem"] = Relationship(
        back_populates="order",
        sa_relationship_kwargs={"cascade": "all, delete-orphan"},
    )


class OrderCreate(SQLModel):
    shipping_address: Optional[dict] = None
    # Unique rate id from GET /shipping/rates (provider:service_code).
    shipping_rate_id: Optional[str] = None
    discount_code: Optional[str] = Field(default=None, max_length=40)


class GuestCartItemInput(SQLModel):
    """A single line a guest wants to buy. Prices are never taken from the
    client — only product_id/size/quantity are trusted; the server looks up the
    price and stock from the product record."""

    product_id: int
    size: str = Field(default="One Size", max_length=32)
    color: Optional[str] = Field(default=None, max_length=32)
    quantity: int = Field(ge=1)


class GuestCheckoutCreate(SQLModel):
    """Checkout payload for a shopper who is not logged in. The order is
    attached to a passwordless 'shadow' user keyed by this email so that all
    existing user-scoped order/admin plumbing keeps working."""

    email: str = Field(max_length=255)
    full_name: Optional[str] = Field(default=None, max_length=255)
    shipping_address: Optional[dict] = None
    shipping_rate_id: Optional[str] = None
    discount_code: Optional[str] = Field(default=None, max_length=40)
    items: list[GuestCartItemInput] = Field(default_factory=list)


class OrderPublic(OrderBase):
    id: int
    status: str
    total_cents: int
    paystack_reference: Optional[str] = None
    tracking_reference: Optional[str] = None
    tracking_url: Optional[str] = None
    shipment_status: Optional[str] = None
    created_at: datetime
    updated_at: datetime
    items: list[OrderItemPublic] = []


class CheckoutResponse(SQLModel):
    order_id: int
    authorization_url: str
    reference: str


class OrderVerifyResponse(SQLModel):
    order: OrderPublic
    payment_status: str


class AdminOrderPublic(OrderPublic):
    user_id: int
    user_email: str


class OrderStatusUpdate(SQLModel):
    status: OrderStatus


class AdminOrderListResponse(SQLModel):
    items: list[AdminOrderPublic] = []
    total: int = 0


class AdminCustomerDetail(SQLModel):
    """Admin view of one customer: profile plus purchase history/stats."""

    user: "UserPublic"
    order_count: int = 0
    total_spent_cents: int = 0
    orders: list[AdminOrderPublic] = []


from database.models.user import UserPublic  # noqa: E402 - runtime ref for the model above

AdminCustomerDetail.model_rebuild()
