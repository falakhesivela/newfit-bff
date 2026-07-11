from typing import Literal, Optional

from fastapi import APIRouter, Depends, Query
from sqlmodel import Session

from database.session import get_session
from services.product_service import ProductService
from dependencies.user import require_admin
from database.models import (
    ProductCreate,
    ProductPublic,
    ProductUpdate,
    ShopProductListResponse,
    ShopProductPublic,
    StockAlertCreate,
)
from database.models.user import UserPublic
from services.stock_alert_service import StockAlertService

router = APIRouter(prefix="/products", tags=["products"])


@router.post("/", response_model=ProductPublic)
async def create_product(
    product: ProductCreate,
    session: Session = Depends(get_session),
    current_user: UserPublic = Depends(require_admin),
):
    return await ProductService.create_product(product=product, session=session)


@router.get("/", response_model=ShopProductListResponse)
async def list_products(
    session: Session = Depends(get_session),
    category: Optional[str] = Query(default=None),
    search: Optional[str] = Query(default=None),
    sort: Literal["featured", "price_asc", "price_desc"] = Query(default="featured"),
    is_active: bool = Query(default=True),
    on_sale: Optional[bool] = Query(default=None),
    min_price: Optional[int] = Query(default=None, ge=0, description="cents"),
    max_price: Optional[int] = Query(default=None, ge=0, description="cents"),
    size: Optional[str] = Query(default=None, max_length=32),
    limit: Optional[int] = Query(default=None, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
):
    return await ProductService.list_products(
        session=session,
        category_slug=category,
        search=search,
        sort=sort,
        is_active=is_active,
        on_sale=on_sale,
        min_price_cents=min_price,
        max_price_cents=max_price,
        size=size,
        limit=limit,
        offset=offset,
    )


@router.post("/{product_id}/stock-alerts")
async def create_stock_alert(
    product_id: int,
    body: StockAlertCreate,
    session: Session = Depends(get_session),
):
    """Ask to be emailed when this product (or a variant) is back in stock."""
    await StockAlertService.create_alert(
        product_id=product_id, data=body, session=session
    )
    return {"ok": True}


@router.get("/slug/{slug}", response_model=ShopProductPublic)
async def get_product_by_slug(slug: str, session: Session = Depends(get_session)):
    return await ProductService.get_product_by_slug(slug=slug, session=session)


@router.get("/{product_id}", response_model=ShopProductPublic)
async def get_product(product_id: int, session: Session = Depends(get_session)):
    return await ProductService.get_shop_product(product_id=product_id, session=session)


@router.put("/{product_id}", response_model=ProductPublic)
async def update_product(
    product_id: int,
    product: ProductUpdate,
    session: Session = Depends(get_session),
    current_user: UserPublic = Depends(require_admin),
):
    return await ProductService.update_product(
        product_id=product_id, product_update=product, session=session
    )


@router.delete("/{product_id}")
async def delete_product(
    product_id: int,
    session: Session = Depends(get_session),
    current_user: UserPublic = Depends(require_admin),
):
    deactivated = await ProductService.delete_product(
        product_id=product_id, session=session
    )
    return {"deactivated": deactivated}
