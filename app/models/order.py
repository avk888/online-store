"""
Order models.

Orders are created by customers at checkout (Cash on Delivery only, per the
spec) and progress through a simple status lifecycle:

    pending --confirm--> confirmed
    pending --cancel-->  cancelled
    confirmed --cancel--> cancelled

Stock is deducted atomically at ORDER PLACEMENT time (checkout), not at
confirmation -- this reserves inventory the moment someone actually checks
out, so the same last unit can't be "successfully" ordered by several
concurrent shoppers. If an order is later cancelled (from pending OR from
confirmed), its stock is restored. See services/order_service.py.

`selected_variants` maps each of a product's variant group names to the
value the customer picked for that group, e.g. {"Size": "M", "Color":
"Red"} -- covering products with multiple independent variant dimensions,
or none at all (empty dict).
"""

from datetime import datetime
from enum import Enum
from typing import Dict, List, Optional

from pydantic import BaseModel, Field, field_validator


class OrderStatus(str, Enum):
    PENDING = "pending"
    CONFIRMED = "confirmed"
    CANCELLED = "cancelled"


class OrderItemInput(BaseModel):
    """What the customer's browser sends for each cart line item."""

    product_id: str = Field(..., min_length=1)
    selected_variants: Dict[str, str] = Field(
        default_factory=dict, description="Maps each variant group name to the selected value, e.g. {'Size': 'M'}"
    )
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

    @property
    def variant_display(self) -> str:
        """Human-readable summary, e.g. 'Size: M, Color: Red'. Empty string if no variants selected."""
        return ", ".join(f"{name}: {value}" for name, value in self.selected_variants.items())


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
