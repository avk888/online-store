"""
Public order endpoint. Corresponds to:
    POST /orders

Customers can only *create* orders (Cash on Delivery, per spec) -- they
cannot list, view, confirm, or cancel orders. Those actions live under
/admin/orders (added in the admin-panel stage).
"""

import logging

from fastapi import APIRouter, HTTPException, status

from app.models.order import Order, OrderCreate
from app.services.order_service import create_order
from app.services.product_service import InsufficientStockError, ProductNotFoundError

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/orders", tags=["orders"])


@router.post("", response_model=Order, status_code=status.HTTP_201_CREATED)
def place_order(payload: OrderCreate) -> Order:
    """
    Submit a checkout. Validates every cart line against the live catalog
    (active, correct variant, sufficient stock) before creating the order.
    Stock is reserved only conceptually here -- actual deduction happens
    when an admin confirms the order.
    """
    try:
        return create_order(payload)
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
