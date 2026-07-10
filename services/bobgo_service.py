"""Bob Go shipping integration (https://api-docs.bob.co.za/bobgo).

Field shapes (address fields, cents pricing, `grams`, `service_code`,
`total_price`) are taken from Bob Go's official open-source WooCommerce plugin,
which mirrors the platform's API. Endpoint paths for the Bearer-key REST API
(shipments) are centralised in the constants below so they can be confirmed
against the sandbox and adjusted in one place.
"""

import asyncio
import hashlib
import hmac
import os
from typing import Optional

import httpx
from dotenv import load_dotenv
from fastapi import HTTPException

from database.models.shipping import ShippingAddress, ShippingRate

load_dotenv()

# Production API host. The sandbox host is https://api.sandbox.bobgo.co.za and is
# selected by pointing BOBGO_BASE_URL at it (the sandbox API key only works there).
DEFAULT_BASE_URL = "https://api.bobgo.co.za"

# Paths confirmed against the sandbox REST API.
RATES_PATH = "/rates"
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
    def tracking_url(tracking_reference: Optional[str]) -> Optional[str]:
        if not tracking_reference:
            return None
        base = os.getenv("BOBGO_TRACKING_URL_BASE", "https://track.bobgo.co.za").rstrip("/")
        return f"{base}/{tracking_reference}"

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
        """Collection address (the store's warehouse), configured via env, in
        the Bob Go address shape."""
        return {
            "company": os.getenv("BOBGO_ORIGIN_COMPANY", ""),
            "street_address": os.getenv("BOBGO_ORIGIN_ADDRESS1", ""),
            "local_area": os.getenv("BOBGO_ORIGIN_LOCAL_AREA", "")
            or os.getenv("BOBGO_ORIGIN_CITY", ""),
            "city": os.getenv("BOBGO_ORIGIN_CITY", ""),
            "zone": os.getenv("BOBGO_ORIGIN_PROVINCE", ""),
            "code": os.getenv("BOBGO_ORIGIN_POSTAL_CODE", ""),
            "country": os.getenv("BOBGO_ORIGIN_COUNTRY", "ZA"),
        }

    @staticmethod
    def _delivery_address(address: ShippingAddress) -> dict:
        return {
            "company": None,
            "street_address": address.address1,
            "local_area": address.suburb or address.address2 or address.city,
            "city": address.city,
            "zone": address.province or "",
            "code": address.postal_code,
            "country": address.country,
        }

    @staticmethod
    def _build_parcels(items: list) -> tuple[list[dict], int]:
        """Combine cart/order items into a single parcel (typical for apparel):
        summed weight, largest dimensions, and the total declared value.

        Returns (parcels, declared_value_rand).
        """
        default_grams = BobGoService._int_env("BOBGO_DEFAULT_WEIGHT_GRAMS", 500)
        default_len = BobGoService._int_env("BOBGO_DEFAULT_LENGTH_CM", 30)
        default_wid = BobGoService._int_env("BOBGO_DEFAULT_WIDTH_CM", 20)
        default_hei = BobGoService._int_env("BOBGO_DEFAULT_HEIGHT_CM", 10)

        total_grams = 0
        max_l = max_w = max_h = 0
        declared_cents = 0
        for item in items:
            product = getattr(item, "product", None)
            qty = int(getattr(item, "quantity", 1))
            grams = int(getattr(product, "weight_grams", None) or default_grams)
            total_grams += grams * qty
            max_l = max(max_l, int(getattr(product, "length_cm", None) or default_len))
            max_w = max(max_w, int(getattr(product, "width_cm", None) or default_wid))
            max_h = max(max_h, int(getattr(product, "height_cm", None) or default_hei))
            list_price = getattr(product, "price_cents", None)
            sale_price = getattr(product, "sale_price_cents", None)
            if (
                list_price is not None
                and sale_price is not None
                and sale_price < list_price
            ):
                price_cents = int(sale_price)
            else:
                price_cents = int(
                    list_price
                    if list_price is not None
                    else getattr(item, "unit_price_cents", 0)
                )
            declared_cents += price_cents * qty

        weight_kg = round(total_grams / 1000.0, 3) or (default_grams / 1000.0)
        parcels = [
            {
                "parcel_description": "Order",
                "submitted_length_cm": max_l or default_len,
                "submitted_width_cm": max_w or default_wid,
                "submitted_height_cm": max_h or default_hei,
                "submitted_weight_kg": weight_kg,
            }
        ]
        return parcels, round(declared_cents / 100)

    # --- rates ------------------------------------------------------------
    @staticmethod
    def _has_pending(rate_request: dict) -> bool:
        return any(
            p.get("status") == "pending"
            for p in rate_request.get("provider_rate_requests", []) or []
        )

    @staticmethod
    async def get_rates(
        destination: ShippingAddress, items: list
    ) -> list[ShippingRate]:
        if not items:
            return []

        parcels, declared_value = BobGoService._build_parcels(items)
        payload = {
            "collection_address": BobGoService._origin_address(),
            "delivery_address": BobGoService._delivery_address(destination),
            "parcels": parcels,
            "declared_value": declared_value,
        }
        url = f"{BobGoService.base_url()}{RATES_PATH}"
        headers = BobGoService._headers()

        async with httpx.AsyncClient() as client:
            response = await client.post(
                url, json=payload, headers=headers, timeout=25.0
            )
            if response.status_code >= 400:
                raise HTTPException(
                    status_code=502,
                    detail="Unable to fetch shipping rates from Bob Go",
                )
            rate_request = response.json()
            rate_id = rate_request.get("id")

            # Providers resolve asynchronously; poll until none are pending.
            for _ in range(5):
                if not BobGoService._has_pending(rate_request):
                    break
                await asyncio.sleep(1.0)
                poll = await client.get(
                    url, params={"id": rate_id}, headers=headers, timeout=20.0
                )
                if poll.status_code >= 400:
                    break
                requests = poll.json().get("rate_requests") or []
                if requests:
                    rate_request = requests[0]

        return BobGoService._parse_rates(rate_request)

    @staticmethod
    def _parse_rates(body: dict) -> list[ShippingRate]:
        """Flatten provider_rate_requests[].responses[] into ShippingRate list."""
        rates: list[ShippingRate] = []
        for provider in body.get("provider_rate_requests", []) or []:
            provider_name = provider.get("provider_name", "")
            provider_slug = provider.get("provider_slug", "")
            if provider.get("status") != "success":
                continue
            for resp in provider.get("responses", []) or []:
                service_level = resp.get("service_level", {}) or {}
                code = resp.get("service_level_code", "")
                name = service_level.get("name") or code
                label = f"{provider_name} — {name}".strip(" —") if provider_name else name
                rates.append(
                    ShippingRate(
                        id=f"{provider_slug}:{code}",
                        provider_slug=provider_slug,
                        service_code=code,
                        service_name=label,
                        price_cents=round(float(resp.get("rate_amount", 0)) * 100),
                        description=service_level.get("description"),
                    )
                )
        rates.sort(key=lambda r: r.price_cents)
        return rates

    # --- shipments --------------------------------------------------------
    @staticmethod
    def _delivery_address_from_dict(address: dict) -> dict:
        return {
            "company": address.get("company"),
            "street_address": address.get("address1") or address.get("line1") or "",
            "local_area": address.get("suburb")
            or address.get("address2")
            or address.get("city", ""),
            "city": address.get("city", ""),
            "zone": address.get("province", ""),
            "code": address.get("postal_code", ""),
            "country": address.get("country", "ZA"),
        }

    @staticmethod
    async def create_shipment(order, items: list) -> dict:
        """Submit a shipment to Bob Go for an order. Schema verified against the
        sandbox. Returns the raw shipment payload (incl. id + tracking_reference)."""
        if not order.shipping_provider or not order.shipping_service_code:
            raise HTTPException(
                status_code=400,
                detail="Order has no selected shipping service; cannot create a shipment.",
            )

        address = order.shipping_address or {}
        parcels, declared_value = BobGoService._build_parcels(items)
        payload = {
            "provider_slug": order.shipping_provider,
            "service_level_code": order.shipping_service_code,
            "collection_address": BobGoService._origin_address(),
            "delivery_address": BobGoService._delivery_address_from_dict(address),
            "parcels": parcels,
            "declared_value": declared_value,
            "collection_contact_name": os.getenv("BOBGO_COLLECTION_CONTACT_NAME")
            or os.getenv("BOBGO_ORIGIN_COMPANY", "Store"),
            "collection_contact_mobile_number": os.getenv(
                "BOBGO_COLLECTION_CONTACT_MOBILE", ""
            ),
            "collection_contact_email": os.getenv("BOBGO_COLLECTION_CONTACT_EMAIL", ""),
            "delivery_contact_name": address.get("full_name") or "Customer",
            "delivery_contact_mobile_number": address.get("phone") or "",
            "delivery_contact_email": address.get("email") or "",
            "channel_order_reference": str(order.id),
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
