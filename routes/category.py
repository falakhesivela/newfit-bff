from fastapi import APIRouter, Depends, Response, status
from sqlmodel import Session

from database.models import CategoryCreate, CategoryPublic, CategoryUpdate
from database.models.user import UserPublic
from database.session import get_session
from dependencies.user import require_admin
from services.category_service import CategoryService

router = APIRouter(prefix="/categories", tags=["categories"])


@router.get("/", response_model=list[CategoryPublic])
async def list_categories(session: Session = Depends(get_session)):
    return await CategoryService.list_categories(session=session)


@router.get("/slug/{slug}", response_model=CategoryPublic)
async def get_category_by_slug(slug: str, session: Session = Depends(get_session)):
    return await CategoryService.get_category_by_slug(slug=slug, session=session)


@router.get("/{category_id}", response_model=CategoryPublic)
async def get_category(
    category_id: int, session: Session = Depends(get_session)
):
    return await CategoryService.get_category_by_id(
        category_id=category_id, session=session
    )


@router.post("/", response_model=CategoryPublic)
async def create_category(
    category: CategoryCreate,
    session: Session = Depends(get_session),
    current_user: UserPublic = Depends(require_admin),
):
    return await CategoryService.create_category(
        category_create=category, session=session
    )


@router.put("/{category_id}", response_model=CategoryPublic)
async def update_category(
    category_id: int,
    category: CategoryUpdate,
    session: Session = Depends(get_session),
    current_user: UserPublic = Depends(require_admin),
):
    return await CategoryService.update_category(
        category_id=category_id, category_update=category, session=session
    )


@router.delete("/{category_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_category(
    category_id: int,
    session: Session = Depends(get_session),
    current_user: UserPublic = Depends(require_admin),
):
    await CategoryService.delete_category(category_id=category_id, session=session)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
