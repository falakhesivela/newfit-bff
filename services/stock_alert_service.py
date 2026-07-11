import os

from fastapi import HTTPException
from sqlmodel import Session, select

from database.models import Product, StockAlert, StockAlertCreate
from services.email_service import EmailService
from services.stock_utils import variant_key

# Cap emails per restock so a huge waitlist can't stall an admin product save.
MAX_NOTIFICATIONS_PER_RESTOCK = 200


class StockAlertService:
    @staticmethod
    async def create_alert(
        product_id: int, data: StockAlertCreate, session: Session
    ) -> None:
        product = session.get(Product, product_id)
        if not product or not product.is_active:
            raise HTTPException(status_code=404, detail="Product not found")

        existing = session.exec(
            select(StockAlert).where(
                StockAlert.email == data.email,
                StockAlert.product_id == product_id,
                StockAlert.size == data.size,
                StockAlert.color == data.color,
            )
        ).first()
        if existing:
            # Re-arm a previously notified alert instead of duplicating.
            if existing.notified:
                existing.notified = False
                session.add(existing)
                session.commit()
            return

        session.add(
            StockAlert(
                email=data.email,
                product_id=product_id,
                size=data.size,
                color=data.color,
            )
        )
        session.commit()

    @staticmethod
    async def notify_restock(
        product: Product,
        prev_stock: int,
        prev_variant_stock: dict[str, int],
        session: Session,
    ) -> None:
        """Email waiting shoppers whose product/variant just came back in stock.
        Best-effort: alerts stay un-notified when a send fails so they retry on
        the next restock."""
        if not EmailService.is_configured():
            return

        alerts = session.exec(
            select(StockAlert).where(
                StockAlert.product_id == product.id,
                StockAlert.notified == False,  # noqa: E712
            )
        ).all()
        if not alerts:
            return

        current_variants = dict(product.variant_stock or {})
        product_restocked = prev_stock <= 0 and (product.stock or 0) > 0
        restocked_keys = {
            key
            for key, qty in current_variants.items()
            if qty > 0 and prev_variant_stock.get(key, 0) <= 0
        }
        if not product_restocked and not restocked_keys:
            return

        frontend = (
            os.getenv("PUBLIC_FRONTEND_URL", "").strip().rstrip("/")
            or "http://localhost:3000"
        )
        product_url = f"{frontend}/products/{product.slug}"

        notified_any = False
        for alert in alerts[:MAX_NOTIFICATIONS_PER_RESTOCK]:
            if alert.size:
                if current_variants:
                    hit = variant_key(alert.size, alert.color) in restocked_keys
                else:
                    hit = product_restocked
            else:
                hit = product_restocked or bool(restocked_keys)
            if not hit:
                continue

            variant_note = (
                f" in size {alert.size}" if alert.size else ""
            )
            sent = await EmailService.send(
                to=alert.email,
                subject=f"{product.name} is back in stock",
                text=(
                    f"Good news — {product.name}{variant_note} is back in stock.\n\n"
                    f"Grab it before it goes again: {product_url}\n"
                ),
                html=(
                    '<div style="font-family:Helvetica,Arial,sans-serif;'
                    'max-width:560px;margin:0 auto;color:#1a1a1a">'
                    f'<h1 style="font-size:20px">{product.name} is back</h1>'
                    f"<p>Good news — it&rsquo;s back in stock{variant_note}.</p>"
                    f'<p style="margin:24px 0"><a href="{product_url}" '
                    'style="background:#1a1a1a;color:#fff;padding:12px 24px;'
                    'text-decoration:none">Shop it now</a></p></div>'
                ),
            )
            if sent:
                alert.notified = True
                session.add(alert)
                notified_any = True

        if notified_any:
            session.commit()
