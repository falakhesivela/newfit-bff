from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends, Query
from sqlmodel import Session

from database.models import (
    AdminCustomerDetail,
    AdminOrderListResponse,
    AdminOrderPublic,
    AdminStats,
    DiscountCodeCreate,
    DiscountCodePublic,
    DiscountCodeUpdate,
    OrderStatus,
    OrderStatusUpdate,
    ProductPublic,
)
from database.models.user import UserAdminUpdate, UserPublic
from database.session import get_session
from dependencies.user import require_admin
from services.discount_service import DiscountService
from services.order_service import OrderService
from services.product_service import ProductService
from services.stats_service import StatsService
from services.user_service import UserService

router = APIRouter(prefix="/admin", tags=["admin"])


@router.get("/stats", response_model=AdminStats)
async def get_admin_stats(
    session: Session = Depends(get_session),
    low_stock_threshold: int = Query(default=5, ge=0, le=1000),
    current_user: UserPublic = Depends(require_admin),
):
    return await StatsService.get_admin_stats(
        session=session, low_stock_threshold=low_stock_threshold
    )


@router.get("/users", response_model=list[UserPublic])
async def list_admin_users(
    session: Session = Depends(get_session),
    current_user: UserPublic = Depends(require_admin),
):
    return await UserService.list_users(session=session)


@router.get("/users/{user_id}", response_model=AdminCustomerDetail)
async def get_admin_customer(
    user_id: int,
    session: Session = Depends(get_session),
    current_user: UserPublic = Depends(require_admin),
):
    return await UserService.get_customer_detail(user_id=user_id, session=session)


@router.patch("/users/{user_id}", response_model=UserPublic)
async def update_admin_user(
    user_id: int,
    body: UserAdminUpdate,
    session: Session = Depends(get_session),
    current_user: UserPublic = Depends(require_admin),
):
    return await UserService.update_user(
        user_id=user_id,
        update=body,
        acting_user=current_user,
        session=session,
    )


@router.get("/products", response_model=list[ProductPublic])
async def list_admin_products(
    session: Session = Depends(get_session),
    is_active: Optional[bool] = Query(default=None),
    current_user: UserPublic = Depends(require_admin),
):
    return await ProductService.list_admin_products(
        session=session, is_active=is_active
    )


@router.get("/products/{product_id}", response_model=ProductPublic)
async def get_admin_product(
    product_id: int,
    session: Session = Depends(get_session),
    current_user: UserPublic = Depends(require_admin),
):
    return await ProductService.get_product(product_id=product_id, session=session)


@router.get("/orders", response_model=AdminOrderListResponse)
async def list_admin_orders(
    session: Session = Depends(get_session),
    status: Optional[OrderStatus] = Query(default=None),
    q: Optional[str] = Query(default=None, max_length=255),
    date_from: Optional[datetime] = Query(default=None),
    date_to: Optional[datetime] = Query(default=None),
    limit: int = Query(default=25, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    current_user: UserPublic = Depends(require_admin),
):
    return await OrderService.list_admin_orders(
        session=session,
        status=status.value if status else None,
        q=q,
        date_from=date_from,
        date_to=date_to,
        limit=limit,
        offset=offset,
    )


@router.get("/orders/{order_id}", response_model=AdminOrderPublic)
async def get_admin_order(
    order_id: int,
    session: Session = Depends(get_session),
    current_user: UserPublic = Depends(require_admin),
):
    return await OrderService.get_admin_order(order_id=order_id, session=session)


@router.patch("/orders/{order_id}", response_model=AdminOrderPublic)
async def update_admin_order_status(
    order_id: int,
    body: OrderStatusUpdate,
    session: Session = Depends(get_session),
    current_user: UserPublic = Depends(require_admin),
):
    return await OrderService.update_order_status(
        order_id=order_id, status=body.status, session=session
    )


@router.get("/discounts", response_model=list[DiscountCodePublic])
async def list_admin_discounts(
    session: Session = Depends(get_session),
    current_user: UserPublic = Depends(require_admin),
):
    return await DiscountService.list_codes(session=session)


@router.post("/discounts", response_model=DiscountCodePublic)
async def create_admin_discount(
    body: DiscountCodeCreate,
    session: Session = Depends(get_session),
    current_user: UserPublic = Depends(require_admin),
):
    return await DiscountService.create_code(create=body, session=session)


@router.put("/discounts/{discount_id}", response_model=DiscountCodePublic)
async def update_admin_discount(
    discount_id: int,
    body: DiscountCodeUpdate,
    session: Session = Depends(get_session),
    current_user: UserPublic = Depends(require_admin),
):
    return await DiscountService.update_code(
        discount_id=discount_id, update=body, session=session
    )


@router.delete("/discounts/{discount_id}", status_code=204)
async def delete_admin_discount(
    discount_id: int,
    session: Session = Depends(get_session),
    current_user: UserPublic = Depends(require_admin),
):
    await DiscountService.delete_code(discount_id=discount_id, session=session)


@router.post("/orders/{order_id}/resend-confirmation")
async def resend_order_confirmation(
    order_id: int,
    session: Session = Depends(get_session),
    current_user: UserPublic = Depends(require_admin),
):
    sent = await OrderService.resend_confirmation_email(
        order_id=order_id, session=session
    )
    return {"sent": sent}


@router.post("/orders/{order_id}/shipment", response_model=AdminOrderPublic)
async def create_admin_shipment(
    order_id: int,
    session: Session = Depends(get_session),
    current_user: UserPublic = Depends(require_admin),
):
    return await OrderService.create_shipment(order_id=order_id, session=session)
