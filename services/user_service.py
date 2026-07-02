from fastapi import HTTPException
from sqlmodel import Session, select

from database.models import User, UserAdminUpdate, UserPublic


class UserService:
    @staticmethod
    async def list_users(session: Session) -> list[UserPublic]:
        users = session.exec(select(User).order_by(User.created_at.desc())).all()
        return [UserPublic(**user.model_dump()) for user in users]

    @staticmethod
    async def update_user(
        user_id: int,
        update: UserAdminUpdate,
        acting_user: UserPublic,
        session: Session,
    ) -> UserPublic:
        user = session.exec(select(User).where(User.id == user_id)).first()
        if not user:
            raise HTTPException(status_code=404, detail="User not found")

        update_data = update.model_dump(exclude_unset=True)

        # Guard against an admin locking themselves out of the admin panel.
        if user.id == acting_user.id:
            if update_data.get("is_admin") is False:
                raise HTTPException(
                    status_code=400,
                    detail="You cannot remove your own admin access.",
                )
            if update_data.get("is_active") is False:
                raise HTTPException(
                    status_code=400,
                    detail="You cannot deactivate your own account.",
                )

        for key, value in update_data.items():
            setattr(user, key, value)

        session.add(user)
        session.commit()
        session.refresh(user)
        return UserPublic(**user.model_dump())
