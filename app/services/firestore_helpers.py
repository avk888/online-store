"""Small shared utilities used across the Firestore-backed services."""

from datetime import datetime, timezone
from typing import Any, Dict

from google.cloud.firestore import DocumentSnapshot


def doc_to_dict(snapshot: DocumentSnapshot) -> Dict[str, Any]:
    """Convert a Firestore DocumentSnapshot into a dict with `id` included."""
    data = snapshot.to_dict() or {}
    data["id"] = snapshot.id
    return data


def utc_now() -> datetime:
    return datetime.now(timezone.utc)
