import asyncio
import logging
import os
import smtplib
import ssl
from email.message import EmailMessage
from typing import Optional

from dotenv import load_dotenv

load_dotenv()

logger = logging.getLogger("khatha.email")


class EmailService:
    """Transactional email over SMTP.

    Configured entirely via environment variables and degrades gracefully: when
    SMTP isn't set up, ``is_configured()`` is False and sends are skipped (so
    checkout still succeeds). Works with any SMTP provider (Zoho, Gmail,
    Mailgun/SES/Resend SMTP, ...).
    """

    @staticmethod
    def _from_email() -> str:
        return (os.getenv("SMTP_FROM_EMAIL") or os.getenv("SMTP_USERNAME") or "").strip()

    @staticmethod
    def _from_header() -> str:
        name = os.getenv("SMTP_FROM_NAME", "NewFit").strip()
        email = EmailService._from_email()
        return f"{name} <{email}>" if name else email

    @staticmethod
    def is_configured() -> bool:
        return bool(os.getenv("SMTP_HOST", "").strip() and EmailService._from_email())

    @staticmethod
    def _send_sync(to: str, subject: str, text: str, html: Optional[str]) -> None:
        host = os.getenv("SMTP_HOST", "").strip()
        port = int(os.getenv("SMTP_PORT", "587"))
        username = os.getenv("SMTP_USERNAME", "").strip()
        password = os.getenv("SMTP_PASSWORD", "")

        message = EmailMessage()
        message["Subject"] = subject
        message["From"] = EmailService._from_header()
        message["To"] = to
        message.set_content(text)
        if html:
            message.add_alternative(html, subtype="html")

        context = ssl.create_default_context()

        # Port 465 = implicit TLS (SMTPS); otherwise STARTTLS on 587/25.
        if port == 465:
            with smtplib.SMTP_SSL(host, port, context=context, timeout=15) as server:
                if username and password:
                    server.login(username, password)
                server.send_message(message)
            return

        with smtplib.SMTP(host, port, timeout=15) as server:
            server.ehlo()
            if os.getenv("SMTP_USE_TLS", "true").strip().lower() != "false":
                server.starttls(context=context)
                server.ehlo()
            if username and password:
                server.login(username, password)
            server.send_message(message)

    @staticmethod
    async def send(
        *, to: str, subject: str, text: str, html: Optional[str] = None
    ) -> bool:
        """Send an email off the event loop. Returns True on success, False if
        email is unconfigured or the send failed (never raises)."""
        if not EmailService.is_configured():
            logger.info("Email not configured; skipping send to %s", to)
            return False
        try:
            await asyncio.to_thread(EmailService._send_sync, to, subject, text, html)
            return True
        except Exception as exc:  # noqa: BLE001 - email must never break a request
            logger.warning("Failed to send email to %s: %s", to, exc)
            return False

    # --- order confirmation ---------------------------------------------------
    @staticmethod
    def _format_money(cents: int, currency: str) -> str:
        amount = (cents or 0) / 100
        if currency.upper() == "ZAR":
            return f"R{amount:,.2f}"
        return f"{amount:,.2f} {currency.upper()}"

    @staticmethod
    async def send_order_confirmation(*, to: str, order, items) -> bool:
        currency = order.currency
        money = EmailService._format_money
        discount_cents = getattr(order, "discount_cents", 0) or 0
        subtotal_cents = max(
            (order.total_cents or 0)
            - (order.shipping_cents or 0)
            + discount_cents,
            0,
        )

        # Plain-text and HTML line items.
        text_lines = []
        html_rows = []
        for item in items:
            line_total = item.unit_price_cents * item.quantity
            text_lines.append(
                f"  - {item.product_name} ({item.size}) x{item.quantity}  "
                f"{money(line_total, currency)}"
            )
            html_rows.append(
                f"<tr>"
                f"<td style='padding:8px 0;border-bottom:1px solid #eee'>"
                f"{item.product_name} · {item.size} × {item.quantity}</td>"
                f"<td style='padding:8px 0;border-bottom:1px solid #eee;text-align:right'>"
                f"{money(line_total, currency)}</td>"
                f"</tr>"
            )

        shop_url = (os.getenv("PUBLIC_FRONTEND_URL", "").strip().rstrip("/")) or None
        track_link = order.tracking_url or None

        subject = f"Your NewFit order #{order.id} is confirmed"

        text = (
            f"Thank you for your order!\n\n"
            f"Order #{order.id}\n"
            f"Reference: {order.paystack_reference or '-'}\n\n"
            f"Items:\n" + "\n".join(text_lines) + "\n\n"
            f"Subtotal: {money(subtotal_cents, currency)}\n"
            + (
                f"Discount ({order.discount_code}): -{money(discount_cents, currency)}\n"
                if discount_cents > 0
                else ""
            )
            + f"Shipping: {money(order.shipping_cents, currency)}\n"
            f"Total: {money(order.total_cents, currency)}\n"
        )
        if track_link:
            text += f"\nTrack your delivery: {track_link}\n"
        if shop_url:
            text += f"\nContinue shopping: {shop_url}\n"

        html = f"""\
<div style="font-family:Helvetica,Arial,sans-serif;max-width:560px;margin:0 auto;color:#1a1a1a">
  <h1 style="font-size:22px;margin:0 0 4px">Thank you for your order</h1>
  <p style="color:#666;margin:0 0 20px">Order #{order.id} · payment confirmed</p>
  <table style="width:100%;border-collapse:collapse;font-size:14px">
    {''.join(html_rows)}
    <tr>
      <td style="padding:10px 0 2px;color:#666">Subtotal</td>
      <td style="padding:10px 0 2px;text-align:right">{money(subtotal_cents, currency)}</td>
    </tr>
    {f'''<tr>
      <td style="padding:2px 0;color:#666">Discount ({order.discount_code})</td>
      <td style="padding:2px 0;text-align:right">-{money(discount_cents, currency)}</td>
    </tr>''' if discount_cents > 0 else ''}
    <tr>
      <td style="padding:2px 0;color:#666">Shipping</td>
      <td style="padding:2px 0;text-align:right">{money(order.shipping_cents, currency)}</td>
    </tr>
    <tr>
      <td style="padding:8px 0;font-weight:600;border-top:1px solid #1a1a1a">Total</td>
      <td style="padding:8px 0;text-align:right;font-weight:600;border-top:1px solid #1a1a1a">
        {money(order.total_cents, currency)}</td>
    </tr>
  </table>
  {f'<p style="margin:20px 0"><a href="{track_link}" style="color:#1a1a1a">Track your delivery →</a></p>' if track_link else ''}
  <p style="color:#888;font-size:12px;margin-top:24px">
    Reference: {order.paystack_reference or '-'}
  </p>
</div>"""

        return await EmailService.send(to=to, subject=subject, text=text, html=html)

    # --- order lifecycle notifications -----------------------------------
    @staticmethod
    def _lifecycle_html(heading: str, lines: list[str], link: Optional[tuple[str, str]] = None) -> str:
        paragraphs = "".join(
            f'<p style="color:#444;margin:0 0 12px">{line}</p>' for line in lines
        )
        link_html = (
            f'<p style="margin:20px 0"><a href="{link[1]}" style="color:#1a1a1a">{link[0]} →</a></p>'
            if link
            else ""
        )
        return f"""\
<div style="font-family:Helvetica,Arial,sans-serif;max-width:560px;margin:0 auto;color:#1a1a1a">
  <h1 style="font-size:22px;margin:0 0 16px">{heading}</h1>
  {paragraphs}
  {link_html}
</div>"""

    @staticmethod
    async def send_order_shipped(*, to: str, order) -> bool:
        subject = f"Your NewFit order #{order.id} has shipped"
        lines = [
            f"Good news — order #{order.id} is on its way.",
        ]
        if order.shipping_service_name:
            lines.append(f"Shipped with {order.shipping_service_name}.")
        if order.tracking_reference and not order.tracking_url:
            lines.append(f"Tracking reference: {order.tracking_reference}")

        text = "\n\n".join(lines)
        if order.tracking_url:
            text += f"\n\nTrack your delivery: {order.tracking_url}\n"

        html = EmailService._lifecycle_html(
            "Your order has shipped",
            lines,
            ("Track your delivery", order.tracking_url) if order.tracking_url else None,
        )
        return await EmailService.send(to=to, subject=subject, text=text, html=html)

    @staticmethod
    async def send_order_cancelled(*, to: str, order, refunded: bool) -> bool:
        subject = f"Your NewFit order #{order.id} has been cancelled"
        money = EmailService._format_money(order.total_cents, order.currency)
        lines = [f"Order #{order.id} has been cancelled."]
        if refunded:
            lines.append(
                f"Your payment of {money} has been refunded in full — it may "
                "take a few days to reflect on your statement."
            )
        else:
            lines.append("You have not been charged for this order.")

        text = "\n\n".join(lines)
        html = EmailService._lifecycle_html("Your order has been cancelled", lines)
        return await EmailService.send(to=to, subject=subject, text=text, html=html)

    @staticmethod
    async def send_order_refunded(*, to: str, order, reason: str) -> bool:
        subject = f"Your NewFit order #{order.id} has been refunded"
        money = EmailService._format_money(order.total_cents, order.currency)
        lines = [
            reason,
            f"Your payment of {money} has been refunded in full — it may take "
            "a few days to reflect on your statement.",
        ]
        text = "\n\n".join(lines)
        html = EmailService._lifecycle_html("Your payment has been refunded", lines)
        return await EmailService.send(to=to, subject=subject, text=text, html=html)
