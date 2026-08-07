"""
Admin models.

Admin identity/auth is delegated to Firebase Authentication -- this app does
not store passwords itself. The `admins` Firestore collection is a small
allow-list mapping a Firebase Auth UID to store-specific profile info
(display name, role), so that "has a Firebase account" and "is allowed into
the admin panel" are kept separate.
"""

from datetime import datetime

from pydantic import BaseModel, EmailStr, Field


class AdminLogin(BaseModel):
    """Payload for the admin login form. Verified against Firebase Auth."""

    email: EmailStr
    password: str = Field(..., min_length=6)


class Admin(BaseModel):
    """Record in the `admins` Firestore collection, keyed by Firebase UID."""

    uid: str
    email: EmailStr
    display_name: str = ""
    created_at: datetime
