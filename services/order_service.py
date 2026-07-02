from datetime import datetime, timezone
from typing import Optional

from fastapi import HTTPException
from sqlalchemy.orm import selectinload
from sqlmodel import Session, select

from database.models import (
    AdminOrderPublic,
    CheckoutResponse,
    Order,
    OrderCreate,
    OrderItem,
    OrderItemPublic,
    OrderPublic,
    OrderStatus,
    OrderVerifyResponse,
    Product,
)
from database.models.cart import CartItem
from database.models.user import User, UserPublic
from services.cart_service import CartService
from services.paystack_service import PaystackService


# Statuses in which the order's stock has been committed (deducted from inventory).
COMMITTED_STATUSES = {
    OrderStatus.paid.value,
    OrderStatus.shipped.value,
    OrderStatus.delivered.value,
}

# Allowed forward/cancel transitions for admin-driven status changes.
ALLOWED_TRANSITIONS: dict[str, set[str]] = {
    OrderStatus.pending.value: {OrderStatus.paid.value, OrderStatus.cancelled.value},
    OrderStatus.paid.value: {
        OrderStatus.shipped.value,
        OrderStatus.delivered.value,
        OrderStatus.cancelled.value,
    },
    OrderStatus.shipped.value: {
        OrderStatus.delivered.value,
        OrderStatus.cancelled.value,
    },
    OrderStatus.delivered.value: set(),
    OrderStatus.cancelled.value: set(),
}


class OrderService:
    @staticmethod
    def _to_public(order: Order) -> OrderPublic:
        return OrderPublic(
            id=order.id,
            status=order.status,
            total_cents=order.total_cents,
            currency=order.currency,
            paystack_reference=order.paystack_reference,
            shipping_address=order.shipping_address,
            shipping_cents=order.shipping_cents,
            shipping_service_code=order.shipping_service_code,
            shipping_service_name=order.shipping_service_name,
            tracking_reference=order.tracking_reference,
            tracking_url=order.tracking_url,
            shipment_status=order.shipment_status,
            created_at=order.created_at,
            updated_at=order.updated_at,
            items=[
                OrderItemPublic(**item.model_dump()) for item in order.items
            ],
        )

    @staticmethod
    def _to_admin_public(order: Order, user_email: str) -> AdminOrderPublic:
        return AdminOrderPublic(
            **OrderService._to_public(order).model_dump(),
            user_id=order.user_id,
            user_email=user_email,
        )

    @staticmethod
    def _adjust_stock(order: Order, session: Session, *, restock: bool) -> None:
        """Deduct (restock=False) or return (restock=True) inventory for an order."""
        order_items = session.exec(
            select(OrderItem).where(OrderItem.order_id == order.id)
        ).all()

        for item in order_items:
            if not item.product_id:
                continue
            product = session.get(Product, item.product_id)
            if not product:
                continue
            if restock:
                product.stock += item.quantity
            else:
                if product.stock < item.quantity:
                    raise HTTPException(
                        status_code=400,
                        detail=f"Insufficient stock for '{item.product_name}'",
                    )
                product.stock -= item.quantity
            session.add(product)

    @staticmethod
    async def _fulfill_order(order: Order, session: Session) -> None:
        if order.status in COMMITTED_STATUSES:
            return

        OrderService._adjust_stock(order, session, restock=False)

        order.status = OrderStatus.paid.value
        order.updated_at = datetime.now(timezone.utc)
        session.add(order)
        await CartService.clear_cart_for_user(order.user_id, session)
        session.commit()

    @staticmethod
    async def checkout(
        user: UserPublic,
        order_create: OrderCreate,
        session: Session,
    ) -> CheckoutResponse:
        cart_items = session.exec(
            select(CartItem)
            .where(CartItem.user_id == user.id)
            .options(
                selectinload(CartItem.product).selectinload(Product.images),
                selectinload(CartItem.product).selectinload(Product.category),
            )
        ).all()

        if not cart_items:
            raise HTTPException(status_code=400, detail="Cart is empty")

        for cart_item in cart_items:
            product = cart_item.product
            if not product or not product.is_active:
                raise HTTPException(
                    status_code=400,
                    detail=f"Product '{cart_item.product_id}' is not available",
                )
            if product.stock < cart_item.quantity:
                raise HTTPException(
                    status_code=400,
                    detail=f"Insufficient stock for '{product.name}'",
                )

        total_cents = sum(
            item.product.price_cents * item.quantity for item in cart_items
        )
        currency = cart_items[0].product.currency

        order = Order(
            user_id=user.id,
            status=OrderStatus.pending.value,
            total_cents=total_cents,
            currency=currency,
            shipping_address=order_create.shipping_address,
        )
        session.add(order)
        session.flush()

        for cart_item in cart_items:
            product = cart_item.product
            session.add(
                OrderItem(
                    order_id=order.id,
                    product_id=product.id,
                    product_name=product.name,
                    unit_price_cents=product.price_cents,
                    quantity=cart_item.quantity,
                    size=cart_item.size,
                )
            )

        reference = PaystackService.generate_reference(order.id)
        order.paystack_reference = reference
        order.updated_at = datetime.now(timezone.utc)
        session.add(order)
        session.commit()
        session.refresh(order)

        db_user = session.exec(select(User).where(User.id == user.id)).first()
        if not db_user:
            raise HTTPException(status_code=404, detail="User not found")

        paystack_data = await PaystackService.initialize_transaction(
            email=db_user.email,
            amount_cents=total_cents,
            reference=reference,
            currency=currency,
            order_id=order.id,
        )

        return CheckoutResponse(
            order_id=order.id,
            authorization_url=paystack_data["authorization_url"],
            reference=paystack_data["reference"],
        )

    @staticmethod
    async def verify_payment(
        user: UserPublic,
        reference: str,
        session: Session,
    ) -> OrderVerifyResponse:
        order = session.exec(
            select(Order)
            .where(
                Order.paystack_reference == reference,
                Order.user_id == user.id,
            )
            .options(selectinload(Order.items))
        ).first()
        if not order:
            raise HTTPException(status_code=404, detail="Order not found")

        if order.status == OrderStatus.paid.value:
            return OrderVerifyResponse(
                order=OrderService._to_public(order),
                payment_status="success",
            )

        paystack_data = await PaystackService.verify_transaction(reference)
        payment_status = paystack_data.get("status", "failed")

        if payment_status == "success":
            await OrderService._fulfill_order(order, session)
            session.refresh(order)

        return OrderVerifyResponse(
            order=OrderService._to_public(order),
            payment_status=payment_status,
        )

    @staticmethod
    async def list_orders(user: UserPublic, session: Session) -> list[OrderPublic]:
        orders = session.exec(
            select(Order)
            .where(Order.user_id == user.id)
            .options(selectinload(Order.items))
            .order_by(Order.created_at.desc())
        ).all()
        return [OrderService._to_public(order) for order in orders]

    @staticmethod
    async def get_order(
        user: UserPublic, order_id: int, session: Session
    ) -> OrderPublic:
        order = session.exec(
            select(Order)
            .where(Order.id == order_id, Order.user_id == user.id)
            .options(selectinload(Order.items))
        ).first()
        if not order:
            raise HTTPException(status_code=404, detail="Order not found")
        return OrderService._to_public(order)

    @staticmethod
    async def mark_order_paid(reference: str, session: Session) -> None:
        order = session.exec(
            select(Order).where(Order.paystack_reference == reference)
        ).first()
        if not order:
            raise HTTPException(status_code=404, detail="Order not found")

        await OrderService._fulfill_order(order, session)

    @staticmethod
    async def list_admin_orders(
        session: Session,
        status: Optional[str] = None,
    ) -> list[AdminOrderPublic]:
        statement = (
            select(Order, User.email)
            .join(User, User.id == Order.user_id)
            .options(selectinload(Order.items))
            .order_by(Order.created_at.desc())
        )
        if status:
            statement = statement.where(Order.status == status)

        rows = session.exec(statement).all()
        return [
            OrderService._to_admin_public(order, user_email)
            for order, user_email in rows
        ]

    @staticmethod
    async def get_admin_order(
        order_id: int, session: Session
    ) -> AdminOrderPublic:
        row = session.exec(
            select(Order, User.email)
            .join(User, User.id == Order.user_id)
            .where(Order.id == order_id)
            .options(selectinload(Order.items))
        ).first()
        if not row:
            raise HTTPException(status_code=404, detail="Order not found")
        order, user_email = row
        return OrderService._to_admin_public(order, user_email)

    @staticmethod
    async def update_order_status(
        order_id: int,
        status: OrderStatus,
        session: Session,
    ) -> AdminOrderPublic:
        row = session.exec(
            select(Order, User.email)
            .join(User, User.id == Order.user_id)
            .where(Order.id == order_id)
            .options(selectinload(Order.items))
        ).first()
        if not row:
            raise HTTPException(status_code=404, detail="Order not found")

        order, user_email = row
        current_status = order.status
        target_status = status.value

        if target_status == current_status:
            return OrderService._to_admin_public(order, user_email)

        allowed = ALLOWED_TRANSITIONS.get(current_status, set())
        if target_status not in allowed:
            raise HTTPException(
                status_code=400,
                detail=(
                    f"Cannot change order status from '{current_status}' "
                    f"to '{target_status}'."
                ),
            )

        was_committed = current_status in COMMITTED_STATUSES
        will_be_committed = target_status in COMMITTED_STATUSES

        if will_be_committed and not was_committed:
            OrderService._adjust_stock(order, session, restock=False)
        elif was_committed and target_status == OrderStatus.cancelled.value:
            OrderService._adjust_stock(order, session, restock=True)

        order.status = target_status
        order.updated_at = datetime.now(timezone.utc)
        session.add(order)
        session.commit()
        session.refresh(order)
        return OrderService._to_admin_public(order, user_email)
