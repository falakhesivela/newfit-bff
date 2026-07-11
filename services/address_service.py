from fastapi import HTTPException
from sqlmodel import Session, select

from database.models.address import (
    UserAddress,
    UserAddressCreate,
    UserAddressPublic,
    UserAddressUpdate,
)
from database.models.user import UserPublic


class AddressService:
    @staticmethod
    def _get_owned(user: UserPublic, address_id: int, session: Session) -> UserAddress:
        address = session.exec(
            select(UserAddress).where(
                UserAddress.id == address_id, UserAddress.user_id == user.id
            )
        ).first()
        if not address:
            raise HTTPException(status_code=404, detail="Address not found")
        return address

    @staticmethod
    def _clear_default(user_id: int, session: Session) -> None:
        for other in session.exec(
            select(UserAddress).where(
                UserAddress.user_id == user_id, UserAddress.is_default == True  # noqa: E712
            )
        ).all():
            other.is_default = False
            session.add(other)

    @staticmethod
    async def list_addresses(
        user: UserPublic, session: Session
    ) -> list[UserAddressPublic]:
        addresses = session.exec(
            select(UserAddress)
            .where(UserAddress.user_id == user.id)
            .order_by(UserAddress.is_default.desc(), UserAddress.created_at.desc())
        ).all()
        return [UserAddressPublic.model_validate(a) for a in addresses]

    @staticmethod
    async def create_address(
        user: UserPublic, data: UserAddressCreate, session: Session
    ) -> UserAddressPublic:
        has_any = (
            session.exec(
                select(UserAddress).where(UserAddress.user_id == user.id)
            ).first()
            is not None
        )
        # The first saved address always becomes the default.
        make_default = data.is_default or not has_any
        if make_default:
            AddressService._clear_default(user.id, session)

        address = UserAddress(
            **data.model_dump(exclude={"is_default"}),
            user_id=user.id,
            is_default=make_default,
        )
        session.add(address)
        session.commit()
        session.refresh(address)
        return UserAddressPublic.model_validate(address)

    @staticmethod
    async def update_address(
        user: UserPublic,
        address_id: int,
        data: UserAddressUpdate,
        session: Session,
    ) -> UserAddressPublic:
        address = AddressService._get_owned(user, address_id, session)
        changes = data.model_dump(exclude_unset=True)
        make_default = changes.pop("is_default", None)
        for key, value in changes.items():
            setattr(address, key, value)
        if make_default:
            AddressService._clear_default(user.id, session)
            address.is_default = True
        session.add(address)
        session.commit()
        session.refresh(address)
        return UserAddressPublic.model_validate(address)

    @staticmethod
    async def delete_address(
        user: UserPublic, address_id: int, session: Session
    ) -> None:
        address = AddressService._get_owned(user, address_id, session)
        was_default = address.is_default
        session.delete(address)
        if was_default:
            # Promote the most recent remaining address so there is always a
            # default while any address exists.
            replacement = session.exec(
                select(UserAddress)
                .where(
                    UserAddress.user_id == user.id, UserAddress.id != address_id
                )
                .order_by(UserAddress.created_at.desc())
            ).first()
            if replacement:
                replacement.is_default = True
                session.add(replacement)
        session.commit()

    @staticmethod
    async def set_default(
        user: UserPublic, address_id: int, session: Session
    ) -> UserAddressPublic:
        address = AddressService._get_owned(user, address_id, session)
        AddressService._clear_default(user.id, session)
        address.is_default = True
        session.add(address)
        session.commit()
        session.refresh(address)
        return UserAddressPublic.model_validate(address)
