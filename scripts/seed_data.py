"""
Seed the Firestore catalog with a handful of sample products spanning
different variant shapes -- a single group, multiple independent groups
together, and no variant at all -- so a freshly-configured environment has
something realistic to look at immediately.

Usage:
    python -m scripts.seed_data

Categories aren't a separate collection to seed -- whatever string a
product uses as its `category` automatically shows up in the shop page's
filter (see product_service.list_distinct_categories). Just be consistent
with capitalization/spelling across products that should share a category
("Apparel" everywhere, not "Apparel" on one and "apparel" on another --
they'd otherwise show up as two different filter options).

Safe to re-run, but will add duplicate products if run twice (products
don't have a natural unique key) -- intended for a one-time dev bootstrap,
not production use.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.firebase.firebase_config import init_firebase  # noqa: E402
from app.models.product import ProductCreate  # noqa: E402
from app.services.product_service import create_product  # noqa: E402

SAMPLE_PRODUCTS = [
    {
        # Multiple independent variant groups on one product: a customer
        # picks one Size AND one Color.
        "name": "Classic Cotton T-Shirt",
        "description": "Soft, breathable cotton tee in a relaxed fit.",
        "category": "Apparel",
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
        "category": "Electronics",
        "price": 49.99,
        "stock": 15,
        "variant_groups": [{"name": "Color", "options": ["Black", "White"]}],
    },
    {
        # No variant at all.
        "name": "Ceramic Coffee Mug",
        "description": "12oz stoneware mug, dishwasher and microwave safe.",
        "category": "Home",
        "price": 14.00,
        "stock": 40,
        "variant_groups": [],
    },
    {
        # Three independent variant groups.
        "name": "Canvas Tote Bag",
        "description": "Heavy-duty canvas tote, available in a few sizes, colors, and fabric weights.",
        "category": "Accessories",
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

    for product in SAMPLE_PRODUCTS:
        created = create_product(ProductCreate(**product, image_urls=[], active=True))
        print(f"Created product: {created.name} (id={created.id}, category={created.category})")

    print("\nSeed complete.")


if __name__ == "__main__":
    main()
