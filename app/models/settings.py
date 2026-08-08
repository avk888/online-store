"""
Store settings.

A single Firestore document (`settings/store`) holding the store's
brandable/contact details and integration hooks, editable from the admin
panel (Settings page) instead of being hardcoded or requiring a redeploy
to change. Everything here has a sensible generic default so a
freshly-set-up store looks reasonable before an admin has touched Settings
at all.
"""

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field, field_validator


class StoreSettingsUpdate(BaseModel):
    """Payload for PUT /admin/settings. All fields optional (partial update)."""

    store_name: Optional[str] = Field(None, min_length=1, max_length=80)
    tagline: Optional[str] = Field(None, max_length=140)
    hero_headline: Optional[str] = Field(None, max_length=200)
    hero_subtext: Optional[str] = Field(None, max_length=300)
    footer_about: Optional[str] = Field(None, max_length=400)
    contact_email: Optional[str] = Field(None, max_length=150)
    contact_phone: Optional[str] = Field(None, max_length=40)
    whatsapp_number: Optional[str] = Field(
        None, max_length=20, description="Digits only, with country code, no symbols (e.g. 15551234567)"
    )
    instagram_url: Optional[str] = Field(None, max_length=200)
    currency_symbol: Optional[str] = Field(None, min_length=1, max_length=5)
    order_webhook_url: Optional[str] = Field(
        None, max_length=500, description="POSTed with order details whenever an order is placed or confirmed"
    )
    public_base_url: Optional[str] = Field(
        None, max_length=200, description="Live site URL (e.g. https://shop.example.com), used to build order-status links sent to webhooks"
    )

    @field_validator("whatsapp_number")
    @classmethod
    def clean_whatsapp_number(cls, v: Optional[str]) -> Optional[str]:
        if not v:
            return v
        digits = "".join(ch for ch in v if ch.isdigit())
        return digits or None

    @field_validator("order_webhook_url", "public_base_url")
    @classmethod
    def validate_url(cls, v: Optional[str]) -> Optional[str]:
        if not v:
            return v
        v = v.strip().rstrip("/")
        if not (v.startswith("https://") or v.startswith("http://")):
            raise ValueError("URL must start with http:// or https://")
        return v


class StoreSettings(BaseModel):
    """Full settings record, always readable even before any admin edit (see defaults)."""

    store_name: str = "Online Store"
    tagline: str = "Quality products, delivered to your door."
    hero_headline: str = "Everything you need, in one place."
    hero_subtext: str = "Considered products, honestly priced, delivered to your door. Pay only when it arrives."
    footer_about: str = "A general store built for straightforward, cash-on-delivery shopping."
    contact_email: str = ""
    contact_phone: str = ""
    whatsapp_number: str = ""  # digits only with country code, e.g. "15551234567" -- used to build wa.me links
    instagram_url: str = ""
    currency_symbol: str = "$"
    order_webhook_url: str = ""
    public_base_url: str = ""
    updated_at: Optional[datetime] = None

    @property
    def whatsapp_link(self) -> str:
        return f"https://wa.me/{self.whatsapp_number}" if self.whatsapp_number else ""
