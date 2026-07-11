from fastapi import APIRouter, Depends, Query
from sqlmodel import Session

from database.models import ReviewCreate, ReviewListResponse, ReviewPublic
from database.models.user import UserPublic
from database.session import get_session
from dependencies.user import get_active_user
from services.review_service import ReviewService

router = APIRouter(prefix="/reviews", tags=["reviews"])


@router.get("/featured", response_model=list[ReviewPublic])
async def list_featured_reviews(
    session: Session = Depends(get_session),
    limit: int = Query(default=3, ge=1, le=10),
):
    """Top-rated recent approved reviews across the store (home page)."""
    return await ReviewService.list_featured_reviews(session=session, limit=limit)


@router.get("/product/{product_id}", response_model=ReviewListResponse)
async def list_product_reviews(
    product_id: int,
    session: Session = Depends(get_session),
    limit: int = Query(default=10, ge=1, le=50),
    offset: int = Query(default=0, ge=0),
):
    return await ReviewService.list_product_reviews(
        product_id=product_id, session=session, limit=limit, offset=offset
    )


@router.post("/product/{product_id}", response_model=ReviewPublic)
async def create_review(
    product_id: int,
    body: ReviewCreate,
    session: Session = Depends(get_session),
    current_user: UserPublic = Depends(get_active_user),
):
    """Submit a review (verified purchasers only; goes live after moderation)."""
    return await ReviewService.create_review(
        product_id=product_id, user=current_user, data=body, session=session
    )
