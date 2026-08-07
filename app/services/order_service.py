"""
Order service.

Key design decision (per spec): stock is NOT touched when an order is
created -- it's only deducted when an admin *confirms* the order, and that
deduction must be atomic and must never drive stock negative. We implement
that as a single Firestore transaction that reads every line item's current
stock, validates all of them, and only then writes all the decrements --
so a partially-confirmable order can't leave stock in an inconsistent state.
"""

import logging
from typing import List, Optional

from google.cloud import firestore as gcf

from app.firebase.firebase_config import get_firestore_client
from app.models.order import Order, OrderCreate, OrderItem, OrderListResponse, OrderStatus
from app.services.firestore_helpers import doc_to_dict, utc_now
from app.services.product_service import InsufficientStockError, ProductNotFoundError, get_product

logger = logging.getLogger(__name__)

COLLECTION = "orders"
PRODUCTS_COLLECTION = "products"


class OrderNotFoundError(Exception):
    pass


class InvalidOrderStateError(Exception):
    """Raised when an action is attempted on an order in the wrong status
    (e.g. confirming an already-cancelled order)."""


def _collection():
    return get_firestore_client().collection(COLLECTION)


def create_order(data: OrderCreate) -> Order:
    """
    Validate each cart line against the live product catalog (price, variant
    availability, active flag, sufficient stock to *place* the order) and
    snapshot product name/price onto the order. Does not touch stock yet.
    """
    enriched_items: List[OrderItem] = []

    for line in data.items:
        product = get_product(line.product_id)  # raises ProductNotFoundError

        if not product.active:
            raise ValueError(f"Product '{product.name}' is no longer available")
        if product.has_variants:
            if not line.variant:
                raise ValueError(f"Please select a {product.variant_name.lower()} for '{product.name}'")
            if line.variant not in product.variant_options:
                raise ValueError(f"'{line.variant}' is not a valid {product.variant_name.lower()} for '{product.name}'")
        elif line.variant:
            raise ValueError(f"'{product.name}' does not have selectable options")
        if product.stock <= 0:
            raise ValueError(f"'{product.name}' is out of stock")
        if line.quantity > product.stock:
            raise InsufficientStockError(product.id, line.quantity, product.stock)

        enriched_items.append(
            OrderItem(
                product_id=product.id,
                variant=line.variant,
                quantity=line.quantity,
                product_name=product.name,
                unit_price=product.price,
            )
        )

    now = utc_now()
    payload = {
        "customer": data.customer.model_dump(),
        "items": [item.model_dump() for item in enriched_items],
        "total_amount": Order.compute_total(enriched_items),
        "status": OrderStatus.PENDING.value,
        "created_at": now,
        "updated_at": now,
    }

    _, doc_ref = _collection().add(payload)
    logger.info("Created order %s for %s (%d items)", doc_ref.id, data.customer.name, len(enriched_items))
    return get_order(doc_ref.id)


def get_order(order_id: str) -> Order:
    snapshot = _collection().document(order_id).get()
    if not snapshot.exists:
        raise OrderNotFoundError(order_id)
    return Order(**doc_to_dict(snapshot))


def list_orders(
    status: Optional[OrderStatus] = None,
    page: int = 1,
    limit: int = 20,
) -> OrderListResponse:
    page = max(page, 1)
    limit = max(1, min(limit, 100))

    query = _collection().order_by("created_at", direction=gcf.Query.DESCENDING)
    if status:
        query = query.where(filter=gcf.FieldFilter("status", "==", status.value))

    total = query.count().get()[0][0].value
    docs = list(query.limit(limit).offset((page - 1) * limit).stream())
    items = [Order(**doc_to_dict(d)) for d in docs]
    has_next = page * limit < total

    return OrderListResponse(items=items, page=page, limit=limit, total=total, has_next=has_next)


def confirm_order(order_id: str) -> Order:
    """
    Atomically: verify the order is still pending, verify every line item
    still has enough stock, deduct stock for every line item, and flip the
    order to `confirmed` -- all inside one Firestore transaction so it's
    all-or-nothing even under concurrent confirmations.
    """
    client = get_firestore_client()
    order_ref = client.collection(COLLECTION).document(order_id)

    @gcf.transactional
    def _txn(transaction: gcf.Transaction) -> Order:
        order_snapshot = order_ref.get(transaction=transaction)
        if not order_snapshot.exists:
            raise OrderNotFoundError(order_id)

        order_data = doc_to_dict(order_snapshot)
        if order_data["status"] != OrderStatus.PENDING.value:
            raise InvalidOrderStateError(
                f"Order {order_id} is '{order_data['status']}', not pending"
            )

        # Read all product docs first (Firestore transactions require all
        # reads before any writes).
        product_refs = {
            item["product_id"]: client.collection(PRODUCTS_COLLECTION).document(item["product_id"])
            for item in order_data["items"]
        }
        product_snapshots = {
            pid: ref.get(transaction=transaction) for pid, ref in product_refs.items()
        }

        for item in order_data["items"]:
            pid, qty = item["product_id"], item["quantity"]
            snap = product_snapshots[pid]
            if not snap.exists:
                raise ProductNotFoundError(pid)
            current_stock = snap.get("stock") or 0
            if current_stock < qty:
                raise InsufficientStockError(pid, qty, current_stock)

        # All validated -- now perform the writes.
        now = utc_now()
        for item in order_data["items"]:
            pid, qty = item["product_id"], item["quantity"]
            current_stock = product_snapshots[pid].get("stock") or 0
            transaction.update(product_refs[pid], {"stock": current_stock - qty, "updated_at": now})

        transaction.update(order_ref, {"status": OrderStatus.CONFIRMED.value, "updated_at": now})

        order_data["status"] = OrderStatus.CONFIRMED.value
        order_data["updated_at"] = now
        return Order(**order_data)

    result = _txn(client.transaction())
    logger.info("Confirmed order %s and deducted stock for %d items", order_id, len(result.items))
    return result


def cancel_order(order_id: str) -> Order:
    doc_ref = _collection().document(order_id)
    snapshot = doc_ref.get()
    if not snapshot.exists:
        raise OrderNotFoundError(order_id)

    current_status = snapshot.get("status")
    if current_status == OrderStatus.CANCELLED.value:
        raise InvalidOrderStateError(f"Order {order_id} is already cancelled")

    doc_ref.update({"status": OrderStatus.CANCELLED.value, "updated_at": utc_now()})
    logger.info("Cancelled order %s (was '%s')", order_id, current_status)
    return get_order(order_id)
