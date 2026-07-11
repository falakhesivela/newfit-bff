from typing import Optional

from fastapi import HTTPException
from sqlalchemy import func
from sqlmodel import Session, select

from database.models import (
    AdminReviewListResponse,
    AdminReviewPublic,
    Order,
    OrderItem,
    Product,
    Review,
    ReviewCreate,
    ReviewListResponse,
    ReviewPublic,
    User,
    UserPublic,
)

# Order statuses that make a customer a verified purchaser.
PURCHASED_STATUSES = ("paid", "shipped", "delivered")


def _reviewer_name(user: User) -> str:
    """'Naledi M.' style display name; falls back to the email local part."""
    name = (user.full_name or "").strip()
    if name:
        parts = name.split()
        first = parts[0]
        if len(parts) > 1 and parts[-1]:
            return f"{first} {parts[-1][0].upper()}."
        return first
    return user.email.split("@")[0]


class ReviewService:
    @staticmethod
    def _to_public(review: Review, user: User) -> ReviewPublic:
        return ReviewPublic(
            id=review.id,
            product_id=review.product_id,
            rating=review.rating,
            title=review.title,
            body=review.body,
            reviewer_name=_reviewer_name(user),
            created_at=review.created_at,
        )

    @staticmethod
    async def list_product_reviews(
        product_id: int,
        session: Session,
        limit: int = 10,
        offset: int = 0,
    ) -> ReviewListResponse:
        base_filters = [
            Review.product_id == product_id,
            Review.is_approved == True,  # noqa: E712
        ]
        total = int(
            session.exec(select(func.count(Review.id)).where(*base_filters)).one()
        )
        average = session.exec(
            select(func.avg(Review.rating)).where(*base_filters)
        ).one()
        count_rows = session.exec(
            select(Review.rating, func.count(Review.id))
            .where(*base_filters)
            .group_by(Review.rating)
        ).all()
        rows = session.exec(
            select(Review, User)
            .join(User, User.id == Review.user_id)
            .where(*base_filters)
            .order_by(Review.created_at.desc())
            .limit(limit)
            .offset(offset)
        ).all()
        return ReviewListResponse(
            items=[
                ReviewService._to_public(review, user) for review, user in rows
            ],
            total=total,
            average_rating=round(float(average), 2) if average is not None else None,
            rating_counts={int(rating): int(count) for rating, count in count_rows},
        )

    @staticmethod
    async def list_featured_reviews(
        session: Session, limit: int = 3
    ) -> list[ReviewPublic]:
        """Best recent approved reviews across the store (home page)."""
        rows = session.exec(
            select(Review, User)
            .join(User, User.id == Review.user_id)
            .where(Review.is_approved == True)  # noqa: E712
            .order_by(Review.rating.desc(), Review.created_at.desc())
            .limit(limit)
        ).all()
        return [ReviewService._to_public(review, user) for review, user in rows]

    @staticmethod
    async def create_review(
        product_id: int,
        user: UserPublic,
        data: ReviewCreate,
        session: Session,
    ) -> ReviewPublic:
        product = session.get(Product, product_id)
        if not product or not product.is_active:
            raise HTTPException(status_code=404, detail="Product not found")

        purchased = session.exec(
            select(OrderItem.id)
            .join(Order, Order.id == OrderItem.order_id)
            .where(
                Order.user_id == user.id,
                Order.status.in_(PURCHASED_STATUSES),
                OrderItem.product_id == product_id,
            )
            .limit(1)
        ).first()
        if not purchased:
            raise HTTPException(
                status_code=403,
                detail="Only customers who bought this product can review it.",
            )

        existing = session.exec(
            select(Review).where(
                Review.product_id == product_id, Review.user_id == user.id
            )
        ).first()
        if existing:
            raise HTTPException(
                status_code=409, detail="You have already reviewed this product."
            )

        review = Review(
            product_id=product_id,
            user_id=user.id,
            rating=data.rating,
            title=data.title,
            body=data.body,
        )
        session.add(review)
        session.commit()
        session.refresh(review)
        db_user = session.get(User, user.id)
        return ReviewService._to_public(review, db_user)

    # --- admin -----------------------------------------------------------------
    @staticmethod
    def _to_admin_public(
        review: Review, user: User, product: Product
    ) -> AdminReviewPublic:
        return AdminReviewPublic(
            id=review.id,
            product_id=review.product_id,
            rating=review.rating,
            title=review.title,
            body=review.body,
            reviewer_name=_reviewer_name(user),
            created_at=review.created_at,
            user_id=review.user_id,
            user_email=user.email,
            product_name=product.name,
            product_slug=product.slug,
            is_approved=review.is_approved,
        )

    @staticmethod
    async def list_admin_reviews(
        session: Session,
        status: Optional[str] = None,
        limit: int = 25,
        offset: int = 0,
    ) -> AdminReviewListResponse:
        filters = []
        if status == "pending":
            filters.append(Review.is_approved == False)  # noqa: E712
        elif status == "approved":
            filters.append(Review.is_approved == True)  # noqa: E712

        total = int(
            session.exec(select(func.count(Review.id)).where(*filters)).one()
        )
        rows = session.exec(
            select(Review, User, Product)
            .join(User, User.id == Review.user_id)
            .join(Product, Product.id == Review.product_id)
            .where(*filters)
            .order_by(Review.created_at.desc())
            .limit(limit)
            .offset(offset)
        ).all()
        return AdminReviewListResponse(
            items=[
                ReviewService._to_admin_public(review, user, product)
                for review, user, product in rows
            ],
            total=total,
        )

    @staticmethod
    async def approve_review(review_id: int, session: Session) -> AdminReviewPublic:
        review = session.get(Review, review_id)
        if not review:
            raise HTTPException(status_code=404, detail="Review not found")
        review.is_approved = True
        session.add(review)
        session.commit()
        session.refresh(review)
        user = session.get(User, review.user_id)
        product = session.get(Product, review.product_id)
        return ReviewService._to_admin_public(review, user, product)

    @staticmethod
    async def delete_review(review_id: int, session: Session) -> None:
        review = session.get(Review, review_id)
        if not review:
            raise HTTPException(status_code=404, detail="Review not found")
        session.delete(review)
        session.commit()
