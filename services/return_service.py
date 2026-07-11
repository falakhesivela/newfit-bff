from datetime import datetime, timezone
from typing import Optional

from fastapi import HTTPException
from sqlalchemy import func
from sqlmodel import Session, select

from database.models import Order, OrderStatus
from database.models.return_request import (
    AdminReturnListResponse,
    AdminReturnRequestPublic,
    ReturnRequest,
    ReturnRequestCreate,
    ReturnRequestPublic,
    ReturnRequestUpdate,
    ReturnStatus,
)
from database.models.user import User, UserPublic

# A return moves forward only along these edges; money/exchange settlement is
# handled manually by the admin before marking it completed.
_ALLOWED_RETURN_TRANSITIONS: dict[str, set[str]] = {
    ReturnStatus.requested.value: {
        ReturnStatus.approved.value,
        ReturnStatus.declined.value,
    },
    ReturnStatus.approved.value: {
        ReturnStatus.completed.value,
        ReturnStatus.declined.value,
    },
    ReturnStatus.declined.value: set(),
    ReturnStatus.completed.value: set(),
}


class ReturnService:
    @staticmethod
    async def create_request(
        user: UserPublic,
        order_id: int,
        data: ReturnRequestCreate,
        session: Session,
    ) -> ReturnRequestPublic:
        order = session.exec(
            select(Order).where(Order.id == order_id, Order.user_id == user.id)
        ).first()
        if not order:
            raise HTTPException(status_code=404, detail="Order not found")
        if order.status != OrderStatus.delivered.value:
            raise HTTPException(
                status_code=400,
                detail="Returns can only be requested for delivered orders.",
            )
        existing = session.exec(
            select(ReturnRequest).where(ReturnRequest.order_id == order_id)
        ).first()
        if existing:
            raise HTTPException(
                status_code=400,
                detail="A return has already been requested for this order.",
            )

        request = ReturnRequest(
            order_id=order_id,
            user_id=user.id,
            reason=data.reason.strip(),
        )
        session.add(request)
        session.commit()
        session.refresh(request)
        return ReturnRequestPublic.model_validate(request)

    @staticmethod
    async def get_request_for_order(
        user: UserPublic, order_id: int, session: Session
    ) -> Optional[ReturnRequestPublic]:
        request = session.exec(
            select(ReturnRequest).where(
                ReturnRequest.order_id == order_id,
                ReturnRequest.user_id == user.id,
            )
        ).first()
        return ReturnRequestPublic.model_validate(request) if request else None

    @staticmethod
    async def list_admin_requests(
        session: Session,
        status: Optional[str] = None,
        limit: int = 25,
        offset: int = 0,
    ) -> AdminReturnListResponse:
        def apply_filters(statement):
            if status:
                statement = statement.where(ReturnRequest.status == status)
            return statement

        total = int(
            session.exec(
                apply_filters(select(func.count(ReturnRequest.id)))
            ).one()
        )
        rows = session.exec(
            apply_filters(
                select(ReturnRequest, User.email, Order.total_cents, Order.currency)
                .join(User, User.id == ReturnRequest.user_id)
                .join(Order, Order.id == ReturnRequest.order_id)
            )
            .order_by(ReturnRequest.created_at.desc())
            .limit(limit)
            .offset(offset)
        ).all()
        return AdminReturnListResponse(
            items=[
                AdminReturnRequestPublic(
                    **ReturnRequestPublic.model_validate(request).model_dump(),
                    user_email=email,
                    order_total_cents=total_cents,
                    currency=currency,
                )
                for request, email, total_cents, currency in rows
            ],
            total=total,
        )

    @staticmethod
    async def update_request(
        request_id: int, update: ReturnRequestUpdate, session: Session
    ) -> AdminReturnRequestPublic:
        row = session.exec(
            select(ReturnRequest, User.email, Order.total_cents, Order.currency)
            .join(User, User.id == ReturnRequest.user_id)
            .join(Order, Order.id == ReturnRequest.order_id)
            .where(ReturnRequest.id == request_id)
        ).first()
        if not row:
            raise HTTPException(status_code=404, detail="Return request not found")
        request, email, total_cents, currency = row

        target = update.status.value
        if target != request.status:
            allowed = _ALLOWED_RETURN_TRANSITIONS.get(request.status, set())
            if target not in allowed:
                raise HTTPException(
                    status_code=400,
                    detail=(
                        f"Cannot change return status from '{request.status}' "
                        f"to '{target}'."
                    ),
                )
            request.status = target
        if update.admin_note is not None:
            request.admin_note = update.admin_note.strip() or None
        request.updated_at = datetime.now(timezone.utc)
        session.add(request)
        session.commit()
        session.refresh(request)
        return AdminReturnRequestPublic(
            **ReturnRequestPublic.model_validate(request).model_dump(),
            user_email=email,
            order_total_cents=total_cents,
            currency=currency,
        )
