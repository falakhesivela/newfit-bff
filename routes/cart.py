from fastapi import APIRouter, Depends, Response, status
from sqlmodel import Session

from database.models import CartItemCreate, CartItemPublic, CartItemUpdate
from database.models.user import UserPublic
from database.session import get_session
from dependencies.user import get_active_user
from services.cart_service import CartService

router = APIRouter(prefix="/cart", tags=["cart"])


@router.get("/", response_model=list[CartItemPublic])
async def list_cart(
    session: Session = Depends(get_session),
    current_user: UserPublic = Depends(get_active_user),
):
    return await CartService.list_cart_items(user=current_user, session=session)


@router.post("/items", response_model=CartItemPublic)
async def add_cart_item(
    item: CartItemCreate,
    session: Session = Depends(get_session),
    current_user: UserPublic = Depends(get_active_user),
):
    return await CartService.add_item(
        user=current_user, item_create=item, session=session
    )


@router.patch("/items/{cart_item_id}", response_model=CartItemPublic)
async def update_cart_item(
    cart_item_id: int,
    item: CartItemUpdate,
    session: Session = Depends(get_session),
    current_user: UserPublic = Depends(get_active_user),
):
    return await CartService.update_item(
        user=current_user,
        cart_item_id=cart_item_id,
        item_update=item,
        session=session,
    )


@router.delete("/items/{cart_item_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_cart_item(
    cart_item_id: int,
    session: Session = Depends(get_session),
    current_user: UserPublic = Depends(get_active_user),
):
    await CartService.remove_item(
        user=current_user, cart_item_id=cart_item_id, session=session
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete("/", status_code=status.HTTP_204_NO_CONTENT)
async def clear_cart(
    session: Session = Depends(get_session),
    current_user: UserPublic = Depends(get_active_user),
):
    await CartService.clear_cart(user=current_user, session=session)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
