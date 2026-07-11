from typing import Optional

from fastapi import APIRouter, Depends, Query
from sqlmodel import Session

from database.models import (
    AdminOrderPublic,
    CheckoutResponse,
    GuestCheckoutCreate,
    OrderCreate,
    OrderPublic,
    OrderStatus,
    OrderStatusUpdate,
    OrderVerifyResponse,
)
from database.models.return_request import (
    ReturnRequestCreate,
    ReturnRequestPublic,
)
from database.models.user import UserPublic
from database.session import get_session
from dependencies.user import get_active_user
from services.order_service import OrderService
from services.return_service import ReturnService

router = APIRouter(prefix="/orders", tags=["orders"])


@router.post("/checkout", response_model=CheckoutResponse)
async def checkout(
    order_create: OrderCreate,
    session: Session = Depends(get_session),
    current_user: UserPublic = Depends(get_active_user),
):
    return await OrderService.checkout(
        user=current_user, order_create=order_create, session=session
    )


@router.post("/guest/checkout", response_model=CheckoutResponse)
async def guest_checkout(
    data: GuestCheckoutCreate,
    session: Session = Depends(get_session),
):
    return await OrderService.guest_checkout(data=data, session=session)


@router.get("/guest/verify/{reference}", response_model=OrderVerifyResponse)
async def guest_verify_payment(
    reference: str,
    email: str = Query(..., description="Email used at guest checkout"),
    session: Session = Depends(get_session),
):
    return await OrderService.guest_verify_payment(
        reference=reference, email=email, session=session
    )


@router.get("/verify/{reference}", response_model=OrderVerifyResponse)
async def verify_payment(
    reference: str,
    session: Session = Depends(get_session),
    current_user: UserPublic = Depends(get_active_user),
):
    return await OrderService.verify_payment(
        user=current_user, reference=reference, session=session
    )


@router.get("/", response_model=list[OrderPublic])
async def list_orders(
    session: Session = Depends(get_session),
    current_user: UserPublic = Depends(get_active_user),
):
    return await OrderService.list_orders(user=current_user, session=session)


@router.get("/{order_id}", response_model=OrderPublic)
async def get_order(
    order_id: int,
    session: Session = Depends(get_session),
    current_user: UserPublic = Depends(get_active_user),
):
    return await OrderService.get_order(
        user=current_user, order_id=order_id, session=session
    )


@router.post("/{order_id}/cancel", response_model=OrderPublic)
async def cancel_order(
    order_id: int,
    session: Session = Depends(get_session),
    current_user: UserPublic = Depends(get_active_user),
):
    return await OrderService.cancel_order(
        user=current_user, order_id=order_id, session=session
    )


@router.post("/{order_id}/return", response_model=ReturnRequestPublic)
async def create_return_request(
    order_id: int,
    body: ReturnRequestCreate,
    session: Session = Depends(get_session),
    current_user: UserPublic = Depends(get_active_user),
):
    return await ReturnService.create_request(
        user=current_user, order_id=order_id, data=body, session=session
    )


@router.get("/{order_id}/return", response_model=Optional[ReturnRequestPublic])
async def get_return_request(
    order_id: int,
    session: Session = Depends(get_session),
    current_user: UserPublic = Depends(get_active_user),
):
    return await ReturnService.get_request_for_order(
        user=current_user, order_id=order_id, session=session
    )
