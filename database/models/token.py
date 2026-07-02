from sqlmodel import SQLModel, Field, Relationship
from datetime import datetime, timezone
from database.models.user import User


class Token(SQLModel):
    access_token: str
    refresh_token: str


class RefreshToken(SQLModel, table=True):
    __tablename__ = "refresh_token"
    id: int | None = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="user.id")
    token: str = Field(unique=True, index=True)
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    expires_at: datetime
    user: User = Relationship(back_populates="refresh_tokens")
    revoked: bool = Field(default=False)
