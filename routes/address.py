from fastapi import APIRouter, Depends
from sqlmodel import Session

from database.models.address import (
    UserAddressCreate,
    UserAddressPublic,
    UserAddressUpdate,
)
from database.models.user import UserPublic
from database.session import get_session
from dependencies.user import get_active_user
from services.address_service import AddressService

router = APIRouter(prefix="/account/addresses", tags=["addresses"])


@router.get("/", response_model=list[UserAddressPublic])
async def list_addresses(
    session: Session = Depends(get_session),
    current_user: UserPublic = Depends(get_active_user),
):
    return await AddressService.list_addresses(user=current_user, session=session)


@router.post("/", response_model=UserAddressPublic)
async def create_address(
    body: UserAddressCreate,
    session: Session = Depends(get_session),
    current_user: UserPublic = Depends(get_active_user),
):
    return await AddressService.create_address(
        user=current_user, data=body, session=session
    )


@router.patch("/{address_id}", response_model=UserAddressPublic)
async def update_address(
    address_id: int,
    body: UserAddressUpdate,
    session: Session = Depends(get_session),
    current_user: UserPublic = Depends(get_active_user),
):
    return await AddressService.update_address(
        user=current_user, address_id=address_id, data=body, session=session
    )


@router.delete("/{address_id}", status_code=204)
async def delete_address(
    address_id: int,
    session: Session = Depends(get_session),
    current_user: UserPublic = Depends(get_active_user),
):
    await AddressService.delete_address(
        user=current_user, address_id=address_id, session=session
    )


@router.post("/{address_id}/default", response_model=UserAddressPublic)
async def set_default_address(
    address_id: int,
    session: Session = Depends(get_session),
    current_user: UserPublic = Depends(get_active_user),
):
    return await AddressService.set_default(
        user=current_user, address_id=address_id, session=session
    )
