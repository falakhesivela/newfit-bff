from typing import Optional

from fastapi import APIRouter, Depends, Query, Response, status
from sqlmodel import Session

from database.models import PromotionCreate, PromotionPublic, PromotionUpdate
from database.models.user import UserPublic
from database.session import get_session
from dependencies.user import require_admin
from services.promotion_service import PromotionService

router = APIRouter(prefix="/promotions", tags=["promotions"])


@router.get("/active", response_model=list[PromotionPublic])
async def list_active_promotions(
    session: Session = Depends(get_session),
    placement: Optional[str] = Query(default=None),
):
    """Public endpoint for storefront banners and campaign slots."""
    return await PromotionService.list_active_promotions(
        session=session, placement=placement
    )


@router.get("/", response_model=list[PromotionPublic])
async def list_promotions(
    session: Session = Depends(get_session),
    placement: Optional[str] = Query(default=None),
    is_active: Optional[bool] = Query(default=None),
    current_user: UserPublic = Depends(require_admin),
):
    return await PromotionService.list_promotions(
        session=session, placement=placement, is_active=is_active
    )


@router.get("/{promotion_id}", response_model=PromotionPublic)
async def get_promotion(
    promotion_id: int,
    session: Session = Depends(get_session),
    current_user: UserPublic = Depends(require_admin),
):
    return await PromotionService.get_promotion(
        promotion_id=promotion_id, session=session
    )


@router.post("/", response_model=PromotionPublic)
async def create_promotion(
    promotion: PromotionCreate,
    session: Session = Depends(get_session),
    current_user: UserPublic = Depends(require_admin),
):
    return await PromotionService.create_promotion(
        promotion_create=promotion, session=session
    )


@router.put("/{promotion_id}", response_model=PromotionPublic)
async def update_promotion(
    promotion_id: int,
    promotion: PromotionUpdate,
    session: Session = Depends(get_session),
    current_user: UserPublic = Depends(require_admin),
):
    return await PromotionService.update_promotion(
        promotion_id=promotion_id,
        promotion_update=promotion,
        session=session,
    )


@router.delete("/{promotion_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_promotion(
    promotion_id: int,
    session: Session = Depends(get_session),
    current_user: UserPublic = Depends(require_admin),
):
    await PromotionService.delete_promotion(
        promotion_id=promotion_id, session=session
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)
