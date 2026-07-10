from typing import Optional

from sqlmodel import Field, SQLModel


class ShippingAddress(SQLModel):
    """Canonical shipping address used for the order, rate quotes and shipments.

    Field names mirror the shape Bob Go expects (address1/address2, province,
    postal_code, country as an ISO-2 code).
    """

    full_name: Optional[str] = None
    phone: Optional[str] = None
    email: Optional[str] = None
    address1: str
    address2: Optional[str] = None
    suburb: Optional[str] = None
    city: str
    province: Optional[str] = None
    postal_code: str
    country: str = "ZA"


class ShippingRate(SQLModel):
    """A shipping option returned by Bob Go rates-at-checkout.

    ``id`` is a unique selection token (provider + service code) because the
    same ``service_code`` (e.g. "ECO") can appear across multiple couriers.
    """

    id: str
    provider_slug: str
    service_code: str
    service_name: str
    price_cents: int
    description: Optional[str] = None
    min_delivery_date: Optional[str] = None
    max_delivery_date: Optional[str] = None


class RateRequest(SQLModel):
    """Frontend asks for rates by supplying only a destination address; the
    parcel/items are derived server-side from the authenticated user's cart."""

    destination: ShippingAddress


class GuestRateItem(SQLModel):
    product_id: int
    quantity: int = Field(default=1, ge=1)


class GuestRateRequest(SQLModel):
    """Guest rate quote: the client sends the destination and the items it wants
    to price (no server-side cart to read). Parcels are still built from the
    real product weights/dimensions server-side."""

    destination: ShippingAddress
    items: list[GuestRateItem] = Field(default_factory=list)
