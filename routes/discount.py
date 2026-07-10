from fastapi import APIRouter, Depends
from sqlmodel import Session

from database.models import DiscountValidateRequest, DiscountValidateResponse
from database.session import get_session
from services.discount_service import DiscountService

router = APIRouter(prefix="/discounts", tags=["discounts"])


@router.post("/validate", response_model=DiscountValidateResponse)
async def validate_discount(
    body: DiscountValidateRequest,
    session: Session = Depends(get_session),
):
    """Public preview of a discount code against a cart subtotal. The amount is
    recomputed server-side at checkout, so this endpoint only affects display."""
    discount, discount_cents = DiscountService.validate_code(
        code=body.code,
        subtotal_cents=body.subtotal_cents,
        session=session,
    )
    return DiscountValidateResponse(
        code=discount.code,
        description=discount.description,
        discount_type=discount.discount_type,
        value=discount.value,
        discount_cents=discount_cents,
    )
