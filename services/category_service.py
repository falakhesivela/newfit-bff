from fastapi import HTTPException
from sqlmodel import Session, select

from database.models import (
    Category,
    CategoryCreate,
    CategoryPublic,
    CategoryUpdate,
    Product,
)


class CategoryService:
    @staticmethod
    def _to_public(category: Category) -> CategoryPublic:
        return CategoryPublic(**category.model_dump())

    @staticmethod
    async def list_categories(session: Session) -> list[CategoryPublic]:
        categories = session.exec(
            select(Category).order_by(Category.sort_order, Category.name)
        ).all()
        return [CategoryService._to_public(category) for category in categories]

    @staticmethod
    async def get_category_by_slug(slug: str, session: Session) -> CategoryPublic:
        category = session.exec(select(Category).where(Category.slug == slug)).first()
        if not category:
            raise HTTPException(status_code=404, detail="Category not found")
        return CategoryService._to_public(category)

    @staticmethod
    async def get_category_by_id(category_id: int, session: Session) -> CategoryPublic:
        category = session.exec(select(Category).where(Category.id == category_id)).first()
        if not category:
            raise HTTPException(status_code=404, detail="Category not found")
        return CategoryService._to_public(category)

    @staticmethod
    async def create_category(
        category_create: CategoryCreate, session: Session
    ) -> CategoryPublic:
        existing = session.exec(
            select(Category).where(
                (Category.slug == category_create.slug)
                | (Category.name == category_create.name)
            )
        ).first()
        if existing:
            raise HTTPException(status_code=400, detail="Category already exists")

        category = Category(**category_create.model_dump())
        session.add(category)
        session.commit()
        session.refresh(category)
        return CategoryService._to_public(category)

    @staticmethod
    async def update_category(
        category_id: int, category_update: CategoryUpdate, session: Session
    ) -> CategoryPublic:
        category = session.exec(
            select(Category).where(Category.id == category_id)
        ).first()
        if not category:
            raise HTTPException(status_code=404, detail="Category not found")

        update_data = category_update.model_dump(exclude_unset=True)
        for key, value in update_data.items():
            setattr(category, key, value)

        session.add(category)
        session.commit()
        session.refresh(category)
        return CategoryService._to_public(category)

    @staticmethod
    async def delete_category(category_id: int, session: Session) -> None:
        category = session.exec(
            select(Category).where(Category.id == category_id)
        ).first()
        if not category:
            raise HTTPException(status_code=404, detail="Category not found")

        # Detach products from the category so deletion doesn't violate the FK;
        # products remain valid with no category assigned.
        products = session.exec(
            select(Product).where(Product.category_id == category_id)
        ).all()
        for product in products:
            product.category_id = None
            session.add(product)

        session.delete(category)
        session.commit()
