"""
Product models.

Firestore is schemaless, so these Pydantic models are what give the
`products` collection a consistent, validated shape as data moves in and out
of the app. We use separate models for create/update/read so that:
  - clients creating a product can't set `id` / `created_at` themselves
  - partial updates (PATCH-like PUT) don't require every field
  - reads always include server-assigned fields

Variants: this is a general-purpose store, so products aren't assumed to
have any particular kind of option. A product may have NO variant
(`variant_name` is empty/None, `variant_options` is empty -- just add
straight to cart), or ONE admin-defined variant dimension with whatever
values make sense for that product ("Size": ["S","M","L"], "Color":
["Red","Blue"], "Format": ["Digital","Physical"], etc.). This intentionally
does not support a full multi-dimension variant matrix (e.g. Size x Color
as separate SKUs) -- stock is tracked at the product level, not per variant
value -- which keeps the model simple while covering the common single-axis
case. A true SKU-matrix system would be a reasonable future extension.
"""

from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, Field, field_validator


class ProductBase(BaseModel):
    name: str = Field(..., min_length=1, max_length=200)
    description: str = Field("", max_length=4000)
    category: str = Field(..., min_length=1, max_length=100)
    price: float = Field(..., gt=0, description="Price in the store's base currency")
    stock: int = Field(..., ge=0)
    variant_name: Optional[str] = Field(
        None, max_length=50, description="Label for this product's variant dimension, e.g. 'Size' or 'Color'. Leave empty for no variants."
    )
    variant_options: List[str] = Field(
        default_factory=list, description="Selectable values for variant_name, e.g. ['S','M','L']. Leave empty for no variants."
    )
    image_urls: List[str] = Field(default_factory=list)
    active: bool = True

    @field_validator("image_urls")
    @classmethod
    def limit_image_count(cls, v: List[str]) -> List[str]:
        if len(v) > 10:
            raise ValueError("A product may have at most 10 images")
        return v

    @field_validator("variant_options")
    @classmethod
    def limit_variant_options(cls, v: List[str]) -> List[str]:
        if len(v) > 30:
            raise ValueError("A product may have at most 30 variant options")
        cleaned = [opt.strip() for opt in v if opt.strip()]
        if len(cleaned) != len(set(cleaned)):
            raise ValueError("Variant options must be unique")
        return cleaned

    @field_validator("variant_name")
    @classmethod
    def strip_variant_name(cls, v: Optional[str]) -> Optional[str]:
        return v.strip() if v and v.strip() else None

    @property
    def has_variants(self) -> bool:
        return bool(self.variant_name and self.variant_options)


class ProductCreate(ProductBase):
    """Payload for POST /admin/products"""

    pass


class ProductUpdate(BaseModel):
    """
    Payload for PUT /admin/products/{id}.
    All fields optional -- only supplied fields are updated (partial update).
    """

    name: Optional[str] = Field(None, min_length=1, max_length=200)
    description: Optional[str] = Field(None, max_length=4000)
    category: Optional[str] = Field(None, min_length=1, max_length=100)
    price: Optional[float] = Field(None, gt=0)
    stock: Optional[int] = Field(None, ge=0)
    variant_name: Optional[str] = Field(None, max_length=50)
    variant_options: Optional[List[str]] = None
    image_urls: Optional[List[str]] = None
    active: Optional[bool] = None


class Product(ProductBase):
    """Full product record as read back from Firestore."""

    id: str
    created_at: datetime
    updated_at: datetime

    @property
    def in_stock(self) -> bool:
        return self.stock > 0 and self.active

    model_config = {
        "json_schema_extra": {
            "example": {
                "id": "abc123",
                "name": "Wireless Headphones",
                "description": "Over-ear headphones with active noise cancellation.",
                "category": "electronics",
                "price": 89.99,
                "stock": 12,
                "variant_name": "Color",
                "variant_options": ["Black", "White"],
                "image_urls": ["https://storage.googleapis.com/.../img1.jpg"],
                "active": True,
                "created_at": "2026-01-01T10:00:00Z",
                "updated_at": "2026-01-01T10:00:00Z",
            }
        }
    }


class ProductListResponse(BaseModel):
    """Paginated list response for GET /products"""

    items: List[Product]
    page: int
    limit: int
    total: int
    has_next: bool
