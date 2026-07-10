from typing import Literal, Optional

from fastapi import APIRouter, Depends, Query
from sqlmodel import Session

from database.session import get_session
from services.product_service import ProductService
from dependencies.user import require_admin
from database.models import ProductCreate, ProductPublic, ProductUpdate, ShopProductPublic
from database.models.user import UserPublic

router = APIRouter(prefix="/products", tags=["products"])


@router.post("/", response_model=ProductPublic)
async def create_product(
    product: ProductCreate,
    session: Session = Depends(get_session),
    current_user: UserPublic = Depends(require_admin),
):
    return await ProductService.create_product(product=product, session=session)


@router.get("/", response_model=list[ShopProductPublic])
async def list_products(
    session: Session = Depends(get_session),
    category: Optional[str] = Query(default=None),
    search: Optional[str] = Query(default=None),
    sort: Literal["featured", "price_asc", "price_desc"] = Query(default="featured"),
    is_active: bool = Query(default=True),
    on_sale: Optional[bool] = Query(default=None),
):
    return await ProductService.list_products(
        session=session,
        category_slug=category,
        search=search,
        sort=sort,
        is_active=is_active,
        on_sale=on_sale,
    )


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
