from datetime import datetime, timezone
from typing import Optional

from sqlmodel import Field, SQLModel, UniqueConstraint


class ReviewBase(SQLModel):
    rating: int = Field(ge=1, le=5)
    title: Optional[str] = Field(default=None, max_length=120)
    body: str = Field(min_length=10, max_length=4000)


class Review(ReviewBase, table=True):
    __tablename__ = "review"
    __table_args__ = (
        UniqueConstraint("product_id", "user_id", name="uq_review_product_user"),
    )

    id: Optional[int] = Field(default=None, primary_key=True)
    product_id: int = Field(foreign_key="product.id", index=True)
    user_id: int = Field(foreign_key="user.id", index=True)
    # Reviews are pre-moderated: hidden until an admin approves them.
    is_approved: bool = Field(default=False)
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc),
    )


class ReviewCreate(ReviewBase):
    pass


class ReviewPublic(ReviewBase):
    id: int
    product_id: int
    reviewer_name: str
    created_at: datetime


class ReviewListResponse(SQLModel):
    items: list[ReviewPublic] = []
    total: int = 0
    average_rating: Optional[float] = None
    rating_counts: dict[int, int] = {}


class AdminReviewPublic(ReviewPublic):
    user_id: int
    user_email: str
    product_name: str
    product_slug: str
    is_approved: bool


class AdminReviewListResponse(SQLModel):
    items: list[AdminReviewPublic] = []
    total: int = 0
