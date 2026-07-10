from types import SimpleNamespace

from fastapi import APIRouter, Depends
from sqlalchemy.orm import selectinload
from sqlmodel import Session, select

from database.models import Product
from database.models.cart import CartItem
from database.models.shipping import (
    GuestRateRequest,
    RateRequest,
    ShippingRate,
)
from database.models.user import UserPublic
from database.session import get_session
from dependencies.user import get_active_user
from services.bobgo_service import BobGoService

router = APIRouter(prefix="/shipping", tags=["shipping"])


@router.get("/config")
async def shipping_config():
    """Lets the storefront know whether live shipping rates are available."""
    return {"enabled": BobGoService.is_configured()}


@router.post("/rates", response_model=list[ShippingRate])
async def get_rates(
    body: RateRequest,
    session: Session = Depends(get_session),
    current_user: UserPublic = Depends(get_active_user),
):
    if not BobGoService.is_configured():
        return []

    cart_items = session.exec(
        select(CartItem)
        .where(CartItem.user_id == current_user.id)
        .options(selectinload(CartItem.product))
    ).all()

    valid_items = [item for item in cart_items if item.product]
    if not valid_items:
        return []

    return await BobGoService.get_rates(
        destination=body.destination, items=valid_items
    )


@router.post("/guest/rates", response_model=list[ShippingRate])
async def get_guest_rates(
    body: GuestRateRequest,
    session: Session = Depends(get_session),
):
    """Rate quote for a not-logged-in shopper: items come from the request body
    rather than a server cart. Product weights/dimensions are still looked up
    server-side so parcels can't be spoofed."""
    if not BobGoService.is_configured():
        return []

    line_items = []
    for item in body.items:
        product = session.get(Product, item.product_id)
        if product and product.is_active:
            line_items.append(
                SimpleNamespace(product=product, quantity=item.quantity)
            )

    if not line_items:
        return []

    return await BobGoService.get_rates(
        destination=body.destination, items=line_items
    )
