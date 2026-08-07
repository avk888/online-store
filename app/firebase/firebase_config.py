"""
Firebase Admin SDK bootstrap.

This module is intentionally defensive: in local/dev environments without
real Firebase credentials, importing the app should not crash. Instead we
log a clear warning and let any code that actually *uses* Firestore/Storage
fail loudly and specifically when it's called (see get_firestore_client()).

Credentials are resolved in this order (see _build_credentials): an explicit
FIREBASE_CREDENTIALS_JSON env var, a FIREBASE_CREDENTIALS_PATH file, or
Application Default Credentials (the recommended path in production on GCP
-- e.g. Cloud Run with a service account attached needs no key file at all).
Once any of those is available, everything wires up transparently -- no
code changes needed elsewhere in the app.
"""

import json
import logging
from pathlib import Path
from typing import Optional

import firebase_admin
from firebase_admin import credentials, firestore, storage
from google.cloud.firestore import Client as FirestoreClient
from google.cloud.storage import Bucket

from app.config import settings

logger = logging.getLogger(__name__)

_firebase_app: Optional[firebase_admin.App] = None
_firestore_client: Optional[FirestoreClient] = None
_storage_bucket: Optional[Bucket] = None


class FirebaseNotConfiguredError(RuntimeError):
    """Raised when Firestore/Storage is accessed but credentials are missing."""


def _build_credentials() -> Optional[credentials.Base]:
    """
    Resolve Firebase Admin credentials, in priority order:
      1. FIREBASE_CREDENTIALS_JSON (service account JSON pasted into env var)
      2. FIREBASE_CREDENTIALS_PATH (service account JSON file on disk)
      3. Application Default Credentials -- used automatically when running
         on GCP (Cloud Run, GCE, GKE, Cloud Functions) with a service
         account attached, so production deployments don't need a
         downloaded key file at all. Locally, this only works if you've run
         `gcloud auth application-default login`; otherwise it's skipped
         silently and we fall through to "not configured".
    """
    if settings.firebase_credentials_json:
        try:
            info = json.loads(settings.firebase_credentials_json)
            return credentials.Certificate(info)
        except (json.JSONDecodeError, ValueError) as exc:
            logger.error("FIREBASE_CREDENTIALS_JSON is set but invalid: %s", exc)
            return None

    if settings.firebase_credentials_path:
        path = Path(settings.firebase_credentials_path)
        if path.is_file():
            return credentials.Certificate(str(path))
        logger.warning(
            "Firebase credentials file not found at '%s'. Falling back to "
            "Application Default Credentials (expected on GCP; will fail "
            "locally unless `gcloud auth application-default login` was run).",
            path,
        )

    try:
        return credentials.ApplicationDefault()
    except Exception as exc:
        logger.debug("Application Default Credentials not available: %s", exc)
        return None


def init_firebase() -> None:
    """
    Initialize the Firebase Admin app exactly once. Safe to call multiple
    times (e.g. under uvicorn --reload) -- subsequent calls are no-ops.
    """
    global _firebase_app

    if _firebase_app is not None or firebase_admin._apps:
        logger.debug("Firebase already initialized; skipping.")
        return

    cred = _build_credentials()
    if cred is None:
        logger.warning(
            "Starting without valid Firebase credentials (placeholder mode). "
            "Set FIREBASE_CREDENTIALS_JSON / FIREBASE_CREDENTIALS_PATH in "
            "your .env for local dev, or attach a service account with the "
            "right IAM roles when running on GCP (Application Default "
            "Credentials), before using any product/order/admin features."
        )
        return

    _firebase_app = firebase_admin.initialize_app(
        cred,
        {
            "projectId": settings.firebase_project_id,
            "storageBucket": settings.firebase_storage_bucket,
        },
    )
    logger.info("Firebase initialized for project '%s'.", settings.firebase_project_id)


def get_firestore_client() -> FirestoreClient:
    """Return a cached Firestore client, initializing Firebase if needed."""
    global _firestore_client

    if _firestore_client is None:
        init_firebase()
        if not firebase_admin._apps:
            raise FirebaseNotConfiguredError(
                "Firestore was requested but Firebase credentials are not "
                "configured. Set FIREBASE_CREDENTIALS_JSON or "
                "FIREBASE_CREDENTIALS_PATH in your .env file."
            )
        _firestore_client = firestore.client()

    return _firestore_client


def get_storage_bucket() -> Bucket:
    """Return a cached Storage bucket handle, initializing Firebase if needed."""
    global _storage_bucket

    if _storage_bucket is None:
        init_firebase()
        if not firebase_admin._apps:
            raise FirebaseNotConfiguredError(
                "Firebase Storage was requested but Firebase credentials are "
                "not configured. Set FIREBASE_CREDENTIALS_JSON or "
                "FIREBASE_CREDENTIALS_PATH in your .env file."
            )
        _storage_bucket = storage.bucket()

    return _storage_bucket
