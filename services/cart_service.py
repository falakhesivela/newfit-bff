from fastapi import HTTPException
from sqlalchemy.orm import selectinload
from sqlmodel import Session, select

from database.models import CartItem, CartItemCreate, CartItemPublic, CartItemUpdate, Product
from database.models.user import UserPublic
from services.product_service import ProductService


class CartService:
    @staticmethod
    def _to_public(cart_item: CartItem) -> CartItemPublic:
        return CartItemPublic(
            id=cart_item.id,
            product_id=cart_item.product_id,
            size=cart_item.size,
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
    def _validate_size(product: Product, size: str) -> None:
        sizes = product.sizes or ["One Size"]
        if size not in sizes:
            raise HTTPException(
                status_code=400,
                detail=f"Invalid size '{size}'. Available sizes: {', '.join(sizes)}",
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

        if not product.is_active:
            raise HTTPException(status_code=400, detail="Product is not available")
        if product.stock < item_create.quantity:
            raise HTTPException(status_code=400, detail="Insufficient stock")

        existing = session.exec(
            select(CartItem).where(
                CartItem.user_id == user.id,
                CartItem.product_id == item_create.product_id,
                CartItem.size == item_create.size,
            )
        ).first()

        if existing:
            new_quantity = existing.quantity + item_create.quantity
            if product.stock < new_quantity:
                raise HTTPException(status_code=400, detail="Insufficient stock")
            existing.quantity = new_quantity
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
        if product.stock < item_update.quantity:
            raise HTTPException(status_code=400, detail="Insufficient stock")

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
