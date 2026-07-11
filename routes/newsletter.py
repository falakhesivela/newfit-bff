from fastapi import APIRouter, Depends
from sqlmodel import Session, select

from database.models import NewsletterSubscribeRequest, NewsletterSubscriber
from database.session import get_session

router = APIRouter(prefix="/newsletter", tags=["newsletter"])


@router.post("/subscribe")
async def subscribe(
    body: NewsletterSubscribeRequest,
    session: Session = Depends(get_session),
):
    """Idempotent subscribe: always ok so the form can't probe the list."""
    existing = session.exec(
        select(NewsletterSubscriber).where(
            NewsletterSubscriber.email == body.email
        )
    ).first()
    if not existing:
        session.add(NewsletterSubscriber(email=body.email))
        session.commit()
    return {"ok": True}
