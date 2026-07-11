import csv
import io
from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, Query, Response
from sqlmodel import Session

from database.models import (
    AdminCustomerDetail,
    AdminOrderListResponse,
    AdminOrderPublic,
    AdminReviewListResponse,
    AdminReviewPublic,
    AdminStats,
    DiscountCodeCreate,
    DiscountCodePublic,
    DiscountCodeUpdate,
    OrderStatus,
    OrderStatusUpdate,
    ProductPublic,
)
from database.models import NewsletterSubscriber
from database.models.return_request import (
    AdminReturnListResponse,
    AdminReturnRequestPublic,
    ReturnRequestUpdate,
    ReturnStatus,
)
from database.models.user import UserAdminUpdate, UserPublic
from database.session import get_session
from dependencies.user import require_admin
from services.discount_service import DiscountService
from services.order_service import OrderService
from services.return_service import ReturnService
from services.review_service import ReviewService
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


def _csv_response(rows: list[list], header: list[str], filename: str) -> Response:
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(header)
    writer.writerows(rows)
    return Response(
        content=buffer.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


def _rand(cents: Optional[int]) -> str:
    return f"{(cents or 0) / 100:.2f}"


@router.get("/export/orders.csv")
async def export_orders_csv(
    session: Session = Depends(get_session),
    status: Optional[OrderStatus] = Query(default=None),
    q: Optional[str] = Query(default=None, max_length=255),
    date_from: Optional[datetime] = Query(default=None),
    date_to: Optional[datetime] = Query(default=None),
    current_user: UserPublic = Depends(require_admin),
):
    """Accounting export of orders matching the given filters."""
    result = await OrderService.list_admin_orders(
        session=session,
        status=status.value if status else None,
        q=q,
        date_from=date_from,
        date_to=date_to,
        limit=100_000,
        offset=0,
    )
    rows = []
    for order in result.items:
        subtotal_cents = (
            order.total_cents - order.shipping_cents + (order.discount_cents or 0)
        )
        items_summary = "; ".join(
            f"{item.quantity}x {item.product_name} ({item.size})"
            for item in order.items
        )
        rows.append(
            [
                order.id,
                order.created_at.isoformat(),
                order.user_email,
                order.status,
                items_summary,
                _rand(subtotal_cents),
                order.discount_code or "",
                _rand(order.discount_cents),
                _rand(order.shipping_cents),
                _rand(order.total_cents),
                order.currency,
                order.paystack_reference or "",
                order.tracking_reference or "",
            ]
        )
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d")
    return _csv_response(
        rows,
        [
            "order_id",
            "created_at",
            "customer_email",
            "status",
            "items",
            "subtotal",
            "discount_code",
            "discount",
            "shipping",
            "total",
            "currency",
            "payment_reference",
            "tracking_reference",
        ],
        f"orders-{stamp}.csv",
    )


@router.get("/export/products.csv")
async def export_products_csv(
    session: Session = Depends(get_session),
    current_user: UserPublic = Depends(require_admin),
):
    """Full catalog export for bulk review/editing in a spreadsheet."""
    from database.models import Category
    from sqlmodel import select

    products = await ProductService.list_admin_products(session=session)
    category_names = {
        category.id: category.name
        for category in session.exec(select(Category)).all()
    }
    rows = []
    for product in products:
        rows.append(
            [
                product.id,
                product.name,
                product.slug,
                category_names.get(product.category_id, ""),
                _rand(product.price_cents),
                _rand(product.sale_price_cents) if product.sale_price_cents else "",
                product.currency,
                product.stock,
                "; ".join(
                    f"{key}={qty}"
                    for key, qty in (product.variant_stock or {}).items()
                ),
                ", ".join(product.sizes or []),
                ", ".join(product.colors or []),
                "yes" if product.is_active else "no",
                product.badge or "",
                product.materials or "",
                product.weight_grams or "",
                product.created_at.isoformat(),
            ]
        )
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d")
    return _csv_response(
        rows,
        [
            "id",
            "name",
            "slug",
            "category",
            "price",
            "sale_price",
            "currency",
            "stock",
            "variant_stock",
            "sizes",
            "colors",
            "active",
            "badge",
            "materials",
            "weight_grams",
            "created_at",
        ],
        f"products-{stamp}.csv",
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


@router.get("/reviews", response_model=AdminReviewListResponse)
async def list_admin_reviews(
    session: Session = Depends(get_session),
    status: Optional[str] = Query(default=None, pattern="^(pending|approved)$"),
    limit: int = Query(default=25, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    current_user: UserPublic = Depends(require_admin),
):
    return await ReviewService.list_admin_reviews(
        session=session, status=status, limit=limit, offset=offset
    )


@router.post("/reviews/{review_id}/approve", response_model=AdminReviewPublic)
async def approve_admin_review(
    review_id: int,
    session: Session = Depends(get_session),
    current_user: UserPublic = Depends(require_admin),
):
    return await ReviewService.approve_review(review_id=review_id, session=session)


@router.delete("/reviews/{review_id}", status_code=204)
async def delete_admin_review(
    review_id: int,
    session: Session = Depends(get_session),
    current_user: UserPublic = Depends(require_admin),
):
    await ReviewService.delete_review(review_id=review_id, session=session)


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


@router.get("/returns", response_model=AdminReturnListResponse)
async def list_admin_returns(
    session: Session = Depends(get_session),
    status: Optional[ReturnStatus] = Query(default=None),
    limit: int = Query(default=25, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    current_user: UserPublic = Depends(require_admin),
):
    return await ReturnService.list_admin_requests(
        session=session,
        status=status.value if status else None,
        limit=limit,
        offset=offset,
    )


@router.patch("/returns/{return_id}", response_model=AdminReturnRequestPublic)
async def update_admin_return(
    return_id: int,
    body: ReturnRequestUpdate,
    session: Session = Depends(get_session),
    current_user: UserPublic = Depends(require_admin),
):
    return await ReturnService.update_request(
        request_id=return_id, update=body, session=session
    )


@router.get("/newsletter", response_model=list[NewsletterSubscriber])
async def list_newsletter_subscribers(
    session: Session = Depends(get_session),
    current_user: UserPublic = Depends(require_admin),
):
    from sqlmodel import select

    return session.exec(
        select(NewsletterSubscriber).order_by(NewsletterSubscriber.created_at.desc())
    ).all()


@router.get("/export/newsletter.csv")
async def export_newsletter_csv(
    session: Session = Depends(get_session),
    current_user: UserPublic = Depends(require_admin),
):
    """Subscriber list export for use in a mailing tool."""
    from sqlmodel import select

    subscribers = session.exec(
        select(NewsletterSubscriber).order_by(NewsletterSubscriber.created_at.asc())
    ).all()
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d")
    return _csv_response(
        [[s.email, s.created_at.isoformat()] for s in subscribers],
        ["email", "subscribed_at"],
        f"newsletter-{stamp}.csv",
    )


@router.post("/orders/{order_id}/shipment", response_model=AdminOrderPublic)
async def create_admin_shipment(
    order_id: int,
    session: Session = Depends(get_session),
    current_user: UserPublic = Depends(require_admin),
):
    return await OrderService.create_shipment(order_id=order_id, session=session)
