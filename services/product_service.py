from datetime import datetime, timezone
from typing import Literal, Optional

from fastapi import HTTPException
from sqlalchemy import and_, case, cast, func, not_
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import selectinload
from sqlmodel import Session, col, select

from database.models import (
    Category,
    OrderItem,
    Product,
    ProductBadge,
    ProductCreate,
    ProductImage,
    ProductImagePublic,
    ProductPublic,
    ProductUpdate,
    ShopProductListResponse,
    ShopProductPublic,
)
from services.stock_utils import sync_stock_from_variants, total_stock


class ProductService:
    @staticmethod
    def effective_price_cents(product: Product) -> int:
        sale = product.sale_price_cents
        if sale is not None and sale < product.price_cents:
            return sale
        return product.price_cents

    @staticmethod
    def is_on_sale(product: Product) -> bool:
        sale = product.sale_price_cents
        return sale is not None and sale < product.price_cents

    @staticmethod
    def _validate_sale_price(
        price_cents: int, sale_price_cents: Optional[int]
    ) -> None:
        if sale_price_cents is None:
            return
        if sale_price_cents >= price_cents:
            raise HTTPException(
                status_code=400,
                detail="Sale price must be lower than the regular price.",
            )

    @staticmethod
    def _product_load_options():
        return (
            selectinload(Product.images),
            selectinload(Product.category),
        )

    @staticmethod
    def _primary_image_url(product: Product) -> Optional[str]:
        if not product.images:
            return None
        primary = next(
            (image for image in product.images if image.is_primary),
            product.images[0],
        )
        return primary.url

    @staticmethod
    def _to_shop_public(product: Product) -> ShopProductPublic:
        on_sale = ProductService.is_on_sale(product)
        return ShopProductPublic(
            id=product.id,
            slug=product.slug,
            name=product.name,
            price_cents=product.price_cents,
            sale_price_cents=product.sale_price_cents if on_sale else None,
            effective_price_cents=ProductService.effective_price_cents(product),
            is_on_sale=on_sale,
            currency=product.currency,
            category=product.category.name if product.category else None,
            colors=product.colors or [],
            badge=product.badge,
            description=product.description,
            details=product.details or [],
            materials=product.materials,
            sizes=product.sizes or ["One Size"],
            image=ProductService._primary_image_url(product),
            images=[
                ProductImagePublic(**image.model_dump()) for image in product.images
            ],
            stock=total_stock(product),
            variant_stock=dict(product.variant_stock or {}),
            is_active=product.is_active,
        )

    @staticmethod
    def _to_public(product: Product) -> ProductPublic:
        return ProductPublic(
            **product.model_dump(),
            images=[
                ProductImagePublic(**image.model_dump()) for image in product.images
            ],
        )

    @staticmethod
    def _validate_badge(badge: Optional[str]) -> None:
        if badge is None:
            return
        allowed = {item.value for item in ProductBadge}
        if badge not in allowed:
            raise HTTPException(
                status_code=400,
                detail=f"Invalid badge. Allowed values: {', '.join(sorted(allowed))}",
            )

    @staticmethod
    def _add_images(
        session: Session, product_id: int, images: list
    ) -> None:
        for image_data in images:
            session.add(
                ProductImage(product_id=product_id, **image_data.model_dump())
            )

    @staticmethod
    async def create_product(product: ProductCreate, session: Session):
        ProductService._validate_badge(product.badge)
        ProductService._validate_sale_price(
            product.price_cents, product.sale_price_cents
        )
        existing_product = session.exec(
            select(Product).where(
                (Product.name == product.name) | (Product.slug == product.slug)
            )
        ).first()
        if existing_product:
            raise HTTPException(status_code=400, detail="Product already exists")

        product_data = product.model_dump(exclude={"images"})
        db_product = Product(**product_data)
        sync_stock_from_variants(db_product)
        session.add(db_product)
        session.flush()

        ProductService._add_images(session, db_product.id, product.images)

        session.commit()
        session.refresh(db_product)

        product_with_images = session.exec(
            select(Product)
            .where(Product.id == db_product.id)
            .options(*ProductService._product_load_options())
        ).first()
        return ProductService._to_public(product_with_images)

    @staticmethod
    async def get_product(product_id: int, session: Session):
        product = session.exec(
            select(Product)
            .where(Product.id == product_id)
            .options(*ProductService._product_load_options())
        ).first()
        if not product:
            raise HTTPException(status_code=404, detail="Product not found")
        return ProductService._to_public(product)

    @staticmethod
    async def get_product_by_slug(slug: str, session: Session) -> ShopProductPublic:
        product = session.exec(
            select(Product)
            .where(Product.slug == slug, Product.is_active == True)  # noqa: E712
            .options(*ProductService._product_load_options())
        ).first()
        if not product:
            raise HTTPException(status_code=404, detail="Product not found")
        return ProductService._to_shop_public(product)

    @staticmethod
    async def get_shop_product(product_id: int, session: Session) -> ShopProductPublic:
        product = session.exec(
            select(Product)
            .where(Product.id == product_id, Product.is_active == True)  # noqa: E712
            .options(*ProductService._product_load_options())
        ).first()
        if not product:
            raise HTTPException(status_code=404, detail="Product not found")
        return ProductService._to_shop_public(product)

    @staticmethod
    def _effective_price_expr():
        """SQL expression for the charged price (sale price when valid)."""
        sale_valid = and_(
            Product.sale_price_cents.isnot(None),
            Product.sale_price_cents < Product.price_cents,
        )
        return case((sale_valid, Product.sale_price_cents), else_=Product.price_cents)

    @staticmethod
    async def list_products(
        session: Session,
        *,
        category_slug: Optional[str] = None,
        search: Optional[str] = None,
        sort: Literal["featured", "price_asc", "price_desc"] = "featured",
        is_active: bool = True,
        on_sale: Optional[bool] = None,
        min_price_cents: Optional[int] = None,
        max_price_cents: Optional[int] = None,
        size: Optional[str] = None,
        limit: Optional[int] = None,
        offset: int = 0,
    ) -> ShopProductListResponse:
        effective_price = ProductService._effective_price_expr()
        sale_condition = and_(
            Product.sale_price_cents.isnot(None),
            Product.sale_price_cents < Product.price_cents,
        )

        filters = [Product.is_active == is_active]

        if category_slug:
            normalized = category_slug.lower().replace(" ", "-")
            category = session.exec(
                select(Category).where(
                    (Category.slug == category_slug)
                    | (Category.slug == normalized)
                    | (Category.name == category_slug)
                )
            ).first()
            if not category:
                return ShopProductListResponse(limit=limit, offset=offset)
            filters.append(Product.category_id == category.id)

        if search:
            filters.append(col(Product.name).ilike(f"%{search}%"))
        if on_sale is True:
            filters.append(sale_condition)
        elif on_sale is False:
            filters.append(not_(sale_condition))
        if min_price_cents is not None:
            filters.append(effective_price >= min_price_cents)
        if max_price_cents is not None:
            filters.append(effective_price <= max_price_cents)
        if size:
            filters.append(cast(Product.sizes, JSONB).contains([size]))

        total = int(
            session.exec(select(func.count(Product.id)).where(*filters)).one()
        )

        statement = (
            select(Product)
            .where(*filters)
            .options(*ProductService._product_load_options())
        )
        if sort == "price_asc":
            statement = statement.order_by(effective_price.asc(), Product.id.asc())
        elif sort == "price_desc":
            statement = statement.order_by(effective_price.desc(), Product.id.asc())
        else:
            statement = statement.order_by(
                Product.created_at.desc(), Product.id.desc()
            )

        if offset:
            statement = statement.offset(offset)
        if limit is not None:
            statement = statement.limit(limit)

        products = session.exec(statement).all()
        return ShopProductListResponse(
            items=[ProductService._to_shop_public(product) for product in products],
            total=total,
            limit=limit,
            offset=offset,
        )

    @staticmethod
    async def update_product(
        product_id: int, product_update: ProductUpdate, session: Session
    ):
        if product_update.badge is not None:
            ProductService._validate_badge(product_update.badge)

        db_product = session.exec(
            select(Product)
            .where(Product.id == product_id)
            .options(*ProductService._product_load_options())
        ).first()
        if not db_product:
            raise HTTPException(status_code=404, detail="Product not found")

        update_data = product_update.model_dump(
            exclude_unset=True, exclude={"images"}
        )
        # Snapshot inventory so a restock (0 -> >0) can trigger stock alerts.
        prev_stock = db_product.stock or 0
        prev_variant_stock = dict(db_product.variant_stock or {})
        next_price = update_data.get("price_cents", db_product.price_cents)
        next_sale = (
            update_data["sale_price_cents"]
            if "sale_price_cents" in update_data
            else db_product.sale_price_cents
        )
        ProductService._validate_sale_price(next_price, next_sale)

        for key, value in update_data.items():
            setattr(db_product, key, value)

        if "variant_stock" in update_data:
            sync_stock_from_variants(db_product)

        db_product.updated_at = datetime.now(timezone.utc)

        if product_update.images is not None:
            # Replace via the relationship so delete-orphan stays consistent.
            # session.delete() on collection members leaves deleted instances
            # attached and breaks the subsequent session.add(db_product).
            db_product.images.clear()
            for image_data in product_update.images:
                db_product.images.append(
                    ProductImage(**image_data.model_dump())
                )

        session.add(db_product)
        session.commit()
        session.refresh(db_product)

        # Best-effort back-in-stock notifications; never block the save.
        try:
            from services.stock_alert_service import StockAlertService

            await StockAlertService.notify_restock(
                product=db_product,
                prev_stock=prev_stock,
                prev_variant_stock=prev_variant_stock,
                session=session,
            )
        except Exception:  # noqa: BLE001 - notifications must not break updates
            pass

        product_with_images = session.exec(
            select(Product)
            .where(Product.id == db_product.id)
            .options(*ProductService._product_load_options())
        ).first()
        return ProductService._to_public(product_with_images)

    @staticmethod
    async def list_admin_products(
        session: Session,
        is_active: Optional[bool] = None,
    ) -> list[ProductPublic]:
        statement = select(Product).options(*ProductService._product_load_options())
        if is_active is not None:
            statement = statement.where(Product.is_active == is_active)
        statement = statement.order_by(Product.updated_at.desc())
        products = session.exec(statement).all()
        return [ProductService._to_public(product) for product in products]

    @staticmethod
    async def delete_product(product_id: int, session: Session) -> bool:
        """Delete a product, or soft-delete (deactivate) it if it has order history.

        Returns True when the product was deactivated instead of hard-deleted, so
        historical orders that reference it stay intact.
        """
        db_product = session.exec(select(Product).where(Product.id == product_id)).first()

        if not db_product:
            raise HTTPException(status_code=404, detail="Product not found")

        has_orders = session.exec(
            select(OrderItem.id).where(OrderItem.product_id == product_id)
        ).first()

        if has_orders:
            db_product.is_active = False
            db_product.updated_at = datetime.now(timezone.utc)
            session.add(db_product)
            session.commit()
            return True

        session.delete(db_product)
        session.commit()
        return False
