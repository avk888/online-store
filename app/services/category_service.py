"""Category service. Small collection, so no pagination -- just list/create/update."""

import logging
from typing import List

from app.firebase.firebase_config import get_firestore_client
from app.models.category import Category, CategoryCreate, CategoryUpdate
from app.services.firestore_helpers import doc_to_dict, utc_now

logger = logging.getLogger(__name__)

COLLECTION = "categories"


class CategoryNotFoundError(Exception):
    pass


def _collection():
    return get_firestore_client().collection(COLLECTION)


def list_categories(include_inactive: bool = False) -> List[Category]:
    query = _collection()
    docs = query.stream()
    categories = [Category(**doc_to_dict(d)) for d in docs]
    if not include_inactive:
        categories = [c for c in categories if c.active]
    return sorted(categories, key=lambda c: c.name.lower())


def create_category(data: CategoryCreate) -> Category:
    now = utc_now()
    payload = {**data.model_dump(), "created_at": now, "updated_at": now}
    _, doc_ref = _collection().add(payload)
    logger.info("Created category '%s' (id=%s)", data.name, doc_ref.id)
    snapshot = doc_ref.get()
    return Category(**doc_to_dict(snapshot))


def update_category(category_id: str, data: CategoryUpdate) -> Category:
    doc_ref = _collection().document(category_id)
    snapshot = doc_ref.get()
    if not snapshot.exists:
        raise CategoryNotFoundError(category_id)

    updates = {k: v for k, v in data.model_dump(exclude_unset=True).items() if v is not None}
    updates["updated_at"] = utc_now()
    doc_ref.update(updates)

    return Category(**doc_to_dict(doc_ref.get()))
