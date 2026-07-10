from fastapi import HTTPException
from typing import Optional
from sqlalchemy.orm import selectinload
from sqlmodel import Session, select

from database.models import CartItem, CartItemCreate, CartItemPublic, CartItemUpdate, Product
from database.models.user import UserPublic
from services.product_service import ProductService
from services.stock_utils import get_variant_stock, has_variant_stock


class CartService:
    @staticmethod
    def _to_public(cart_item: CartItem) -> CartItemPublic:
        return CartItemPublic(
            id=cart_item.id,
            product_id=cart_item.product_id,
            size=cart_item.size,
            color=cart_item.color,
            quantity=cart_item.quantity,
            product=ProductService._to_shop_public(cart_item.product)
            if cart_item.product
            else None,
        )

    @staticmethod
    def _load_product(product_id: int, session: Session) -> Product:
        product = session.exec(
            select(Product)
            .where(Product.id == product_id)
            .options(*ProductService._product_load_options())
        ).first()
        if not product:
            raise HTTPException(status_code=404, detail="Product not found")
        return product

    @staticmethod
    def _normalize_color(color: Optional[str]) -> str:
        return color or ""

    @staticmethod
    def _validate_size(product: Product, size: str) -> None:
        sizes = product.sizes or ["One Size"]
        if size not in sizes:
            raise HTTPException(
                status_code=400,
                detail=f"Invalid size '{size}'. Available sizes: {', '.join(sizes)}",
            )

    @staticmethod
    def _validate_color(product: Product, color: str) -> None:
        colors = product.colors or []
        if not colors:
            if color:
                raise HTTPException(
                    status_code=400,
                    detail="This product does not have color options.",
                )
            return
        if color not in colors:
            raise HTTPException(
                status_code=400,
                detail=(
                    f"Invalid color '{color}'. "
                    f"Available colors: {', '.join(colors)}"
                ),
            )

    @staticmethod
    def _variant_qty_in_cart(
        user_id: int,
        product_id: int,
        size: str,
        color: str,
        session: Session,
        *,
        exclude_cart_item_id: Optional[int] = None,
    ) -> int:
        items = session.exec(
            select(CartItem).where(
                CartItem.user_id == user_id,
                CartItem.product_id == product_id,
                CartItem.size == size,
                CartItem.color == color,
            )
        ).all()
        return sum(
            item.quantity
            for item in items
            if exclude_cart_item_id is None or item.id != exclude_cart_item_id
        )

    @staticmethod
    def _product_qty_in_cart(
        user_id: int,
        product_id: int,
        session: Session,
        *,
        exclude_cart_item_id: Optional[int] = None,
    ) -> int:
        items = session.exec(
            select(CartItem).where(
                CartItem.user_id == user_id,
                CartItem.product_id == product_id,
            )
        ).all()
        return sum(
            item.quantity
            for item in items
            if exclude_cart_item_id is None or item.id != exclude_cart_item_id
        )

    @staticmethod
    def _ensure_stock(
        product: Product,
        requested_total: int,
        *,
        size: str,
        color: str,
    ) -> None:
        available = get_variant_stock(product, size, color)
        if available < requested_total:
            raise HTTPException(status_code=400, detail="Insufficient stock")

    @staticmethod
    def _cart_qty_for_stock_check(
        user_id: int,
        product_id: int,
        size: str,
        color: str,
        product: Product,
        session: Session,
        *,
        exclude_cart_item_id: Optional[int] = None,
    ) -> int:
        if has_variant_stock(product):
            return CartService._variant_qty_in_cart(
                user_id,
                product_id,
                size,
                color,
                session,
                exclude_cart_item_id=exclude_cart_item_id,
            )
        return CartService._product_qty_in_cart(
            user_id,
            product_id,
            session,
            exclude_cart_item_id=exclude_cart_item_id,
        )
    @staticmethod
    async def list_cart_items(
        user: UserPublic, session: Session
    ) -> list[CartItemPublic]:
        items = session.exec(
            select(CartItem)
            .where(CartItem.user_id == user.id)
            .options(
                selectinload(CartItem.product).selectinload(Product.images),
                selectinload(CartItem.product).selectinload(Product.category),
            )
        ).all()
        return [CartService._to_public(item) for item in items]

    @staticmethod
    async def add_item(
        user: UserPublic, item_create: CartItemCreate, session: Session
    ) -> CartItemPublic:
        product = CartService._load_product(item_create.product_id, session)
        CartService._validate_size(product, item_create.size)
        color = CartService._normalize_color(item_create.color)
        CartService._validate_color(product, color)

        if not product.is_active:
            raise HTTPException(status_code=400, detail="Product is not available")

        existing = session.exec(
            select(CartItem).where(
                CartItem.user_id == user.id,
                CartItem.product_id == item_create.product_id,
                CartItem.size == item_create.size,
                CartItem.color == color,
            )
        ).first()

        current_total = CartService._cart_qty_for_stock_check(
            user.id,
            item_create.product_id,
            item_create.size,
            color,
            product,
            session,
        )
        new_total = current_total + item_create.quantity
        CartService._ensure_stock(
            product, new_total, size=item_create.size, color=color
        )

        if existing:
            existing.quantity = existing.quantity + item_create.quantity
            session.add(existing)
            session.commit()
            session.refresh(existing)
            cart_item = session.exec(
                select(CartItem)
                .where(CartItem.id == existing.id)
                .options(
                    selectinload(CartItem.product).selectinload(Product.images),
                    selectinload(CartItem.product).selectinload(Product.category),
                )
            ).first()
            return CartService._to_public(cart_item)

        cart_item = CartItem(
            user_id=user.id,
            product_id=item_create.product_id,
            size=item_create.size,
            color=color,
            quantity=item_create.quantity,
        )
        session.add(cart_item)
        session.commit()
        session.refresh(cart_item)

        loaded_item = session.exec(
            select(CartItem)
            .where(CartItem.id == cart_item.id)
            .options(
                selectinload(CartItem.product).selectinload(Product.images),
                selectinload(CartItem.product).selectinload(Product.category),
            )
        ).first()
        return CartService._to_public(loaded_item)

    @staticmethod
    async def update_item(
        user: UserPublic,
        cart_item_id: int,
        item_update: CartItemUpdate,
        session: Session,
    ) -> CartItemPublic:
        cart_item = session.exec(
            select(CartItem)
            .where(CartItem.id == cart_item_id, CartItem.user_id == user.id)
            .options(
                selectinload(CartItem.product).selectinload(Product.images),
                selectinload(CartItem.product).selectinload(Product.category),
            )
        ).first()
        if not cart_item:
            raise HTTPException(status_code=404, detail="Cart item not found")

        product = cart_item.product
        if not product.is_active:
            raise HTTPException(status_code=400, detail="Product is not available")

        other_qty = CartService._cart_qty_for_stock_check(
            user.id,
            cart_item.product_id,
            cart_item.size,
            cart_item.color or "",
            product,
            session,
            exclude_cart_item_id=cart_item.id,
        )
        CartService._ensure_stock(
            product,
            other_qty + item_update.quantity,
            size=cart_item.size,
            color=cart_item.color or "",
        )

        cart_item.quantity = item_update.quantity
        session.add(cart_item)
        session.commit()
        session.refresh(cart_item)
        return CartService._to_public(cart_item)

    @staticmethod
    async def remove_item(
        user: UserPublic, cart_item_id: int, session: Session
    ) -> None:
        cart_item = session.exec(
            select(CartItem).where(
                CartItem.id == cart_item_id, CartItem.user_id == user.id
            )
        ).first()
        if not cart_item:
            raise HTTPException(status_code=404, detail="Cart item not found")

        session.delete(cart_item)
        session.commit()

    @staticmethod
    async def clear_cart_for_user(user_id: int, session: Session) -> None:
        items = session.exec(
            select(CartItem).where(CartItem.user_id == user_id)
        ).all()
        for item in items:
            session.delete(item)
        session.commit()

    @staticmethod
    async def clear_cart(user: UserPublic, session: Session) -> None:
        await CartService.clear_cart_for_user(user.id, session)
