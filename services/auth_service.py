import hashlib
import secrets
from datetime import datetime, timedelta, timezone
from typing import Optional

from database.models import User, UserCreate, UserPublic
from sqlmodel import Session, select
from fastapi import HTTPException
from utils.password_hashing import hash_password, verify_password
from utils.tokens import create_access_token, create_refresh_token
from database.models.token import PasswordResetToken, RefreshToken, Token
from services.email_service import EmailService
from jose import JWTError, jwt
import os
from dotenv import load_dotenv

load_dotenv()

RESET_TOKEN_TTL_MINUTES = 60


class AuthService:

    @staticmethod
    async def authenticate_user(email: str, password: str, session: Session):
        user = session.exec(select(User).where(User.email == email)).first()
        if not user:
            raise HTTPException(status_code=401, detail="Invalid credentials")
        # A guest ("shadow") account has no password set and cannot be logged
        # into until it is claimed via registration.
        if not user.hashed_password:
            raise HTTPException(status_code=401, detail="Invalid credentials")
        if not verify_password(password, user.hashed_password):
            raise HTTPException(status_code=401, detail="Invalid credentials")

        return UserPublic(**user.model_dump())

    @staticmethod
    async def get_or_create_guest_user(
        email: str, full_name: Optional[str], session: Session
    ) -> User:
        """Find-or-create a passwordless user for a guest checkout. If a real
        (or previous guest) account already uses this email, the order simply
        attaches to it so order history is preserved when they log in later."""
        email = email.strip().lower()
        user = session.exec(select(User).where(User.email == email)).first()
        if user:
            if full_name and not user.full_name:
                user.full_name = full_name
                session.add(user)
                session.commit()
                session.refresh(user)
            return user

        user = User(
            email=email,
            full_name=full_name,
            is_admin=False,
            is_active=True,
            hashed_password="",
        )
        session.add(user)
        session.commit()
        session.refresh(user)
        return user

    @staticmethod
    async def create_user(user_create: UserCreate, session: Session):
        try:
            hashed_password = hash_password(user_create.password)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

        existing_user = session.exec(
            select(User).where(User.email == user_create.email)
        ).first()

        if existing_user:
            # Allow claiming a passwordless guest account created at checkout:
            # set the password and (optionally) name instead of erroring, so the
            # shopper inherits their guest order history.
            if existing_user.hashed_password:
                raise HTTPException(status_code=400, detail="User already exists")

            existing_user.hashed_password = hashed_password
            if user_create.full_name:
                existing_user.full_name = user_create.full_name
            existing_user.is_active = True
            session.add(existing_user)
            session.commit()
            session.refresh(existing_user)
            return UserPublic(**existing_user.model_dump())

        user_dict = user_create.model_dump(exclude={"password"})
        user_dict["is_admin"] = False
        user = User(**user_dict, hashed_password=hashed_password)
        session.add(user)
        session.commit()
        session.refresh(user)
        return UserPublic(
            id=user.id,
            email=user.email,
            full_name=user.full_name,
            is_admin=user.is_admin,
            is_active=user.is_active,
            created_at=user.created_at,
        )

    @staticmethod
    def _as_utc(value: datetime) -> datetime:
        if value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc)

    @staticmethod
    async def create_tokens(user_id: int, session: Session) -> Token:
        access_token = create_access_token({"sub": str(user_id)})
        refresh_token = create_refresh_token({"sub": str(user_id)})
        expires_at = datetime.now(timezone.utc) + timedelta(
            minutes=int(os.getenv("REFRESH_TOKEN_EXPIRE_MINUTES", "10080"))
        )
        session.add(
            RefreshToken(
                user_id=user_id,
                token=refresh_token,
                expires_at=expires_at,
            )
        )
        session.commit()
        return Token(access_token=access_token, refresh_token=refresh_token)

    @staticmethod
    async def revoke_refresh_token(token: str, session: Session):
        refresh_token = session.exec(
            select(RefreshToken).where(RefreshToken.token == token)
        ).first()
        if not refresh_token:
            raise HTTPException(status_code=401, detail="Invalid refresh token")

        refresh_token.revoked = True
        session.add(refresh_token)
        session.commit()

    @staticmethod
    async def refresh_access_token(refresh_token: str, session: Session):
        db_refresh_token = session.exec(
            select(RefreshToken).where(RefreshToken.token == refresh_token)
        ).first()

        if not db_refresh_token:
            raise HTTPException(status_code=401, detail="Invalid refresh token")

        if db_refresh_token.revoked:
            raise HTTPException(status_code=401, detail="Refresh token revoked")

        if AuthService._as_utc(db_refresh_token.expires_at) < datetime.now(timezone.utc):
            raise HTTPException(status_code=401, detail="Refresh token expired")
        try:
            decoded_token = jwt.decode(
                refresh_token,
                os.getenv("SECRET_KEY"),
                algorithms=[os.getenv("ALGORITHM")],
            )
            if decoded_token["type"] != "refresh":
                raise HTTPException(status_code=401, detail="Invalid refresh token")
            if decoded_token["exp"] < datetime.now(timezone.utc).timestamp():
                raise HTTPException(status_code=401, detail="Refresh token expired")
            if int(decoded_token["sub"]) != db_refresh_token.user_id:
                raise HTTPException(status_code=401, detail="Invalid refresh token")

        except JWTError as exc:
            raise HTTPException(
                status_code=401, detail="Invalid refresh token"
            ) from exc
        db_refresh_token.revoked = True
        session.add(db_refresh_token)
        session.commit()
        return await AuthService.create_tokens(db_refresh_token.user_id, session)

    @staticmethod
    async def logout(refresh_token: str, session: Session):
        await AuthService.revoke_refresh_token(refresh_token, session)
        return {"message": "Logged out successfully"}

    # --- password reset --------------------------------------------------------
    @staticmethod
    def _revoke_all_refresh_tokens(user_id: int, session: Session) -> None:
        tokens = session.exec(
            select(RefreshToken).where(
                RefreshToken.user_id == user_id,
                RefreshToken.revoked == False,  # noqa: E712
            )
        ).all()
        for token in tokens:
            token.revoked = True
            session.add(token)

    @staticmethod
    async def request_password_reset(email: str, session: Session) -> None:
        """Issue a reset token and email it. Silently does nothing for unknown
        emails so the endpoint can't be used to probe which accounts exist."""
        user = session.exec(
            select(User).where(User.email == email.strip().lower())
        ).first()
        if not user or not user.is_active:
            return

        # One live token per user: invalidate any earlier unused ones.
        previous = session.exec(
            select(PasswordResetToken).where(
                PasswordResetToken.user_id == user.id,
                PasswordResetToken.used == False,  # noqa: E712
            )
        ).all()
        for token in previous:
            token.used = True
            session.add(token)

        raw_token = secrets.token_urlsafe(32)
        session.add(
            PasswordResetToken(
                user_id=user.id,
                token_hash=hashlib.sha256(raw_token.encode()).hexdigest(),
                expires_at=datetime.now(timezone.utc)
                + timedelta(minutes=RESET_TOKEN_TTL_MINUTES),
            )
        )
        session.commit()

        frontend = (
            os.getenv("PUBLIC_FRONTEND_URL", "").strip().rstrip("/")
            or "http://localhost:3000"
        )
        reset_link = f"{frontend}/reset-password?token={raw_token}"
        await EmailService.send(
            to=user.email,
            subject="Reset your password",
            text=(
                "We received a request to reset your password.\n\n"
                f"Reset it here (link expires in {RESET_TOKEN_TTL_MINUTES} minutes):\n"
                f"{reset_link}\n\n"
                "If you didn't request this, you can safely ignore this email."
            ),
            html=(
                '<div style="font-family:Helvetica,Arial,sans-serif;max-width:560px;'
                'margin:0 auto;color:#1a1a1a">'
                '<h1 style="font-size:20px">Reset your password</h1>'
                "<p>We received a request to reset your password. The link expires in "
                f"{RESET_TOKEN_TTL_MINUTES} minutes.</p>"
                f'<p style="margin:24px 0"><a href="{reset_link}" '
                'style="background:#1a1a1a;color:#fff;padding:12px 24px;'
                'text-decoration:none">Choose a new password</a></p>'
                '<p style="color:#888;font-size:12px">If you didn\'t request this, '
                "ignore this email — your password is unchanged.</p></div>"
            ),
        )

    @staticmethod
    async def reset_password(
        token: str, new_password: str, session: Session
    ) -> None:
        token_hash = hashlib.sha256(token.encode()).hexdigest()
        reset = session.exec(
            select(PasswordResetToken).where(
                PasswordResetToken.token_hash == token_hash
            )
        ).first()
        if (
            not reset
            or reset.used
            or AuthService._as_utc(reset.expires_at) < datetime.now(timezone.utc)
        ):
            raise HTTPException(
                status_code=400,
                detail="This reset link is invalid or has expired. Request a new one.",
            )

        user = session.get(User, reset.user_id)
        if not user or not user.is_active:
            raise HTTPException(
                status_code=400,
                detail="This reset link is invalid or has expired. Request a new one.",
            )

        try:
            user.hashed_password = hash_password(new_password)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        reset.used = True
        session.add(user)
        session.add(reset)
        # A password reset signs the account out everywhere.
        AuthService._revoke_all_refresh_tokens(user.id, session)
        session.commit()

    # --- profile ---------------------------------------------------------------
    @staticmethod
    async def update_profile(
        user_id: int, full_name: Optional[str], session: Session
    ) -> UserPublic:
        user = session.get(User, user_id)
        if not user:
            raise HTTPException(status_code=404, detail="User not found")
        if full_name is not None:
            user.full_name = full_name.strip() or None
        session.add(user)
        session.commit()
        session.refresh(user)
        return UserPublic(**user.model_dump())

    @staticmethod
    async def change_password(
        user_id: int,
        current_password: str,
        new_password: str,
        session: Session,
    ) -> None:
        user = session.get(User, user_id)
        if not user:
            raise HTTPException(status_code=404, detail="User not found")
        if not user.hashed_password or not verify_password(
            current_password, user.hashed_password
        ):
            raise HTTPException(
                status_code=400, detail="Current password is incorrect."
            )
        try:
            user.hashed_password = hash_password(new_password)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        session.add(user)
        # Sign out other sessions; the current one keeps its access token and
        # will re-authenticate on the next login.
        AuthService._revoke_all_refresh_tokens(user.id, session)
        session.commit()
