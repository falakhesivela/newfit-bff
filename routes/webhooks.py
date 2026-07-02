import json

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlmodel import Session

from database.session import get_session
from services.order_service import OrderService
from services.paystack_service import PaystackService

router = APIRouter(prefix="/webhooks", tags=["webhooks"])


@router.post("/paystack")
async def paystack_webhook(
    request: Request,
    session: Session = Depends(get_session),
):
    payload = await request.body()
    signature = request.headers.get("x-paystack-signature")

    if not PaystackService.verify_webhook_signature(payload, signature):
        raise HTTPException(status_code=401, detail="Invalid Paystack signature")

    event = json.loads(payload)
    if event.get("event") != "charge.success":
        return {"status": "ignored"}

    reference = event.get("data", {}).get("reference")
    if not reference:
        raise HTTPException(status_code=400, detail="Missing payment reference")

    await OrderService.mark_order_paid(reference=reference, session=session)
    return {"status": "ok"}
