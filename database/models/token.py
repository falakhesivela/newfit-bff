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


class PasswordResetToken(SQLModel, table=True):
    """Single-use, short-lived reset token. Only the SHA-256 of the raw token
    is stored; the raw value goes out by email."""

    __tablename__ = "password_reset_token"
    id: int | None = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="user.id", index=True)
    token_hash: str = Field(unique=True, index=True, max_length=64)
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    expires_at: datetime
    used: bool = Field(default=False)
