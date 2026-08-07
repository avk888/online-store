"""
Firebase Authentication integration.

Flow (standard Firebase "session cookie" pattern -- avoids storing passwords
or long-lived tokens in this app at all):

  1. Admin login page (client-side JS, Firebase Web SDK) signs the admin in
     with email/password directly against Firebase Auth, and obtains a
     short-lived Firebase ID token.
  2. That ID token is POSTed to this backend (/admin/session), which verifies
     it, checks the `admins` Firestore allow-list, and -- only if both pass
     -- mints a longer-lived Firebase *session cookie* and sets it as an
     httponly cookie.
  3. Subsequent admin requests are authenticated by verifying that session
     cookie (see app/dependencies.py), never the raw password or ID token.
"""

import logging
from datetime import timedelta

from firebase_admin import auth as firebase_auth

from app.config import settings
from app.firebase.firebase_config import init_firebase

logger = logging.getLogger(__name__)

SESSION_COOKIE_EXPIRES = timedelta(minutes=settings.admin_session_expire_minutes)


class InvalidCredentialsError(Exception):
    """Raised when an ID token fails verification or has expired."""


def verify_id_token(id_token: str) -> dict:
    init_firebase()
    try:
        return firebase_auth.verify_id_token(id_token)
    except Exception as exc:
        logger.warning("ID token verification failed: %s", exc)
        raise InvalidCredentialsError("Invalid or expired sign-in token") from exc


def create_session_cookie(id_token: str) -> str:
    """
    Exchange a verified Firebase ID token for a session cookie value.
    Firebase re-verifies the token internally, so callers should still call
    verify_id_token() first if they need the decoded claims (e.g. the uid)
    for an allow-list check before minting the cookie.
    """
    init_firebase()
    try:
        return firebase_auth.create_session_cookie(id_token, expires_in=SESSION_COOKIE_EXPIRES)
    except Exception as exc:
        logger.warning("Failed to create session cookie: %s", exc)
        raise InvalidCredentialsError("Could not start an admin session") from exc


def verify_session_cookie(session_cookie: str) -> dict:
    init_firebase()
    try:
        return firebase_auth.verify_session_cookie(session_cookie, check_revoked=True)
    except Exception as exc:
        logger.debug("Session cookie verification failed: %s", exc)
        raise InvalidCredentialsError("Admin session is invalid or has expired") from exc


def revoke_sessions(uid: str) -> None:
    """Used on logout-everywhere / security-sensitive admin changes."""
    init_firebase()
    firebase_auth.revoke_refresh_tokens(uid)
