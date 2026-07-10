from datetime import datetime, timezone
from typing import Optional

from fastapi import HTTPException
from sqlmodel import Session, select

from database.models.discount import (
    DiscountCode,
    DiscountCodeCreate,
    DiscountCodeUpdate,
    DiscountType,
)


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _as_naive_utc(value: datetime) -> datetime:
    """Stored timestamps are naive UTC; normalize for comparison."""
    if value.tzinfo is not None:
        return value.astimezone(timezone.utc).replace(tzinfo=None)
    return value


class DiscountService:
    @staticmethod
    def compute_discount_cents(discount: DiscountCode, subtotal_cents: int) -> int:
        if discount.discount_type == DiscountType.percent.value:
            amount = subtotal_cents * discount.value // 100
        else:
            amount = discount.value
        return max(0, min(amount, subtotal_cents))

    @staticmethod
    def validate_code(
        code: str,
        subtotal_cents: int,
        session: Session,
    ) -> tuple[DiscountCode, int]:
        """Return (discount, discount_cents) for a redeemable code, or raise
        400 with a shopper-friendly reason."""
        normalized = code.strip().upper()
        discount = session.exec(
            select(DiscountCode).where(DiscountCode.code == normalized)
        ).first()
        if not discount or not discount.is_active:
            raise HTTPException(status_code=400, detail="Invalid discount code.")

        now = _as_naive_utc(_now())
        if discount.starts_at and now < _as_naive_utc(discount.starts_at):
            raise HTTPException(
                status_code=400, detail="This discount code is not active yet."
            )
        if discount.ends_at and now > _as_naive_utc(discount.ends_at):
            raise HTTPException(
                status_code=400, detail="This discount code has expired."
            )
        if discount.max_uses is not None and discount.times_used >= discount.max_uses:
            raise HTTPException(
                status_code=400,
                detail="This discount code has reached its usage limit.",
            )
        if subtotal_cents < discount.min_subtotal_cents:
            minimum = discount.min_subtotal_cents / 100
            raise HTTPException(
                status_code=400,
                detail=f"This code requires a minimum spend of R{minimum:,.2f}.",
            )

        return discount, DiscountService.compute_discount_cents(
            discount, subtotal_cents
        )

    @staticmethod
    def record_use(code: Optional[str], session: Session) -> None:
        """Count a successful (paid) redemption. Best-effort: never raises."""
        if not code:
            return
        discount = session.exec(
            select(DiscountCode).where(DiscountCode.code == code)
        ).first()
        if not discount:
            return
        discount.times_used += 1
        discount.updated_at = _now()
        session.add(discount)

    # --- admin CRUD -----------------------------------------------------------
    @staticmethod
    async def list_codes(session: Session) -> list[DiscountCode]:
        return list(
            session.exec(
                select(DiscountCode).order_by(DiscountCode.created_at.desc())
            ).all()
        )

    @staticmethod
    async def create_code(
        create: DiscountCodeCreate, session: Session
    ) -> DiscountCode:
        existing = session.exec(
            select(DiscountCode).where(DiscountCode.code == create.code)
        ).first()
        if existing:
            raise HTTPException(
                status_code=409, detail="A discount with this code already exists."
            )
        discount = DiscountCode(**create.model_dump())
        session.add(discount)
        session.commit()
        session.refresh(discount)
        return discount

    @staticmethod
    async def update_code(
        discount_id: int, update: DiscountCodeUpdate, session: Session
    ) -> DiscountCode:
        discount = session.get(DiscountCode, discount_id)
        if not discount:
            raise HTTPException(status_code=404, detail="Discount code not found")

        data = update.model_dump(exclude_unset=True)
        new_code = data.get("code")
        if new_code and new_code != discount.code:
            existing = session.exec(
                select(DiscountCode).where(DiscountCode.code == new_code)
            ).first()
            if existing:
                raise HTTPException(
                    status_code=409,
                    detail="A discount with this code already exists.",
                )
        for key, value in data.items():
            setattr(discount, key, value)
        if (
            discount.discount_type == DiscountType.percent.value
            and discount.value > 100
        ):
            raise HTTPException(
                status_code=400, detail="Percentage discounts cannot exceed 100."
            )
        discount.updated_at = _now()
        session.add(discount)
        session.commit()
        session.refresh(discount)
        return discount

    @staticmethod
    async def delete_code(discount_id: int, session: Session) -> None:
        discount = session.get(DiscountCode, discount_id)
        if not discount:
            raise HTTPException(status_code=404, detail="Discount code not found")
        session.delete(discount)
        session.commit()
