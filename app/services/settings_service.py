"""
Store settings service.

Backed by a single Firestore document (`settings/store`). Since this is read
on essentially every page render (it feeds the navbar/footer/hero), it's
cached in-process for a short TTL rather than hitting Firestore on every
request -- an admin edit becomes visible within a few seconds, not
instantly, which is a fine trade-off for a "store name and tagline" doc.
"""

import logging
import time
from typing import Optional

from app.firebase.firebase_config import get_firestore_client
from app.models.settings import StoreSettings, StoreSettingsUpdate
from app.services.firestore_helpers import utc_now

logger = logging.getLogger(__name__)

DOC_PATH = ("settings", "store")
CACHE_TTL_SECONDS = 30

_cache: Optional[StoreSettings] = None
_cache_time: float = 0.0


def _doc_ref():
    client = get_firestore_client()
    collection, doc_id = DOC_PATH
    return client.collection(collection).document(doc_id)


def get_settings(force_refresh: bool = False) -> StoreSettings:
    """
    Return the current store settings. Falls back to defaults (rather than
    raising) if Firestore is unreachable or unconfigured, so a broken/missing
    settings doc never takes down page rendering.
    """
    global _cache, _cache_time

    if not force_refresh and _cache is not None and (time.monotonic() - _cache_time) < CACHE_TTL_SECONDS:
        return _cache

    try:
        snapshot = _doc_ref().get()
        data = snapshot.to_dict() if snapshot.exists else {}
        settings = StoreSettings(**(data or {}))
    except Exception:
        logger.exception("Failed to load store settings; falling back to defaults")
        settings = _cache if _cache is not None else StoreSettings()

    _cache = settings
    _cache_time = time.monotonic()
    return settings


def update_settings(data: StoreSettingsUpdate) -> StoreSettings:
    global _cache, _cache_time

    updates = {k: v for k, v in data.model_dump(exclude_unset=True).items() if v is not None}
    updates["updated_at"] = utc_now()

    _doc_ref().set(updates, merge=True)
    logger.info("Updated store settings: %s", list(updates.keys()))

    return get_settings(force_refresh=True)
