"""
Order webhooks.

Two events fire (both best-effort, background-task delivery -- see below):

  - "order.placed"    -- fired right after checkout, while the order is
                          still pending. Useful for notifying an admin
                          immediately that a new order needs review.
  - "order.confirmed" -- fired when an admin confirms an order. Useful for
                          notifying the customer their order is confirmed
                          and following up on delivery address / payment.

This app does not integrate with WhatsApp/SMS/email directly -- that would
mean hardcoding a specific vendor (Twilio, Meta's WhatsApp Business API,
etc.) and its credentials. Instead, this webhook is a plain integration
point: point it at a Zapier/Make/n8n workflow, or your own small service,
and have *that* send the WhatsApp message. See DOCUMENTATION.md for the
payload shape and example downstream setups.

Fire-and-forget by design: a failing or slow webhook must never block or
fail order placement/confirmation. Both routes that trigger these call them
via FastAPI's BackgroundTasks (see app/routes/orders.py and
app/routes/admin.py), so the HTTP response to the customer/admin returns
immediately regardless of how the webhook delivery goes -- any failure is
only ever logged, never raised back up.
"""

import logging

import httpx

from app.models.order import Order
from app.services.settings_service import get_settings

logger = logging.getLogger(__name__)

WEBHOOK_TIMEOUT_SECONDS = 10.0


def _build_payload(event: str, order: Order, settings) -> dict:
    order_confirmation_url = ""
    if settings.public_base_url:
        order_confirmation_url = f"{settings.public_base_url}/order-success?order_id={order.id}"

    return {
        "event": event,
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
                    "selected_variants": item.selected_variants,
                    "quantity": item.quantity,
                    "unit_price": item.unit_price,
                }
                for item in order.items
            ],
            "created_at": order.created_at.isoformat(),
            "updated_at": order.updated_at.isoformat(),
        },
        "store": {
            "whatsapp_support_url": settings.whatsapp_link,
            "order_confirmation_url": order_confirmation_url,
        },
    }


async def _send(event: str, order: Order) -> None:
    settings = get_settings()
    url = settings.order_webhook_url
    if not url:
        return  # no webhook configured -- nothing to do

    payload = _build_payload(event, order, settings)

    try:
        async with httpx.AsyncClient(timeout=WEBHOOK_TIMEOUT_SECONDS) as client:
            response = await client.post(url, json=payload)
            if response.status_code >= 400:
                logger.warning(
                    "Order webhook (%s) for order %s returned %s: %s",
                    event, order.id, response.status_code, response.text[:500],
                )
            else:
                logger.info("Order webhook (%s) delivered for order %s (status %s)", event, order.id, response.status_code)
    except httpx.HTTPError as exc:
        logger.warning("Order webhook (%s) delivery failed for order %s: %s", event, order.id, exc)
    except Exception:
        logger.exception("Unexpected error sending order webhook (%s) for order %s", event, order.id)


async def send_order_placed_webhook(order: Order) -> None:
    """Fired right after checkout succeeds, while the order is pending."""
    await _send("order.placed", order)


async def send_order_confirmed_webhook(order: Order) -> None:
    """Fired when an admin confirms an order."""
    await _send("order.confirmed", order)
