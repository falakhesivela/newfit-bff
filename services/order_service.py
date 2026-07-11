from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Optional

from fastapi import HTTPException
from sqlalchemy import func, or_
from sqlalchemy.orm import selectinload
from sqlmodel import Session, select

from database.models import (
    AdminOrderListResponse,
    AdminOrderPublic,
    CheckoutResponse,
    GuestCheckoutCreate,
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
from database.models.shipping import ShippingAddress
from database.models.user import User, UserPublic
from services.auth_service import AuthService
from services.bobgo_service import BobGoService
from services.cart_service import CartService
from services.discount_service import DiscountService
from services.email_service import EmailService
from services.paystack_service import PaystackService
from services.product_service import ProductService
from services.stock_utils import (
    adjust_variant_stock,
    get_variant_stock,
    has_variant_stock,
    variant_key,
)

@dataclass
class _OrderLine:
    """One resolved purchase line: a real Product plus the size/color/quantity
    being ordered. Exposes `.product`/`.quantity` so it also feeds Bob Go's
    parcel builder directly."""

    product: Product
    size: str
    color: Optional[str]
    quantity: int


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
    OrderStatus.refunded.value: set(),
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
            discount_code=order.discount_code,
            discount_cents=order.discount_cents,
            shipping_cents=order.shipping_cents,
            shipping_service_code=order.shipping_service_code,
            shipping_service_name=order.shipping_service_name,
            shipping_provider=order.shipping_provider,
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
        """Deduct (restock=False) or return (restock=True) inventory for an order.

        Product rows are locked (SELECT ... FOR UPDATE) before the
        availability check so two payments confirming at the same moment
        can't both claim the same last units. Locks are taken in product-id
        order so concurrent orders can't deadlock each other."""
        order_items = session.exec(
            select(OrderItem).where(OrderItem.order_id == order.id)
        ).all()

        product_ids = sorted(
            {item.product_id for item in order_items if item.product_id}
        )
        products: dict[int, Product] = {}
        for product_id in product_ids:
            product = session.get(Product, product_id, with_for_update=True)
            if product:
                products[product_id] = product

        for item in order_items:
            product = products.get(item.product_id) if item.product_id else None
            if not product:
                continue
            delta = item.quantity if restock else -item.quantity
            if not restock:
                available = get_variant_stock(
                    product, item.size, item.color
                )
                if available < item.quantity:
                    raise HTTPException(
                        status_code=400,
                        detail=f"Insufficient stock for '{item.product_name}'",
                    )
            adjust_variant_stock(
                product, item.size, item.color, delta=delta
            )
            session.add(product)

    @staticmethod
    async def _fulfill_order(order: Order, session: Session) -> None:
        # Re-read the order under a row lock: the Paystack webhook and the
        # browser-side verify can arrive together for the same payment, and
        # without the lock both would see 'pending' and deduct stock twice.
        session.refresh(order, with_for_update=True)
        if (
            order.status in COMMITTED_STATUSES
            or order.status == OrderStatus.refunded.value
        ):
            return

        if order.status == OrderStatus.cancelled.value:
            # The order was cancelled (customer or admin) while the payment
            # was landing; return the charge instead of fulfilling a dead
            # order.
            await OrderService._refund_dead_order(
                order,
                session,
                reason=(
                    f"Order #{order.id} was cancelled, but your payment still "
                    "went through."
                ),
            )
            return

        try:
            OrderService._adjust_stock(order, session, restock=False)
        except HTTPException:
            # The customer paid, but another order claimed the last stock
            # between checkout and payment confirmation. Refund instead of
            # leaving the order stuck pending (and the webhook failing
            # forever).
            session.rollback()
            await OrderService._refund_dead_order(
                order,
                session,
                reason=(
                    f"The last stock for order #{order.id} sold to another "
                    "shopper moments before your payment was confirmed."
                ),
            )
            return

        # Discount usage counts only successful payments, so abandoned pending
        # checkouts never consume a code's limited uses.
        DiscountService.record_use(order.discount_code, session)

        order.status = OrderStatus.paid.value
        order.updated_at = datetime.now(timezone.utc)
        session.add(order)
        await CartService.clear_cart_for_user(order.user_id, session)
        session.commit()

        # Best-effort confirmation email; must never affect fulfillment.
        await OrderService._send_confirmation_email(order, session)

    @staticmethod
    async def _refund_dead_order(
        order: Order, session: Session, *, reason: str
    ) -> None:
        """Refund a successful payment for an order that can't be fulfilled
        (stock sold out first, or the order was cancelled while paying).

        The order is marked 'refunded' only after Paystack accepts the refund;
        if the refund call fails the order keeps its status and the resulting
        502 makes the webhook/verify retry land here again."""
        # Re-lock after the rollback so two concurrent confirmations can't
        # both issue a refund for the same order.
        session.refresh(order, with_for_update=True)
        if order.status == OrderStatus.refunded.value:
            return

        await PaystackService.refund_transaction(order.paystack_reference)

        order.status = OrderStatus.refunded.value
        order.updated_at = datetime.now(timezone.utc)
        session.add(order)
        session.commit()

        await OrderService._send_lifecycle_email(
            order, session, kind="refunded", reason=reason
        )

    @staticmethod
    async def _send_lifecycle_email(
        order: Order,
        session: Session,
        *,
        kind: str,
        refunded: bool = False,
        reason: str = "",
    ) -> None:
        """Best-effort shipped/cancelled/refunded notification; must never
        affect the order operation that triggered it."""
        if not EmailService.is_configured():
            return
        try:
            user = session.get(User, order.user_id)
            if not user or not user.email:
                return
            if kind == "shipped":
                await EmailService.send_order_shipped(to=user.email, order=order)
            elif kind == "cancelled":
                await EmailService.send_order_cancelled(
                    to=user.email, order=order, refunded=refunded
                )
            elif kind == "refunded":
                await EmailService.send_order_refunded(
                    to=user.email, order=order, reason=reason
                )
        except Exception:  # noqa: BLE001 - notification email is non-critical
            pass

    @staticmethod
    async def _send_confirmation_email(order: Order, session: Session) -> None:
        if not EmailService.is_configured():
            return
        try:
            user = session.get(User, order.user_id)
            if not user or not user.email:
                return
            items = session.exec(
                select(OrderItem).where(OrderItem.order_id == order.id)
            ).all()
            await EmailService.send_order_confirmation(
                to=user.email, order=order, items=items
            )
        except Exception:  # noqa: BLE001 - confirmation email is non-critical
            pass

    @staticmethod
    async def resend_confirmation_email(order_id: int, session: Session) -> bool:
        """Re-send the order confirmation email on demand from the admin.
        Returns True when the email was actually sent."""
        order = session.get(Order, order_id)
        if not order:
            raise HTTPException(status_code=404, detail="Order not found")
        user = session.get(User, order.user_id)
        if not user or not user.email:
            raise HTTPException(
                status_code=400, detail="Order has no customer email"
            )
        if not EmailService.is_configured():
            raise HTTPException(
                status_code=503,
                detail="Email is not configured on the server (SMTP settings missing).",
            )
        items = session.exec(
            select(OrderItem).where(OrderItem.order_id == order.id)
        ).all()
        return await EmailService.send_order_confirmation(
            to=user.email, order=order, items=items
        )

    @staticmethod
    async def _resolve_shipping(
        rate_id: Optional[str],
        address_dict: Optional[dict],
        shipping_items: list,
    ) -> tuple[int, Optional[str], Optional[str], Optional[str]]:
        """Return (shipping_cents, service_code, service_name, provider) for the
        selected Bob Go rate, re-fetched and validated server-side. Returns zeros
        when shipping isn't applicable (no selection, no address, or Bob Go off).

        `shipping_items` only needs objects exposing `.product` and `.quantity`
        (both cart items and the guest shim below satisfy this)."""
        if not rate_id or not address_dict or not BobGoService.is_configured():
            return 0, None, None, None

        try:
            destination = ShippingAddress(**address_dict)
        except Exception:
            raise HTTPException(
                status_code=400, detail="Invalid shipping address."
            )

        rates = await BobGoService.get_rates(
            destination=destination, items=shipping_items
        )
        match = next((r for r in rates if r.id == rate_id), None)
        if not match:
            raise HTTPException(
                status_code=400,
                detail="Selected shipping option is no longer available. Please refresh rates.",
            )
        return match.price_cents, match.service_code, match.service_name, match.provider_slug

    @staticmethod
    async def _initiate_order(
        *,
        user_id: int,
        email: str,
        line_items: list["_OrderLine"],
        shipping_address: Optional[dict],
        shipping_rate_id: Optional[str],
        discount_code: Optional[str],
        session: Session,
    ) -> CheckoutResponse:
        """Create a pending order + items for the given (already validated)
        product lines, resolve shipping, and open a Paystack transaction.

        Shared by both the logged-in cart checkout and guest checkout. Prices
        always come from the product record, never from the client."""
        subtotal_cents = sum(
            ProductService.effective_price_cents(line.product) * line.quantity
            for line in line_items
        )
        currency = line_items[0].product.currency

        # Discounts are re-validated server-side against the real subtotal, so
        # a stale/invalid code fails the checkout rather than silently pricing
        # the order wrong.
        applied_code: Optional[str] = None
        discount_cents = 0
        if discount_code and discount_code.strip():
            discount, discount_cents = DiscountService.validate_code(
                code=discount_code,
                subtotal_cents=subtotal_cents,
                session=session,
            )
            applied_code = discount.code

        # Resolve shipping: re-fetch the selected rate from Bob Go so the price
        # is server-validated (never trust a client-supplied shipping amount).
        (
            shipping_cents,
            service_code,
            service_name,
            provider,
        ) = await OrderService._resolve_shipping(
            rate_id=shipping_rate_id,
            address_dict=shipping_address,
            shipping_items=line_items,
        )
        total_cents = subtotal_cents - discount_cents + shipping_cents

        order = Order(
            user_id=user_id,
            status=OrderStatus.pending.value,
            total_cents=total_cents,
            currency=currency,
            shipping_address=shipping_address,
            discount_code=applied_code,
            discount_cents=discount_cents,
            shipping_cents=shipping_cents,
            shipping_service_code=service_code,
            shipping_service_name=service_name,
            shipping_provider=provider,
        )
        session.add(order)
        session.flush()

        for line in line_items:
            product = line.product
            session.add(
                OrderItem(
                    order_id=order.id,
                    product_id=product.id,
                    product_name=product.name,
                    unit_price_cents=ProductService.effective_price_cents(product),
                    quantity=line.quantity,
                    size=line.size,
                    color=line.color or None,
                )
            )

        reference = PaystackService.generate_reference(order.id)
        order.paystack_reference = reference
        order.updated_at = datetime.now(timezone.utc)
        session.add(order)
        session.commit()
        session.refresh(order)

        paystack_data = await PaystackService.initialize_transaction(
            email=email,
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

        line_items: list[_OrderLine] = []
        stock_needed: dict[str, int] = {}
        for cart_item in cart_items:
            product = cart_item.product
            if not product or not product.is_active:
                raise HTTPException(
                    status_code=400,
                    detail=f"Product '{cart_item.product_id}' is not available",
                )
            key = (
                f"{product.id}:{variant_key(cart_item.size, cart_item.color)}"
                if has_variant_stock(product)
                else str(product.id)
            )
            stock_needed[key] = stock_needed.get(key, 0) + cart_item.quantity
            available = get_variant_stock(
                product, cart_item.size, cart_item.color
            )
            if available < stock_needed[key]:
                raise HTTPException(
                    status_code=400,
                    detail=f"Insufficient stock for '{product.name}'",
                )
            line_items.append(
                _OrderLine(
                    product=product,
                    size=cart_item.size,
                    color=cart_item.color or None,
                    quantity=cart_item.quantity,
                )
            )

        db_user = session.exec(select(User).where(User.id == user.id)).first()
        if not db_user:
            raise HTTPException(status_code=404, detail="User not found")

        return await OrderService._initiate_order(
            user_id=user.id,
            email=db_user.email,
            line_items=line_items,
            shipping_address=order_create.shipping_address,
            shipping_rate_id=order_create.shipping_rate_id,
            discount_code=order_create.discount_code,
            session=session,
        )

    @staticmethod
    def _validate_delivery_address(address_dict: Optional[dict]) -> dict:
        """Ensure a guest supplied a complete, shippable delivery address.
        Returns the normalized address dict. Raises 400 with a friendly message
        listing what's missing."""
        if not address_dict:
            raise HTTPException(
                status_code=400, detail="A delivery address is required."
            )
        try:
            address = ShippingAddress(**address_dict)
        except Exception:
            raise HTTPException(
                status_code=400,
                detail="Please provide a complete delivery address (street, city and postal code).",
            )

        field_labels = {
            "full_name": "full name",
            "phone": "phone number",
            "address1": "street address",
            "city": "city",
            "postal_code": "postal code",
        }
        missing = [
            label
            for field, label in field_labels.items()
            if not (getattr(address, field) or "").strip()
        ]
        if missing:
            raise HTTPException(
                status_code=400,
                detail=f"Please provide your {', '.join(missing)}.",
            )

        # South African postal codes are exactly four digits.
        if address.country.upper() == "ZA":
            postal = address.postal_code.strip()
            if not (postal.isdigit() and len(postal) == 4):
                raise HTTPException(
                    status_code=400,
                    detail="Enter a valid 4-digit South African postal code.",
                )

        return address.model_dump()

    @staticmethod
    async def guest_checkout(
        data: GuestCheckoutCreate,
        session: Session,
    ) -> CheckoutResponse:
        email = data.email.strip().lower()
        if "@" not in email or "." not in email.split("@")[-1]:
            raise HTTPException(status_code=400, detail="A valid email is required")

        if not data.items:
            raise HTTPException(status_code=400, detail="Cart is empty")

        shipping_address = OrderService._validate_delivery_address(
            data.shipping_address
        )

        line_items: list[_OrderLine] = []
        stock_needed: dict[str, int] = {}
        for item in data.items:
            product = session.get(Product, item.product_id)
            if not product or not product.is_active:
                raise HTTPException(
                    status_code=400,
                    detail=f"Product '{item.product_id}' is not available",
                )
            CartService._validate_size(product, item.size)
            color = CartService._normalize_color(item.color)
            CartService._validate_color(product, color)
            key = (
                f"{product.id}:{variant_key(item.size, color)}"
                if has_variant_stock(product)
                else str(product.id)
            )
            stock_needed[key] = stock_needed.get(key, 0) + item.quantity
            available = get_variant_stock(product, item.size, color)
            if available < stock_needed[key]:
                raise HTTPException(
                    status_code=400,
                    detail=f"Insufficient stock for '{product.name}'",
                )
            line_items.append(
                _OrderLine(
                    product=product,
                    size=item.size,
                    color=color or None,
                    quantity=item.quantity,
                )
            )

        guest = await AuthService.get_or_create_guest_user(
            email=email,
            full_name=data.full_name or shipping_address.get("full_name"),
            session=session,
        )

        return await OrderService._initiate_order(
            user_id=guest.id,
            email=guest.email,
            line_items=line_items,
            shipping_address=shipping_address,
            shipping_rate_id=data.shipping_rate_id,
            discount_code=data.discount_code,
            session=session,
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
    async def guest_verify_payment(
        reference: str,
        email: str,
        session: Session,
    ) -> OrderVerifyResponse:
        """Verify a guest order by reference, gated on the email used at
        checkout so a bare reference can't be used to read someone's order."""
        email = email.strip().lower()
        order = session.exec(
            select(Order)
            .join(User, User.id == Order.user_id)
            .where(
                Order.paystack_reference == reference,
                func.lower(User.email) == email,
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
    async def apply_shipment_update(event: dict, session: Session) -> None:
        """Update an order's shipment status from a Bob Go webhook.

        Defensive about payload shape: Bob Go nests data under `data` for some
        events. Matches an order by tracking reference, shipment id, or the
        channel_order_reference we send at creation time. Never raises on an
        unrecognised payload (returns quietly so the webhook is acked)."""
        data = event.get("data") if isinstance(event.get("data"), dict) else event

        tracking_ref = data.get("tracking_reference") or event.get("tracking_reference")
        shipment_id = data.get("id") or data.get("shipment_id")
        order_ref = data.get("channel_order_reference")
        new_status = (
            data.get("status")
            or data.get("tracking_status")
            or data.get("shipment_status")
            or event.get("status")
        )

        order = None
        if tracking_ref:
            order = session.exec(
                select(Order).where(Order.tracking_reference == tracking_ref)
            ).first()
        if not order and shipment_id:
            order = session.exec(
                select(Order).where(Order.bobgo_shipment_id == str(shipment_id))
            ).first()
        if not order and order_ref and str(order_ref).isdigit():
            order = session.get(Order, int(order_ref))

        if not order:
            return

        if new_status:
            order.shipment_status = str(new_status)
        if tracking_ref and not order.tracking_reference:
            order.tracking_reference = tracking_ref
            order.tracking_url = BobGoService.tracking_url(tracking_ref)
        order.updated_at = datetime.now(timezone.utc)
        session.add(order)
        session.commit()

    @staticmethod
    async def create_shipment(order_id: int, session: Session) -> AdminOrderPublic:
        row = session.exec(
            select(Order, User.email)
            .join(User, User.id == Order.user_id)
            .where(Order.id == order_id)
            .options(selectinload(Order.items))
        ).first()
        if not row:
            raise HTTPException(status_code=404, detail="Order not found")
        order, user_email = row

        if order.bobgo_shipment_id:
            raise HTTPException(
                status_code=400,
                detail="A shipment already exists for this order.",
            )

        shipment = await BobGoService.create_shipment(order, order.items)

        order.bobgo_shipment_id = str(shipment.get("id") or "") or None
        order.tracking_reference = shipment.get("tracking_reference")
        order.shipment_status = (
            shipment.get("status") or shipment.get("submission_status") or None
        )
        order.tracking_url = BobGoService.tracking_url(order.tracking_reference)
        order.updated_at = datetime.now(timezone.utc)
        session.add(order)
        session.commit()
        session.refresh(order)
        return OrderService._to_admin_public(order, user_email)

    @staticmethod
    async def list_admin_orders(
        session: Session,
        status: Optional[str] = None,
        q: Optional[str] = None,
        date_from: Optional[datetime] = None,
        date_to: Optional[datetime] = None,
        limit: int = 25,
        offset: int = 0,
    ) -> AdminOrderListResponse:
        def apply_filters(statement):
            statement = statement.join(User, User.id == Order.user_id)
            if status:
                statement = statement.where(Order.status == status)
            if q:
                term = q.strip()
                clauses = [
                    User.email.ilike(f"%{term}%"),
                    Order.paystack_reference.ilike(f"%{term}%"),
                    Order.tracking_reference.ilike(f"%{term}%"),
                ]
                # A bare number (optionally prefixed with '#') matches the order id.
                digits = term.lstrip("#")
                if digits.isdigit():
                    clauses.append(Order.id == int(digits))
                statement = statement.where(or_(*clauses))
            if date_from:
                statement = statement.where(Order.created_at >= date_from)
            if date_to:
                statement = statement.where(Order.created_at <= date_to)
            return statement

        total = int(
            session.exec(apply_filters(select(func.count(Order.id)))).one()
        )
        rows = session.exec(
            apply_filters(select(Order, User.email))
            .options(selectinload(Order.items))
            .order_by(Order.created_at.desc())
            .limit(limit)
            .offset(offset)
        ).all()
        return AdminOrderListResponse(
            items=[
                OrderService._to_admin_public(order, user_email)
                for order, user_email in rows
            ],
            total=total,
        )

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
        # Lock the order row so this status change can't interleave with a
        # concurrent payment confirmation (e.g. cancelling while a webhook
        # marks the order paid) and leave stock adjusted inconsistently.
        row = session.exec(
            select(Order, User.email)
            .join(User, User.id == Order.user_id)
            .where(Order.id == order_id)
            .options(selectinload(Order.items))
            .with_for_update(of=Order)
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

        # Cancelling an order whose payment was captured must return the
        # money. Refund first: if Paystack rejects it, the 502 aborts the
        # status change and the order stays as it was.
        refund_issued = (
            target_status == OrderStatus.cancelled.value
            and was_committed
            and bool(order.paystack_reference)
        )
        if refund_issued:
            await PaystackService.refund_transaction(order.paystack_reference)

        if will_be_committed and not was_committed:
            OrderService._adjust_stock(order, session, restock=False)
        elif was_committed and target_status == OrderStatus.cancelled.value:
            OrderService._adjust_stock(order, session, restock=True)

        order.status = target_status
        order.updated_at = datetime.now(timezone.utc)
        session.add(order)
        session.commit()
        session.refresh(order)

        if target_status == OrderStatus.shipped.value:
            await OrderService._send_lifecycle_email(order, session, kind="shipped")
        elif target_status == OrderStatus.cancelled.value:
            await OrderService._send_lifecycle_email(
                order, session, kind="cancelled", refunded=refund_issued
            )

        return OrderService._to_admin_public(order, user_email)

    @staticmethod
    async def cancel_order(
        user: UserPublic, order_id: int, session: Session
    ) -> OrderPublic:
        """Customer self-service cancellation, only while the order is still
        awaiting payment. If a payment does land afterwards (the cancel racing
        a slow confirmation), _fulfill_order refunds it instead of fulfilling."""
        order = session.exec(
            select(Order)
            .where(Order.id == order_id, Order.user_id == user.id)
            .options(selectinload(Order.items))
            .with_for_update(of=Order)
        ).first()
        if not order:
            raise HTTPException(status_code=404, detail="Order not found")
        if order.status != OrderStatus.pending.value:
            raise HTTPException(
                status_code=400,
                detail="Only orders still awaiting payment can be cancelled.",
            )

        order.status = OrderStatus.cancelled.value
        order.updated_at = datetime.now(timezone.utc)
        session.add(order)
        session.commit()
        session.refresh(order)

        await OrderService._send_lifecycle_email(
            order, session, kind="cancelled", refunded=False
        )
        return OrderService._to_public(order)
