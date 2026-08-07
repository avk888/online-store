"""
Order models.

Orders are created by customers at checkout (Cash on Delivery only, per the
spec) and progress through a simple status lifecycle:

    pending --confirm--> confirmed
    pending --cancel-->  cancelled

Stock is intentionally NOT deducted at order-creation time -- only when an
admin confirms the order (see services/order_service.py). This avoids
holding stock hostage for orders that are never confirmed, while the
confirm step performs an atomic, race-safe deduction.

`variant` is a free-form string matched against the product's own
`variant_options` at order time (see order_service.create_order) rather
than a fixed enum, since different products may use entirely different
variant dimensions (size, color, format, ...) or none at all.
"""

from datetime import datetime
from enum import Enum
from typing import List, Optional

from pydantic import BaseModel, Field, field_validator


class OrderStatus(str, Enum):
    PENDING = "pending"
    CONFIRMED = "confirmed"
    CANCELLED = "cancelled"


class OrderItemInput(BaseModel):
    """What the customer's browser sends for each cart line item."""

    product_id: str = Field(..., min_length=1)
    variant: Optional[str] = Field(None, max_length=100, description="Selected variant value, if the product has variants")
    quantity: int = Field(..., gt=0, le=20)


class OrderItem(OrderItemInput):
    """
    Server-enriched line item, snapshotted at order time so that later price
    or name changes on the product don't retroactively alter past orders.
    """

    product_name: str
    unit_price: float = Field(..., gt=0)

    @property
    def line_total(self) -> float:
        return round(self.unit_price * self.quantity, 2)


class CustomerDetails(BaseModel):
    name: str = Field(..., min_length=1, max_length=150)
    phone: str = Field(..., min_length=7, max_length=20)
    address: str = Field(..., min_length=5, max_length=1000)

    @field_validator("phone")
    @classmethod
    def phone_digits_only(cls, v: str) -> str:
        cleaned = "".join(ch for ch in v if ch.isdigit() or ch == "+")
        if len(cleaned) < 7:
            raise ValueError("Phone number looks too short")
        return cleaned


class OrderCreate(BaseModel):
    """Payload for POST /orders (checkout submission)."""

    customer: CustomerDetails
    items: List[OrderItemInput] = Field(..., min_length=1, max_length=50)


class Order(BaseModel):
    """Full order record as read back from Firestore."""

    id: str
    customer: CustomerDetails
    items: List[OrderItem]
    total_amount: float
    status: OrderStatus = OrderStatus.PENDING
    created_at: datetime
    updated_at: datetime

    @staticmethod
    def compute_total(items: List[OrderItem]) -> float:
        return round(sum(item.line_total for item in items), 2)


class OrderListResponse(BaseModel):
    items: List[Order]
    page: int
    limit: int
    total: int
    has_next: bool
