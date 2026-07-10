from fastapi import HTTPException
from sqlalchemy.orm import selectinload
from sqlmodel import Session, select

from database.models import (
    Product,
    WishlistItem,
    WishlistItemPublic,
)
from database.models.user import UserPublic
from services.product_service import ProductService


# Eager-load the product (and its images/category) from a WishlistItem root.
def _product_options():
    return (
        selectinload(WishlistItem.product).selectinload(Product.images),
        selectinload(WishlistItem.product).selectinload(Product.category),
    )


class WishlistService:
    @staticmethod
    def _to_public(item: WishlistItem) -> WishlistItemPublic:
        return WishlistItemPublic(
            id=item.id,
            product_id=item.product_id,
            product=ProductService._to_shop_public(item.product)
            if item.product
            else None,
        )

    @staticmethod
    def _load_with_product(
        item_id: int, session: Session
    ) -> WishlistItem:
        return session.exec(
            select(WishlistItem)
            .where(WishlistItem.id == item_id)
            .options(*_product_options())
        ).first()

    @staticmethod
    async def list_items(
        user: UserPublic, session: Session
    ) -> list[WishlistItemPublic]:
        items = session.exec(
            select(WishlistItem)
            .where(WishlistItem.user_id == user.id)
            .options(*_product_options())
            .order_by(WishlistItem.created_at.desc())
        ).all()
        return [WishlistService._to_public(item) for item in items]

    @staticmethod
    async def add_item(
        user: UserPublic, product_id: int, session: Session
    ) -> WishlistItemPublic:
        product = session.exec(
            select(Product).where(Product.id == product_id)
        ).first()
        if not product:
            raise HTTPException(status_code=404, detail="Product not found")
        if not product.is_active:
            raise HTTPException(status_code=400, detail="Product is not available")

        existing = session.exec(
            select(WishlistItem).where(
                WishlistItem.user_id == user.id,
                WishlistItem.product_id == product_id,
            )
        ).first()
        if existing:
            # Adding an already-saved product is a no-op (idempotent toggle).
            loaded = WishlistService._load_with_product(existing.id, session)
            return WishlistService._to_public(loaded)

        item = WishlistItem(user_id=user.id, product_id=product_id)
        session.add(item)
        session.commit()
        session.refresh(item)

        loaded = WishlistService._load_with_product(item.id, session)
        return WishlistService._to_public(loaded)

    @staticmethod
    async def remove_item(
        user: UserPublic, product_id: int, session: Session
    ) -> None:
        item = session.exec(
            select(WishlistItem).where(
                WishlistItem.user_id == user.id,
                WishlistItem.product_id == product_id,
            )
        ).first()
        # Removing something not saved is a no-op (idempotent).
        if item:
            session.delete(item)
            session.commit()
