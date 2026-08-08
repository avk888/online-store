"""
Order service.

Stock-timing design: stock is deducted atomically at ORDER PLACEMENT time
(checkout, i.e. create_order), not deferred to admin confirmation. This is
the standard "reserve on checkout" pattern -- it prevents several
concurrent shoppers from all "successfully" ordering the same last unit,
which a defer-to-confirm design would only catch later (at confirm time,
forcing an admin to apologize and reject an order after the fact). The
trade-off: an order that's never confirmed *or* cancelled keeps its stock
reserved indefinitely, so this app now ships a dedicated Pending Orders
admin page (see app/routes/admin_pages.py) to make working through that
queue promptly the normal workflow, rather than something that piles up.

Order lifecycle and what happens to stock at each transition:

    (checkout)  ---create_order--->  pending      [stock deducted here]
    pending     ---confirm_order-->  confirmed    [stock unchanged -- already reserved]
    pending     ---cancel_order--->  cancelled    [stock restored]
    confirmed   ---cancel_order--->  cancelled    [stock restored]

Every multi-document mutation (creating an order while decrementing several
products' stock; restoring several products' stock while cancelling an
order) happens inside a single Firestore transaction, so it's atomic even
under concurrent requests.
"""

import logging
from typing import Dict, List, Optional

from google.cloud import firestore as gcf

from app.firebase.firebase_config import get_firestore_client
from app.models.order import Order, OrderCreate, OrderItem, OrderListResponse, OrderStatus
from app.models.product import Product
from app.services.firestore_helpers import utc_now
from app.services.product_service import InsufficientStockError, ProductNotFoundError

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


def _order_from_doc(order_id: str, data: dict) -> Order:
    payload = dict(data)
    payload["id"] = order_id
    return Order(**payload)


def create_order(data: OrderCreate) -> Order:
    """
    Validate every cart line against the live product catalog (active,
    correct variant selections, sufficient combined stock), then -- all in
    one Firestore transaction -- decrement stock for every product involved
    and create the order document. Either the whole thing succeeds or none
    of it does; a cart that fails validation never touches stock at all.
    """
    client = get_firestore_client()
    order_ref = client.collection(COLLECTION).document()  # pre-allocate an ID

    # A product can appear in more than one cart line (e.g. same product,
    # two different variant selections) -- Firestore transactions don't
    # allow multiple .update() calls against the same document, so we
    # aggregate the total requested quantity per product up front and
    # write a single combined decrement per product.
    product_ids = {line.product_id for line in data.items}
    product_refs = {pid: client.collection(PRODUCTS_COLLECTION).document(pid) for pid in product_ids}
    requested_qty_by_product: Dict[str, int] = {}
    for line in data.items:
        requested_qty_by_product[line.product_id] = requested_qty_by_product.get(line.product_id, 0) + line.quantity

    @gcf.transactional
    def _txn(transaction: gcf.Transaction) -> Order:
        # --- Reads first (Firestore transactions require this) ---
        snapshots = {pid: ref.get(transaction=transaction) for pid, ref in product_refs.items()}

        products: Dict[str, Product] = {}
        for pid, snap in snapshots.items():
            if not snap.exists:
                raise ProductNotFoundError(pid)
            pdata = snap.to_dict() or {}
            pdata["id"] = snap.id
            products[pid] = Product(**pdata)

        # Validate per-product aggregate stock first.
        for pid, requested_total in requested_qty_by_product.items():
            product = products[pid]
            if not product.active:
                raise ValueError(f"Product '{product.name}' is no longer available")
            if product.stock <= 0:
                raise ValueError(f"'{product.name}' is out of stock")
            if requested_total > product.stock:
                raise InsufficientStockError(pid, requested_total, product.stock)

        # Validate + build each line item (variant selections, snapshot name/price).
        order_items: List[OrderItem] = []
        for line in data.items:
            product = products[line.product_id]

            if product.has_variants:
                group_names = {g.name for g in product.variant_groups}
                selected_names = set(line.selected_variants.keys())
                if selected_names != group_names:
                    missing = sorted(group_names - selected_names)
                    raise ValueError(f"Please select {', '.join(missing)} for '{product.name}'")
                for group in product.variant_groups:
                    chosen = line.selected_variants.get(group.name)
                    if chosen not in group.options:
                        raise ValueError(f"'{chosen}' is not a valid {group.name} for '{product.name}'")
            elif line.selected_variants:
                raise ValueError(f"'{product.name}' does not have selectable options")

            order_items.append(
                OrderItem(
                    product_id=product.id,
                    selected_variants=line.selected_variants,
                    quantity=line.quantity,
                    product_name=product.name,
                    unit_price=product.price,
                )
            )

        # --- Writes ---
        now = utc_now()
        for pid, requested_total in requested_qty_by_product.items():
            new_stock = products[pid].stock - requested_total
            transaction.update(product_refs[pid], {"stock": new_stock, "updated_at": now})

        payload = {
            "customer": data.customer.model_dump(),
            "items": [item.model_dump() for item in order_items],
            "total_amount": Order.compute_total(order_items),
            "status": OrderStatus.PENDING.value,
            "created_at": now,
            "updated_at": now,
        }
        transaction.set(order_ref, payload)

        return _order_from_doc(order_ref.id, payload)

    result = _txn(client.transaction())
    logger.info(
        "Created order %s for %s (%d items, stock reserved for %d product(s))",
        result.id, data.customer.name, len(result.items), len(requested_qty_by_product),
    )
    return result


def get_order(order_id: str) -> Order:
    snapshot = _collection().document(order_id).get()
    if not snapshot.exists:
        raise OrderNotFoundError(order_id)
    return _order_from_doc(snapshot.id, snapshot.to_dict() or {})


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
    items = [_order_from_doc(d.id, d.to_dict() or {}) for d in docs]
    has_next = page * limit < total

    return OrderListResponse(items=items, page=page, limit=limit, total=total, has_next=has_next)


def confirm_order(order_id: str) -> Order:
    """
    Marks a pending order confirmed. Stock was already reserved when the
    order was placed (see create_order), so this only needs to flip the
    status -- still done transactionally to guard against a double-confirm
    race (e.g. two admins clicking Confirm at the same moment).
    """
    client = get_firestore_client()
    order_ref = client.collection(COLLECTION).document(order_id)

    @gcf.transactional
    def _txn(transaction: gcf.Transaction) -> Order:
        snapshot = order_ref.get(transaction=transaction)
        if not snapshot.exists:
            raise OrderNotFoundError(order_id)

        order_data = snapshot.to_dict() or {}
        if order_data.get("status") != OrderStatus.PENDING.value:
            raise InvalidOrderStateError(f"Order {order_id} is '{order_data.get('status')}', not pending")

        now = utc_now()
        transaction.update(order_ref, {"status": OrderStatus.CONFIRMED.value, "updated_at": now})

        order_data["status"] = OrderStatus.CONFIRMED.value
        order_data["updated_at"] = now
        return _order_from_doc(order_id, order_data)

    result = _txn(client.transaction())
    logger.info("Confirmed order %s", order_id)
    return result


def cancel_order(order_id: str) -> Order:
    """
    Cancels an order (from pending OR confirmed) and restores stock for
    every line item, atomically, in one transaction. Safe to call from
    either starting status because stock is deducted exactly once (at
    placement) and this is the only path that ever adds it back -- so
    whichever status the order was cancelled from, the restore is correct
    and happens exactly once.
    """
    client = get_firestore_client()
    order_ref = client.collection(COLLECTION).document(order_id)

    @gcf.transactional
    def _txn(transaction: gcf.Transaction) -> Order:
        order_snapshot = order_ref.get(transaction=transaction)
        if not order_snapshot.exists:
            raise OrderNotFoundError(order_id)

        order_data = order_snapshot.to_dict() or {}
        current_status = order_data.get("status")
        if current_status == OrderStatus.CANCELLED.value:
            raise InvalidOrderStateError(f"Order {order_id} is already cancelled")

        # Aggregate quantity per product (same reasoning as create_order --
        # a product may appear in more than one line item).
        restore_qty_by_product: Dict[str, int] = {}
        for item in order_data.get("items", []):
            pid, qty = item["product_id"], item["quantity"]
            restore_qty_by_product[pid] = restore_qty_by_product.get(pid, 0) + qty

        product_refs = {
            pid: client.collection(PRODUCTS_COLLECTION).document(pid) for pid in restore_qty_by_product
        }
        # Reads before writes.
        snapshots = {pid: ref.get(transaction=transaction) for pid, ref in product_refs.items()}

        now = utc_now()
        for pid, restore_qty in restore_qty_by_product.items():
            snap = snapshots[pid]
            if not snap.exists:
                # Product was deleted after the order was placed -- nothing
                # to restore stock to; skip rather than fail the cancellation.
                logger.warning("Product %s no longer exists; skipping stock restore for order %s", pid, order_id)
                continue
            current_stock = snap.get("stock") or 0
            transaction.update(product_refs[pid], {"stock": current_stock + restore_qty, "updated_at": now})

        transaction.update(order_ref, {"status": OrderStatus.CANCELLED.value, "updated_at": now})

        order_data["status"] = OrderStatus.CANCELLED.value
        order_data["updated_at"] = now
        return _order_from_doc(order_id, order_data)

    result = _txn(client.transaction())
    logger.info("Cancelled order %s and restored stock for %d item line(s)", order_id, len(result.items))
    return result
