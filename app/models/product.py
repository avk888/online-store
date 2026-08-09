"""
Product models.

Firestore is schemaless, so these Pydantic models are what give the
`products` collection a consistent, validated shape as data moves in and out
of the app. We use separate models for create/update/read so that:
  - clients creating a product can't set `id` / `created_at` themselves
  - partial updates (PATCH-like PUT) don't require every field
  - reads always include server-assigned fields

Variants: a product may have zero or more admin-defined variant GROUPS --
e.g. "Size" -> ["S","M","L"] and, independently, "Color" -> ["Red","Blue"]
and "Material" -> ["Cotton","Linen"] all on the same product. A customer
selects one value from each group before adding to cart.

This still tracks stock at the PRODUCT level, not per combination of
selected values -- i.e. one shared stock pool across every Size x Color x
Material combination, not independent stock per SKU. That keeps the model
simple while covering "this product comes in these options" for display
and ordering purposes. True per-combination stock (a real SKU matrix)
would need a bigger data model change (a `variants` subcollection with its
own stock counts per combination) -- a reasonable future extension if a
store needs it.
"""

from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, Field, field_validator, model_validator

MAX_VARIANT_GROUPS = 5
MAX_OPTIONS_PER_GROUP = 30


class VariantGroup(BaseModel):
    """One selectable attribute on a product, e.g. name='Size', options=['S','M','L']."""

    name: str = Field(..., min_length=1, max_length=50)
    options: List[str] = Field(..., min_length=1, max_length=MAX_OPTIONS_PER_GROUP)

    @field_validator("name")
    @classmethod
    def strip_name(cls, v: str) -> str:
        return v.strip()

    @field_validator("options")
    @classmethod
    def clean_options(cls, v: List[str]) -> List[str]:
        cleaned = [opt.strip() for opt in v if opt.strip()]
        if len(cleaned) != len(set(cleaned)):
            raise ValueError("Variant option values must be unique within a group")
        if not cleaned:
            raise ValueError("A variant group needs at least one option value")
        return cleaned


class ProductBase(BaseModel):
    name: str = Field(..., min_length=1, max_length=200)
    description: str = Field("", max_length=4000)
    category: str = Field(..., min_length=1, max_length=100)
    subcategory: str = Field("", max_length=100, description="Optional, nested under category (e.g. category='Books', subcategory='Fiction')")
    price: float = Field(..., gt=0, description="Price in the store's base currency")
    stock: int = Field(..., ge=0)
    variant_groups: List[VariantGroup] = Field(
        default_factory=list,
        max_length=MAX_VARIANT_GROUPS,
        description="Zero or more selectable attributes, e.g. Size, Color, Material -- each independent of the others.",
    )
    image_urls: List[str] = Field(default_factory=list)
    active: bool = True

    @field_validator("image_urls")
    @classmethod
    def limit_image_count(cls, v: List[str]) -> List[str]:
        if len(v) > 10:
            raise ValueError("A product may have at most 10 images")
        return v

    @model_validator(mode="after")
    def unique_group_names(self) -> "ProductBase":
        names = [g.name for g in self.variant_groups]
        if len(names) != len(set(names)):
            raise ValueError("Variant group names must be unique on a product (e.g. only one 'Size' group)")
        return self

    @property
    def has_variants(self) -> bool:
        return bool(self.variant_groups)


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
    subcategory: Optional[str] = Field(None, max_length=100)
    price: Optional[float] = Field(None, gt=0)
    stock: Optional[int] = Field(None, ge=0)
    variant_groups: Optional[List[VariantGroup]] = Field(None, max_length=MAX_VARIANT_GROUPS)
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
                "category": "Electronics",
                "subcategory": "Headphones",
                "price": 89.99,
                "stock": 30,
                "variant_groups": [
                    {"name": "Color", "options": ["Black", "White"]},
                ],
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
