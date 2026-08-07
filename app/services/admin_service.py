"""
Admin allow-list service.

Signing in with Firebase Authentication only proves *who* someone is; it
doesn't prove they're allowed into the admin panel. The `admins` Firestore
collection (keyed by Firebase Auth UID) is that allow-list -- a document
must exist there for a successfully-authenticated user to be treated as an
admin. Add/remove admins by adding/removing documents in that collection
(directly in the Firebase console, or via create_admin_record below).
"""

import logging

from app.firebase.firebase_config import get_firestore_client
from app.models.admin import Admin
from app.services.firestore_helpers import utc_now

logger = logging.getLogger(__name__)

COLLECTION = "admins"


class AdminNotFoundError(Exception):
    """Raised when a Firebase-authenticated user has no matching admins/{uid} doc."""


def _collection():
    return get_firestore_client().collection(COLLECTION)


def get_admin_by_uid(uid: str) -> Admin:
    snapshot = _collection().document(uid).get()
    if not snapshot.exists:
        raise AdminNotFoundError(uid)
    data = snapshot.to_dict() or {}
    data["uid"] = snapshot.id
    return Admin(**data)


def create_admin_record(uid: str, email: str, display_name: str = "") -> Admin:
    """
    Grant admin-panel access to an existing Firebase Auth user. Typically run
    once via a small setup script after creating the user in Firebase
    Authentication -- see README's admin bootstrap instructions.
    """
    payload = {"email": email, "display_name": display_name, "created_at": utc_now()}
    _collection().document(uid).set(payload)
    logger.info("Granted admin access to uid=%s (%s)", uid, email)
    return get_admin_by_uid(uid)
