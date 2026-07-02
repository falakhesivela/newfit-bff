from typing import Annotated

from fastapi import APIRouter, Depends
from fastapi.security import OAuth2PasswordRequestForm
from sqlmodel import Session

from database.models import UserCreate, UserPublic
from database.models.token import Token
from database.session import get_session
from dependencies.user import get_active_user
from services.auth_service import AuthService
from sqlmodel import SQLModel


class RefreshTokenRequest(SQLModel):
    refresh_token: str


router = APIRouter(
    prefix="/auth",
    tags=["auth"],
)


@router.post("/register", response_model=UserPublic)
async def register(user: UserCreate, session: Session = Depends(get_session)):
    """Register a new user"""
    return await AuthService.create_user(user, session)


@router.post("/login", response_model=Token)
async def login(
    form_data: Annotated[OAuth2PasswordRequestForm, Depends()],
    session: Session = Depends(get_session),
):
    """Login a user"""
    user = await AuthService.authenticate_user(
        form_data.username, form_data.password, session
    )
    return await AuthService.create_tokens(user.id, session)


@router.post("/refresh", response_model=Token)
async def refresh(
    body: RefreshTokenRequest,
    session: Session = Depends(get_session),
):
    """Refresh access token using a refresh token"""
    return await AuthService.refresh_access_token(body.refresh_token, session)


@router.post("/logout")
async def logout(
    body: RefreshTokenRequest,
    session: Session = Depends(get_session),
):
    """Revoke a refresh token"""
    return await AuthService.logout(body.refresh_token, session)


@router.get("/me", response_model=UserPublic, name="current user")
async def me(current_user: UserPublic = Depends(get_active_user)):
    """Get logged in user details"""
    return current_user
