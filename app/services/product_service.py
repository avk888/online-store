"""
Product service.

Encapsulates all Firestore access for the `products` collection so routes
never talk to Firestore directly. Keeping this boundary makes it possible to
swap Firestore for something else later (or mock it in tests) without
touching route handlers.

Search note: Firestore has no native full-text search. We implement a
simple case-insensitive *prefix* search against a lowercased copy of the
name (`name_lower`), which is the standard Firestore workaround. For richer
search (substring/fuzzy), a dedicated search service (Algolia, Typesense,
Elasticsearch) would be the production answer -- flagged in README as a
future extension point.
"""

import logging
import math
from typing import List, Optional

from google.api_core.exceptions import NotFound
from google.cloud import firestore as gcf

from app.firebase.firebase_config import get_firestore_client
from app.models.product import Product, ProductCreate, ProductListResponse, ProductUpdate
from app.services.firestore_helpers import doc_to_dict, utc_now

logger = logging.getLogger(__name__)

COLLECTION = "products"


class ProductNotFoundError(Exception):
    pass


class InsufficientStockError(Exception):
    def __init__(self, product_id: str, requested: int, available: int):
        self.product_id = product_id
        self.requested = requested
        self.available = available
        super().__init__(
            f"Insufficient stock for product {product_id}: "
            f"requested {requested}, available {available}"
        )


def _collection():
    return get_firestore_client().collection(COLLECTION)


def list_products(
    category: Optional[str] = None,
    subcategory: Optional[str] = None,
    search: Optional[str] = None,
    page: int = 1,
    limit: int = 12,
    include_inactive: bool = False,
) -> ProductListResponse:
    """
    List products with optional category/subcategory/search filters and
    pagination. `subcategory` is only meaningful alongside `category` (it's
    a nested filter, not a standalone one) -- see
    firestore.indexes.json for the composite index this combination needs.

    NOTE: Firestore's `.offset()` re-reads and discards skipped documents
    server-side, so it's fine for a storefront's shallow page depths but not
    ideal for very deep pagination on a large catalog. For a small-to-medium
    store this is a reasonable, simple starting point.
    """
    page = max(page, 1)
    limit = max(1, min(limit, 100))

    query: gcf.Query = _collection()

    if not include_inactive:
        query = query.where(filter=gcf.FieldFilter("active", "==", True))
    if category:
        query = query.where(filter=gcf.FieldFilter("category", "==", category))
    if subcategory:
        query = query.where(filter=gcf.FieldFilter("subcategory", "==", subcategory))
    if search:
        search_lower = search.strip().lower()
        query = (
            query.order_by("name_lower")
            .where(filter=gcf.FieldFilter("name_lower", ">=", search_lower))
            .where(filter=gcf.FieldFilter("name_lower", "<=", search_lower + "\uf8ff"))
        )
    else:
        query = query.order_by("created_at", direction=gcf.Query.DESCENDING)

    # Total count for pagination metadata (separate lightweight aggregate query).
    total = query.count().get()[0][0].value

    paged_query = query.limit(limit).offset((page - 1) * limit)
    docs = list(paged_query.stream())

    items = [Product(**doc_to_dict(d)) for d in docs]
    has_next = page * limit < total

    return ProductListResponse(items=items, page=page, limit=limit, total=total, has_next=has_next)


def get_product(product_id: str) -> Product:
    snapshot = _collection().document(product_id).get()
    if not snapshot.exists:
        raise ProductNotFoundError(product_id)
    return Product(**doc_to_dict(snapshot))


def create_product(data: ProductCreate) -> Product:
    now = utc_now()
    payload = data.model_dump()
    payload["name_lower"] = data.name.strip().lower()
    payload["created_at"] = now
    payload["updated_at"] = now

    _, doc_ref = _collection().add(payload)
    logger.info("Created product '%s' (id=%s)", data.name, doc_ref.id)
    return get_product(doc_ref.id)


def update_product(product_id: str, data: ProductUpdate) -> Product:
    doc_ref = _collection().document(product_id)
    if not doc_ref.get().exists:
        raise ProductNotFoundError(product_id)

    updates = {k: v for k, v in data.model_dump(exclude_unset=True).items() if v is not None}
    if "name" in updates:
        updates["name_lower"] = updates["name"].strip().lower()
    updates["updated_at"] = utc_now()

    doc_ref.update(updates)
    logger.info("Updated product %s: %s", product_id, list(updates.keys()))
    return get_product(product_id)


def soft_delete_product(product_id: str) -> None:
    """Soft delete: mark inactive rather than removing the Firestore doc,
    so historical orders that reference this product remain meaningful."""
    doc_ref = _collection().document(product_id)
    if not doc_ref.get().exists:
        raise ProductNotFoundError(product_id)
    doc_ref.update({"active": False, "updated_at": utc_now()})
    logger.info("Soft-deleted product %s", product_id)


class ProductStillActiveError(Exception):
    """Raised when a hard delete is attempted on a still-active product."""


def hard_delete_product(product_id: str) -> None:
    """
    Permanently removes the Firestore document. Only allowed once a
    product is already inactive (soft-deleted) -- this is a deliberate
    two-step process (deactivate, then permanently delete) so an admin
    can't accidentally wipe out a live product in one click.

    Safe with respect to past orders: OrderItem snapshots product name and
    price at order time (see models/order.py), so it never depends on the
    product document still existing -- historical orders remain fully
    readable even after the product they reference is gone.
    """
    doc_ref = _collection().document(product_id)
    snapshot = doc_ref.get()
    if not snapshot.exists:
        raise ProductNotFoundError(product_id)

    data = snapshot.to_dict() or {}
    if data.get("active"):
        raise ProductStillActiveError(
            f"Product {product_id} is still active -- deactivate it before permanently deleting."
        )

    doc_ref.delete()
    logger.info("Permanently deleted product %s", product_id)


def decrement_stock(product_id: str, quantity: int) -> None:
    """
    Atomically decrement stock for a single product, raising
    InsufficientStockError instead of ever going negative.

    Standalone helper for single-product stock adjustments. Order placement
    itself uses a bespoke multi-product transaction in order_service.py
    (since it needs to validate/decrement several products *and* create the
    order document all atomically) rather than calling this in a loop.
    """
    client = get_firestore_client()
    doc_ref = client.collection(COLLECTION).document(product_id)

    @gcf.transactional
    def _txn(transaction: gcf.Transaction):
        snapshot = doc_ref.get(transaction=transaction)
        if not snapshot.exists:
            raise ProductNotFoundError(product_id)
        current_stock = snapshot.get("stock") or 0
        if current_stock < quantity:
            raise InsufficientStockError(product_id, quantity, current_stock)
        transaction.update(doc_ref, {"stock": current_stock - quantity, "updated_at": utc_now()})

    _txn(client.transaction())


def restore_stock(product_id: str, quantity: int) -> None:
    """
    Atomically add stock back to a single product -- used when a
    reserved-but-not-fulfilled order is cancelled. Standalone helper; order
    cancellation itself uses a bespoke multi-product transaction in
    order_service.py so restoring stock and flipping the order's status
    happen atomically together.
    """
    client = get_firestore_client()
    doc_ref = client.collection(COLLECTION).document(product_id)

    @gcf.transactional
    def _txn(transaction: gcf.Transaction):
        snapshot = doc_ref.get(transaction=transaction)
        if not snapshot.exists:
            raise ProductNotFoundError(product_id)
        current_stock = snapshot.get("stock") or 0
        transaction.update(doc_ref, {"stock": current_stock + quantity, "updated_at": utc_now()})

    _txn(client.transaction())


def low_stock_products(threshold: int) -> List[Product]:
    """Used by the admin dashboard to flag products running low."""
    query = (
        _collection()
        .where(filter=gcf.FieldFilter("active", "==", True))
        .where(filter=gcf.FieldFilter("stock", "<=", threshold))
        .order_by("stock")
    )
    return [Product(**doc_to_dict(d)) for d in query.stream()]


def list_distinct_categories(include_inactive: bool = False) -> List[str]:
    """
    Categories aren't a separately-managed collection -- whatever string an
    admin types into a product's Category field *is* the category. This
    scans products (projecting only the `category` field to keep reads
    cheap) and returns the sorted set of distinct values currently in use,
    so the shop page's filter and the product form's autocomplete always
    match reality with no separate "manage categories" step required.
    """
    query = _collection()
    if not include_inactive:
        query = query.where(filter=gcf.FieldFilter("active", "==", True))
    query = query.select(["category"])

    categories = set()
    for doc in query.stream():
        data = doc.to_dict() or {}
        category = (data.get("category") or "").strip()
        if category:
            categories.add(category)

    return sorted(categories, key=str.lower)


def list_distinct_subcategories(category: Optional[str] = None, include_inactive: bool = False) -> List[str]:
    """
    Same idea as list_distinct_categories, but for the (optional) nested
    `subcategory` field. Pass `category` to scope results to just that
    category's subcategories (e.g. for the shop page's nested filter, once
    a category is already selected); omit it to get every subcategory in
    use across the whole catalog (e.g. for the admin form's autocomplete).
    """
    query = _collection()
    if not include_inactive:
        query = query.where(filter=gcf.FieldFilter("active", "==", True))
    if category:
        query = query.where(filter=gcf.FieldFilter("category", "==", category))
    query = query.select(["subcategory"])

    subcategories = set()
    for doc in query.stream():
        data = doc.to_dict() or {}
        subcategory = (data.get("subcategory") or "").strip()
        if subcategory:
            subcategories.add(subcategory)

    return sorted(subcategories, key=str.lower)
