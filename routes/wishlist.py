from fastapi import APIRouter, Depends, Response, status
from sqlmodel import Session

from database.models import WishlistItemCreate, WishlistItemPublic
from database.models.user import UserPublic
from database.session import get_session
from dependencies.user import get_active_user
from services.wishlist_service import WishlistService

router = APIRouter(prefix="/wishlist", tags=["wishlist"])


@router.get("/", response_model=list[WishlistItemPublic])
async def list_wishlist(
    session: Session = Depends(get_session),
    current_user: UserPublic = Depends(get_active_user),
):
    return await WishlistService.list_items(user=current_user, session=session)


@router.post("/items", response_model=WishlistItemPublic)
async def add_wishlist_item(
    item: WishlistItemCreate,
    session: Session = Depends(get_session),
    current_user: UserPublic = Depends(get_active_user),
):
    return await WishlistService.add_item(
        user=current_user, product_id=item.product_id, session=session
    )


@router.delete("/items/{product_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_wishlist_item(
    product_id: int,
    session: Session = Depends(get_session),
    current_user: UserPublic = Depends(get_active_user),
):
    await WishlistService.remove_item(
        user=current_user, product_id=product_id, session=session
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)
