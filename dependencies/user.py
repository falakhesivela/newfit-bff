from auth2scheme.auth2scheme import oauth2_scheme
from fastapi import Depends, HTTPException, status
from database.models import User, UserPublic
from utils.tokens import verify_token
from database.session import get_session
from sqlmodel import Session, select


async def get_current_user(
    token: str = Depends(oauth2_scheme), session: Session = Depends(get_session)
) -> UserPublic:
    payload = verify_token(token)
    user = session.exec(select(User).where(User.id == int(payload["sub"]))).first()
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found"
        )
    return UserPublic(**user.model_dump())


async def get_active_user(
    current_user: UserPublic = Depends(get_current_user),
) -> UserPublic:
    if not current_user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Inactive user"
        )
    return current_user


async def require_admin(
    current_user: UserPublic = Depends(get_active_user),
) -> UserPublic:
    if not current_user.is_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="Admin required"
        )
    return current_user
