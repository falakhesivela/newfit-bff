"""Bob Go shipping integration (https://api-docs.bob.co.za/bobgo).

Field shapes (address fields, cents pricing, `grams`, `service_code`,
`total_price`) are taken from Bob Go's official open-source WooCommerce plugin,
which mirrors the platform's API. Endpoint paths for the Bearer-key REST API
(shipments) are centralised in the constants below so they can be confirmed
against the sandbox and adjusted in one place.
"""

import hashlib
import hmac
import os
from typing import Optional

import httpx
from dotenv import load_dotenv
from fastapi import HTTPException

from database.models.shipping import ShippingAddress, ShippingRate

load_dotenv()

# Default to production; point BOBGO_BASE_URL at https://sandbox.bobgo.co.za for testing.
DEFAULT_BASE_URL = "https://api.bobgo.co.za"

# Paths (confirmed from the plugin for rates/tracking; shipments to be verified
# against the sandbox REST API and adjusted here if needed).
RATES_PATH = "/rates-at-checkout"
SHIPMENTS_PATH = "/shipments"
TRACKING_PATH = "/tracking"


class BobGoService:
    # --- configuration ----------------------------------------------------
    @staticmethod
    def base_url() -> str:
        return os.getenv("BOBGO_BASE_URL", DEFAULT_BASE_URL).rstrip("/")

    @staticmethod
    def _api_key() -> str:
        key = os.getenv("BOBGO_API_KEY")
        if not key:
            raise HTTPException(status_code=500, detail="Bob Go is not configured")
        return key

    @staticmethod
    def is_configured() -> bool:
        return bool(os.getenv("BOBGO_API_KEY"))

    @staticmethod
    def _channel() -> Optional[str]:
        # Sales-channel identifier (used by rates-at-checkout / tracking).
        return os.getenv("BOBGO_CHANNEL_IDENTIFIER") or None

    @staticmethod
    def _headers() -> dict[str, str]:
        return {
            "Authorization": f"Bearer {BobGoService._api_key()}",
            "Content-Type": "application/json",
        }

    @staticmethod
    def _int_env(name: str, default: int) -> int:
        try:
            return int(os.getenv(name, str(default)))
        except (TypeError, ValueError):
            return default

    @staticmethod
    def _origin_address() -> dict:
        """Collection address, configured via env (the store's warehouse)."""
        return {
            "company": os.getenv("BOBGO_ORIGIN_COMPANY", ""),
            "address1": os.getenv("BOBGO_ORIGIN_ADDRESS1", ""),
            "address2": os.getenv("BOBGO_ORIGIN_ADDRESS2", ""),
            "city": os.getenv("BOBGO_ORIGIN_CITY", ""),
            "province": os.getenv("BOBGO_ORIGIN_PROVINCE", ""),
            "postal_code": os.getenv("BOBGO_ORIGIN_POSTAL_CODE", ""),
            "country": os.getenv("BOBGO_ORIGIN_COUNTRY", "ZA"),
        }

    @staticmethod
    def _format_address(address: ShippingAddress) -> dict:
        return {
            "company": None,
            "address1": address.address1,
            "address2": address.address2,
            "address3": None,
            "city": address.city,
            "province": address.province or "",
            "postal_code": address.postal_code,
            "country": address.country,
        }

    @staticmethod
    def _format_items(items: list) -> list[dict]:
        """Format cart/order items into Bob Go rate items.

        Each item is expected to expose ``product`` (with parcel fields),
        ``quantity`` and a name/price. Falls back to configured default parcel
        dimensions when a product has none set.
        """
        default_grams = BobGoService._int_env("BOBGO_DEFAULT_WEIGHT_GRAMS", 500)
        default_len = BobGoService._int_env("BOBGO_DEFAULT_LENGTH_CM", 30)
        default_wid = BobGoService._int_env("BOBGO_DEFAULT_WIDTH_CM", 20)
        default_hei = BobGoService._int_env("BOBGO_DEFAULT_HEIGHT_CM", 10)

        formatted = []
        for item in items:
            product = getattr(item, "product", None)
            name = getattr(product, "name", None) or getattr(item, "product_name", "Item")
            price_cents = (
                getattr(product, "price_cents", None)
                or getattr(item, "unit_price_cents", 0)
            )
            formatted.append(
                {
                    "name": name,
                    "quantity": int(getattr(item, "quantity", 1)),
                    "price": int(price_cents),
                    "grams": int(getattr(product, "weight_grams", None) or default_grams),
                    "length": int(getattr(product, "length_cm", None) or default_len),
                    "width": int(getattr(product, "width_cm", None) or default_wid),
                    "height": int(getattr(product, "height_cm", None) or default_hei),
                    "requires_shipping": True,
                }
            )
        return formatted

    # --- rates ------------------------------------------------------------
    @staticmethod
    async def get_rates(
        destination: ShippingAddress, items: list
    ) -> list[ShippingRate]:
        if not items:
            return []

        payload = {
            "identifier": BobGoService._channel(),
            "rate": {
                "origin": BobGoService._origin_address(),
                "destination": BobGoService._format_address(destination),
                "currency": "ZAR",
                "locale": "en",
                "items": BobGoService._format_items(items),
            },
        }

        async with httpx.AsyncClient() as client:
            response = await client.post(
                f"{BobGoService.base_url()}{RATES_PATH}",
                json=payload,
                headers=BobGoService._headers(),
                timeout=20.0,
            )

        if response.status_code >= 400:
            raise HTTPException(
                status_code=502,
                detail="Unable to fetch shipping rates from Bob Go",
            )

        body = response.json()
        rates = body.get("rates", []) if isinstance(body, dict) else []
        return [
            ShippingRate(
                service_code=rate.get("service_code", ""),
                service_name=rate.get("service_name", "Shipping"),
                price_cents=int(rate.get("total_price", 0)),
                description=rate.get("description"),
                min_delivery_date=rate.get("min_delivery_date"),
                max_delivery_date=rate.get("max_delivery_date"),
            )
            for rate in rates
        ]

    # --- shipments --------------------------------------------------------
    @staticmethod
    async def create_shipment(order, items: list) -> dict:
        """Submit a shipment to Bob Go for an order.

        NOTE: request/response schema for the Bearer-key shipments endpoint is
        finalised against the sandbox. Returns the raw Bob Go shipment payload.
        """
        address = order.shipping_address or {}
        payload = {
            "collection_address": BobGoService._origin_address(),
            "delivery_address": {
                "company": None,
                "address1": address.get("address1"),
                "address2": address.get("address2"),
                "city": address.get("city"),
                "province": address.get("province", ""),
                "postal_code": address.get("postal_code"),
                "country": address.get("country", "ZA"),
            },
            "delivery_contact": {
                "name": address.get("full_name"),
                "phone": address.get("phone"),
                "email": address.get("email"),
            },
            "service_level_code": order.shipping_service_code,
            "channel_order_reference": str(order.id),
            "items": BobGoService._format_items(items),
        }

        async with httpx.AsyncClient() as client:
            response = await client.post(
                f"{BobGoService.base_url()}{SHIPMENTS_PATH}",
                json=payload,
                headers=BobGoService._headers(),
                timeout=30.0,
            )

        if response.status_code >= 400:
            raise HTTPException(
                status_code=502,
                detail="Unable to create Bob Go shipment",
            )
        return response.json()

    # --- tracking ---------------------------------------------------------
    @staticmethod
    async def get_tracking(tracking_reference: str) -> dict:
        params = {"tracking_reference": tracking_reference}
        channel = BobGoService._channel()
        if channel:
            params["channel"] = channel

        async with httpx.AsyncClient() as client:
            response = await client.get(
                f"{BobGoService.base_url()}{TRACKING_PATH}",
                params=params,
                headers=BobGoService._headers(),
                timeout=20.0,
            )

        if response.status_code >= 400:
            raise HTTPException(
                status_code=502, detail="Unable to fetch tracking from Bob Go"
            )
        return response.json()

    # --- webhooks ---------------------------------------------------------
    @staticmethod
    def verify_webhook_signature(payload: bytes, signature: Optional[str]) -> bool:
        """Verify a Bob Go webhook HMAC signature.

        Secret is configured via BOBGO_WEBHOOK_SECRET. If no secret is set,
        verification is skipped (returns True) so the webhook still works in
        environments where signing isn't configured — set the secret in prod.
        """
        secret = os.getenv("BOBGO_WEBHOOK_SECRET", "")
        if not secret:
            return True
        if not signature:
            return False
        computed = hmac.new(
            secret.encode("utf-8"), payload, hashlib.sha256
        ).hexdigest()
        return hmac.compare_digest(computed, signature)
