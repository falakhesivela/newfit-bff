from datetime import datetime, timezone
from typing import Optional

from fastapi import HTTPException
from sqlmodel import Session, select

from database.models import (
    Promotion,
    PromotionCreate,
    PromotionPlacement,
    PromotionPublic,
    PromotionUpdate,
)


class PromotionService:
    ALLOWED_PLACEMENTS = {item.value for item in PromotionPlacement}

    @staticmethod
    def _to_public(promotion: Promotion) -> PromotionPublic:
        return PromotionPublic(**promotion.model_dump())

    @staticmethod
    def _validate_placement(placement: str) -> None:
        if placement not in PromotionService.ALLOWED_PLACEMENTS:
            raise HTTPException(
                status_code=400,
                detail=(
                    "Invalid placement. Allowed values: "
                    f"{', '.join(sorted(PromotionService.ALLOWED_PLACEMENTS))}"
                ),
            )

    @staticmethod
    def _is_currently_active(promotion: Promotion, now: datetime) -> bool:
        if not promotion.is_active:
            return False
        starts_at = promotion.starts_at
        ends_at = promotion.ends_at
        if starts_at is not None:
            if starts_at.tzinfo is None:
                starts_at = starts_at.replace(tzinfo=timezone.utc)
            if now < starts_at:
                return False
        if ends_at is not None:
            if ends_at.tzinfo is None:
                ends_at = ends_at.replace(tzinfo=timezone.utc)
            if now > ends_at:
                return False
        return True

    @staticmethod
    async def list_promotions(
        session: Session,
        *,
        placement: Optional[str] = None,
        is_active: Optional[bool] = None,
    ) -> list[PromotionPublic]:
        statement = select(Promotion).order_by(
            Promotion.sort_order.asc(),
            Promotion.updated_at.desc(),
        )
        if placement is not None:
            PromotionService._validate_placement(placement)
            statement = statement.where(Promotion.placement == placement)
        if is_active is not None:
            statement = statement.where(Promotion.is_active == is_active)
        promotions = session.exec(statement).all()
        return [PromotionService._to_public(item) for item in promotions]

    @staticmethod
    async def list_active_promotions(
        session: Session,
        *,
        placement: Optional[str] = None,
    ) -> list[PromotionPublic]:
        now = datetime.now(timezone.utc)
        statement = (
            select(Promotion)
            .where(Promotion.is_active == True)  # noqa: E712
            .order_by(Promotion.sort_order.asc(), Promotion.updated_at.desc())
        )
        if placement is not None:
            PromotionService._validate_placement(placement)
            statement = statement.where(Promotion.placement == placement)

        promotions = session.exec(statement).all()
        return [
            PromotionService._to_public(item)
            for item in promotions
            if PromotionService._is_currently_active(item, now)
        ]

    @staticmethod
    async def get_promotion(promotion_id: int, session: Session) -> PromotionPublic:
        promotion = session.exec(
            select(Promotion).where(Promotion.id == promotion_id)
        ).first()
        if not promotion:
            raise HTTPException(status_code=404, detail="Promotion not found")
        return PromotionService._to_public(promotion)

    @staticmethod
    async def create_promotion(
        promotion_create: PromotionCreate, session: Session
    ) -> PromotionPublic:
        PromotionService._validate_placement(promotion_create.placement)
        existing = session.exec(
            select(Promotion).where(
                (Promotion.slug == promotion_create.slug)
                | (Promotion.name == promotion_create.name)
            )
        ).first()
        if existing:
            raise HTTPException(status_code=400, detail="Promotion already exists")

        promotion = Promotion(**promotion_create.model_dump())
        session.add(promotion)
        session.commit()
        session.refresh(promotion)
        return PromotionService._to_public(promotion)

    @staticmethod
    async def update_promotion(
        promotion_id: int,
        promotion_update: PromotionUpdate,
        session: Session,
    ) -> PromotionPublic:
        promotion = session.exec(
            select(Promotion).where(Promotion.id == promotion_id)
        ).first()
        if not promotion:
            raise HTTPException(status_code=404, detail="Promotion not found")

        update_data = promotion_update.model_dump(exclude_unset=True)
        if "placement" in update_data and update_data["placement"] is not None:
            PromotionService._validate_placement(update_data["placement"])

        for key, value in update_data.items():
            setattr(promotion, key, value)

        promotion.updated_at = datetime.now(timezone.utc)
        session.add(promotion)
        session.commit()
        session.refresh(promotion)
        return PromotionService._to_public(promotion)

    @staticmethod
    async def delete_promotion(promotion_id: int, session: Session) -> None:
        promotion = session.exec(
            select(Promotion).where(Promotion.id == promotion_id)
        ).first()
        if not promotion:
            raise HTTPException(status_code=404, detail="Promotion not found")
        session.delete(promotion)
        session.commit()
