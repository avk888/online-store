"""
Order-confirmed webhook.

When an admin confirms an order, this optionally POSTs the order's details
to an admin-configured URL (Admin -> Settings -> Order confirmation
webhook). This app does not integrate with WhatsApp/SMS/email directly --
that would mean hardcoding a specific vendor (Twilio, Meta's WhatsApp
Business API, etc.) and its credentials. Instead, this webhook is a plain
integration point: point it at something like a Zapier/Make/n8n workflow,
or your own small service, and have *that* send the WhatsApp message,
handle payment-link generation, or whatever else the order lifecycle
should trigger next. See DOCUMENTATION for the payload shape and example
downstream setups.

Fire-and-forget by design: a failing or slow webhook must never block or
fail the order confirmation itself (see how this is called from
app/routes/admin.py via FastAPI's BackgroundTasks).
"""

import logging

import httpx

from app.models.order import Order
from app.services.settings_service import get_settings

logger = logging.getLogger(__name__)

WEBHOOK_TIMEOUT_SECONDS = 10.0


def _build_payload(order: Order) -> dict:
    return {
        "event": "order.confirmed",
        "order": {
            "id": order.id,
            "status": order.status.value,
            "total_amount": order.total_amount,
            "customer": {
                "name": order.customer.name,
                "phone": order.customer.phone,
                "address": order.customer.address,
            },
            "items": [
                {
                    "product_id": item.product_id,
                    "product_name": item.product_name,
                    "variant": item.variant,
                    "quantity": item.quantity,
                    "unit_price": item.unit_price,
                }
                for item in order.items
            ],
            "created_at": order.created_at.isoformat(),
            "updated_at": order.updated_at.isoformat(),
        },
    }


async def send_order_confirmed_webhook(order: Order) -> None:
    """
    Best-effort delivery: logs and swallows any failure (timeout, DNS
    error, non-2xx response, etc.) rather than raising, since this runs as
    a background task after the order confirmation has already succeeded
    and returned to the admin.
    """
    settings = get_settings()
    url = settings.order_webhook_url
    if not url:
        return  # no webhook configured -- nothing to do

    payload = _build_payload(order)

    try:
        async with httpx.AsyncClient(timeout=WEBHOOK_TIMEOUT_SECONDS) as client:
            response = await client.post(url, json=payload)
            if response.status_code >= 400:
                logger.warning(
                    "Order webhook for order %s returned %s: %s",
                    order.id, response.status_code, response.text[:500],
                )
            else:
                logger.info("Order webhook delivered for order %s (status %s)", order.id, response.status_code)
    except httpx.HTTPError as exc:
        logger.warning("Order webhook delivery failed for order %s: %s", order.id, exc)
    except Exception:
        logger.exception("Unexpected error sending order webhook for order %s", order.id)
