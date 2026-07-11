import hashlib
import hmac
import os
import secrets

import httpx
from dotenv import load_dotenv
from fastapi import HTTPException

load_dotenv()

PAYSTACK_BASE_URL = "https://api.paystack.co"


class PaystackService:
    @staticmethod
    def _secret_key() -> str:
        secret = os.getenv("PAYSTACK_SECRET_KEY")
        if not secret:
            raise HTTPException(
                status_code=500, detail="Paystack is not configured"
            )
        return secret

    @staticmethod
    def _headers() -> dict[str, str]:
        return {
            "Authorization": f"Bearer {PaystackService._secret_key()}",
            "Content-Type": "application/json",
        }

    @staticmethod
    def generate_reference(order_id: int) -> str:
        return f"khatha_order_{order_id}_{secrets.token_hex(8)}"

    @staticmethod
    def callback_url() -> str | None:
        explicit = os.getenv("PAYSTACK_CALLBACK_URL", "").strip()
        if explicit:
            return explicit

        base = os.getenv("PUBLIC_FRONTEND_URL", "").strip().rstrip("/")
        if base:
            return f"{base}/checkout/callback"

        return None

    @staticmethod
    async def initialize_transaction(
        *,
        email: str,
        amount_cents: int,
        reference: str,
        currency: str = "ZAR",
        order_id: int,
    ) -> dict:
        callback_url = PaystackService.callback_url()
        payload = {
            "email": email,
            "amount": amount_cents,
            "reference": reference,
            "currency": currency,
            "metadata": {"order_id": order_id},
        }
        if callback_url:
            payload["callback_url"] = callback_url

        async with httpx.AsyncClient() as client:
            response = await client.post(
                f"{PAYSTACK_BASE_URL}/transaction/initialize",
                json=payload,
                headers=PaystackService._headers(),
                timeout=30.0,
            )

        body = response.json()
        if response.status_code >= 400 or not body.get("status"):
            message = body.get("message", "Paystack initialization failed")
            raise HTTPException(status_code=502, detail=message)

        return body["data"]

    @staticmethod
    async def verify_transaction(reference: str) -> dict:
        async with httpx.AsyncClient() as client:
            response = await client.get(
                f"{PAYSTACK_BASE_URL}/transaction/verify/{reference}",
                headers=PaystackService._headers(),
                timeout=30.0,
            )

        body = response.json()
        if response.status_code >= 400 or not body.get("status"):
            message = body.get("message", "Unable to verify Paystack transaction")
            raise HTTPException(status_code=502, detail=message)

        return body["data"]

    @staticmethod
    async def refund_transaction(reference: str) -> dict:
        """Refund the full amount of a successful transaction."""
        async with httpx.AsyncClient() as client:
            response = await client.post(
                f"{PAYSTACK_BASE_URL}/refund",
                json={"transaction": reference},
                headers=PaystackService._headers(),
                timeout=30.0,
            )

        body = response.json()
        if response.status_code >= 400 or not body.get("status"):
            message = body.get("message", "Paystack refund failed")
            raise HTTPException(status_code=502, detail=message)

        return body["data"]

    @staticmethod
    def verify_webhook_signature(payload: bytes, signature: str | None) -> bool:
        if not signature:
            return False
        secret = os.getenv("PAYSTACK_SECRET_KEY", "")
        if not secret:
            return False
        computed = hmac.new(
            secret.encode("utf-8"),
            payload,
            hashlib.sha512,
        ).hexdigest()
        return hmac.compare_digest(computed, signature)
