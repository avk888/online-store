"""
Seed the Firestore catalog with a handful of sample categories and products
spanning different variant shapes -- a single group, multiple independent
groups together, and no variant at all -- so a freshly-configured
environment has something realistic to look at immediately.

Usage:
    python -m scripts.seed_data

Safe to re-run: it checks for existing categories by slug before creating
duplicates, but will add duplicate products if run twice (products don't
have a natural unique key) -- intended for a one-time dev bootstrap, not
production use.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.firebase.firebase_config import init_firebase  # noqa: E402
from app.models.category import CategoryCreate  # noqa: E402
from app.models.product import ProductCreate  # noqa: E402
from app.services.category_service import create_category, list_categories  # noqa: E402
from app.services.product_service import create_product  # noqa: E402

SAMPLE_CATEGORIES = [
    {"name": "Apparel", "slug": "apparel"},
    {"name": "Home", "slug": "home"},
    {"name": "Electronics", "slug": "electronics"},
    {"name": "Accessories", "slug": "accessories"},
]

SAMPLE_PRODUCTS = [
    {
        # Multiple independent variant groups on one product: a customer
        # picks one Size AND one Color.
        "name": "Classic Cotton T-Shirt",
        "description": "Soft, breathable cotton tee in a relaxed fit.",
        "category": "apparel",
        "price": 18.00,
        "stock": 30,
        "variant_groups": [
            {"name": "Size", "options": ["S", "M", "L", "XL"]},
            {"name": "Color", "options": ["Black", "White", "Navy"]},
        ],
    },
    {
        # Single variant group.
        "name": "Wireless Earbuds",
        "description": "Bluetooth earbuds with 20-hour battery life and charging case.",
        "category": "electronics",
        "price": 49.99,
        "stock": 15,
        "variant_groups": [{"name": "Color", "options": ["Black", "White"]}],
    },
    {
        # No variant at all.
        "name": "Ceramic Coffee Mug",
        "description": "12oz stoneware mug, dishwasher and microwave safe.",
        "category": "home",
        "price": 14.00,
        "stock": 40,
        "variant_groups": [],
    },
    {
        # Three independent variant groups.
        "name": "Canvas Tote Bag",
        "description": "Heavy-duty canvas tote, available in a few sizes, colors, and fabric weights.",
        "category": "accessories",
        "price": 22.00,
        "stock": 0,
        "variant_groups": [
            {"name": "Size", "options": ["Small", "Large"]},
            {"name": "Color", "options": ["Natural", "Black"]},
            {"name": "Material", "options": ["Cotton Canvas", "Recycled Canvas"]},
        ],
    },
]


def main() -> None:
    init_firebase()

    existing_slugs = {c.slug for c in list_categories(include_inactive=True)}
    for cat in SAMPLE_CATEGORIES:
        if cat["slug"] in existing_slugs:
            print(f"Category '{cat['slug']}' already exists, skipping.")
            continue
        created = create_category(CategoryCreate(**cat))
        print(f"Created category: {created.name} ({created.slug})")

    for product in SAMPLE_PRODUCTS:
        created = create_product(ProductCreate(**product, image_urls=[], active=True))
        print(f"Created product: {created.name} (id={created.id})")

    print("\nSeed complete.")


if __name__ == "__main__":
    main()
