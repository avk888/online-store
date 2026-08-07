"""
Admin session endpoints. Not part of the main /admin/* CRUD API because they
run *before* an admin session exists (login) or specifically tear one down
(logout) -- see app/services/auth_service.py for the full flow explanation.
"""

import logging

from fastapi import APIRouter, HTTPException, Response, status
from pydantic import BaseModel

from app.config import settings
from app.services.admin_service import AdminNotFoundError, get_admin_by_uid
from app.services.auth_service import InvalidCredentialsError, create_session_cookie, verify_id_token

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/admin", tags=["admin-auth"])


class SessionCreate(BaseModel):
    id_token: str


@router.post("/session", status_code=status.HTTP_204_NO_CONTENT)
def create_admin_session(payload: SessionCreate, response: Response):
    """
    Exchange a Firebase ID token (obtained client-side after signing in)
    for an httponly session cookie. Rejects the sign-in if the
    authenticated Firebase user isn't in the `admins` Firestore allow-list,
    even if their Firebase credentials were correct.
    """
    try:
        claims = verify_id_token(payload.id_token)
    except InvalidCredentialsError:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Sign-in failed. Please try again.")

    uid = claims.get("uid") or claims.get("sub")
    try:
        get_admin_by_uid(uid)
    except AdminNotFoundError:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This account is not authorized for admin access.",
        )

    try:
        cookie_value = create_session_cookie(payload.id_token)
    except InvalidCredentialsError:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Could not start admin session.")

    response.set_cookie(
        key=settings.admin_session_cookie_name,
        value=cookie_value,
        max_age=settings.admin_session_expire_minutes * 60,
        httponly=True,
        secure=settings.is_production,
        samesite="lax",
        path="/",
    )


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def admin_logout(response: Response):
    response.delete_cookie(key=settings.admin_session_cookie_name, path="/")
