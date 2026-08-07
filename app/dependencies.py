"""
Admin authentication dependencies.

Two flavors are needed because JSON API routes and server-rendered page
routes should fail differently:
  - JSON API (app/routes/admin.py): unauthenticated -> 401 JSON response
  - Pages (app/routes/admin_pages.py): unauthenticated -> redirect to
    /admin/login (handled by the AdminAuthRequired exception + its handler
    in app/main.py, since FastAPI dependencies can't return a redirect
    response directly without special-casing every route)
"""

import logging
from typing import Optional

from fastapi import Depends, HTTPException, Request, status

from app.config import settings
from app.models.admin import Admin
from app.services.admin_service import AdminNotFoundError, get_admin_by_uid
from app.services.auth_service import InvalidCredentialsError, verify_session_cookie

logger = logging.getLogger(__name__)


class AdminAuthRequired(Exception):
    """Raised by page routes to trigger a redirect to /admin/login."""

    def __init__(self, next_path: str = "/admin"):
        self.next_path = next_path


def get_current_admin(request: Request) -> Optional[Admin]:
    """
    Resolve the current admin from the session cookie, or None if there
    isn't a valid, allow-listed admin session. Never raises.
    """
    cookie = request.cookies.get(settings.admin_session_cookie_name)
    if not cookie:
        return None

    try:
        claims = verify_session_cookie(cookie)
    except InvalidCredentialsError:
        return None

    uid = claims.get("uid") or claims.get("sub")
    if not uid:
        return None

    try:
        return get_admin_by_uid(uid)
    except AdminNotFoundError:
        logger.warning("Firebase user %s authenticated but is not in the admins allow-list", uid)
        return None
    except Exception:
        logger.exception("Failed to look up admin record for uid=%s", uid)
        return None


def require_admin_api(admin: Optional[Admin] = Depends(get_current_admin)) -> Admin:
    """Dependency for JSON admin API routes -- 401s cleanly on failure."""
    if admin is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Admin authentication required.",
        )
    return admin


def require_admin_page(request: Request) -> Admin:
    """Dependency for server-rendered admin pages -- redirects on failure."""
    admin = get_current_admin(request)
    if admin is None:
        raise AdminAuthRequired(next_path=request.url.path)
    return admin
