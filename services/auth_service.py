from datetime import datetime, timedelta, timezone
from typing import Optional

from database.models import User, UserCreate, UserPublic
from sqlmodel import Session, select
from fastapi import HTTPException
from utils.password_hashing import hash_password, verify_password
from utils.tokens import create_access_token, create_refresh_token
from database.models.token import RefreshToken, Token
from jose import JWTError, jwt
import os
from dotenv import load_dotenv

load_dotenv()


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
