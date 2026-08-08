"""
Public order endpoint. Corresponds to:
    POST /orders

Customers can only *create* orders (Cash on Delivery, per spec) -- they
cannot list, view, confirm, or cancel orders. Those actions live under
/admin/orders.
"""

import logging

from fastapi import APIRouter, BackgroundTasks, HTTPException, status

from app.models.order import Order, OrderCreate
from app.services.order_service import create_order
from app.services.product_service import InsufficientStockError, ProductNotFoundError
from app.services.webhook_service import send_order_placed_webhook

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/orders", tags=["orders"])


@router.post("", response_model=Order, status_code=status.HTTP_201_CREATED)
def place_order(payload: OrderCreate, background_tasks: BackgroundTasks) -> Order:
    """
    Submit a checkout. Validates every cart line against the live catalog
    (active, correct variant selections, sufficient stock) and atomically
    reserves (deducts) stock for every item as part of creating the order --
    see order_service.create_order for why stock is reserved here rather
    than deferred to admin confirmation.

    If an order-confirmation webhook URL is configured (Admin -> Settings),
    the "order.placed" event is sent in the background so an admin can be
    notified immediately -- this never blocks or fails checkout, even if
    the webhook delivery itself fails (it's a genuinely parallel process;
    any error there is only logged, not surfaced to the customer).
    """
    try:
        order = create_order(payload)
        background_tasks.add_task(send_order_placed_webhook, order)
        return order
    except ProductNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"One of the items in your cart is no longer available (product {exc}).",
        )
    except InsufficientStockError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Not enough stock available: requested {exc.requested}, only {exc.available} left.",
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    except Exception:
        logger.exception("Failed to create order")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="We couldn't place your order right now. Please try again shortly.",
        )
