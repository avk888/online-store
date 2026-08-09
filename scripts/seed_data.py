"""
Seed the Firestore catalog with a handful of sample products spanning
different variant shapes -- a single group, multiple independent groups
together, and no variant at all -- plus a mix of subcategories (and
products with none), so a freshly-configured environment has something
realistic to look at immediately.

Usage:
    python -m scripts.seed_data

Categories and subcategories aren't separate collections to seed --
whatever string a product uses as its `category`/`subcategory`
automatically shows up in the shop page's filters (see
product_service.list_distinct_categories / list_distinct_subcategories).
Just be consistent with capitalization/spelling across products that
should share one ("Apparel" everywhere, not "Apparel" on one and
"apparel" on another -- they'd otherwise show up as two different filter
options). `subcategory` is entirely optional and nested under `category`.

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
        # picks one Size AND one Color. Also demonstrates a subcategory
        # nested under a category.
        "name": "Classic Cotton T-Shirt",
        "description": "Soft, breathable cotton tee in a relaxed fit.",
        "category": "Apparel",
        "subcategory": "Shirts",
        "price": 18.00,
        "stock": 30,
        "variant_groups": [
            {"name": "Size", "options": ["S", "M", "L", "XL"]},
            {"name": "Color", "options": ["Black", "White", "Navy"]},
        ],
    },
    {
        # Single variant group, different subcategory under the same
        # top-level category as the earbuds below.
        "name": "Wireless Earbuds",
        "description": "Bluetooth earbuds with 20-hour battery life and charging case.",
        "category": "Electronics",
        "subcategory": "Audio",
        "price": 49.99,
        "stock": 15,
        "variant_groups": [{"name": "Color", "options": ["Black", "White"]}],
    },
    {
        # No variant, and no subcategory either -- both are fully optional.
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
        "subcategory": "Bags",
        "price": 22.00,
        "stock": 0,
        "variant_groups": [
            {"name": "Size", "options": ["Small", "Large"]},
            {"name": "Color", "options": ["Natural", "Black"]},
            {"name": "Material", "options": ["Cotton Canvas", "Recycled Canvas"]},
        ],
    },
    {
        # A second product sharing "Electronics" but a different
        # subcategory -- shows the subcategory filter narrowing within a
        # category rather than always matching everything in it.
        "name": "USB-C Charging Cable",
        "description": "6ft braided USB-C cable, fast-charge compatible.",
        "category": "Electronics",
        "subcategory": "Cables & Chargers",
        "price": 9.99,
        "stock": 60,
        "variant_groups": [],
    },
]


def main() -> None:
    init_firebase()

    for product in SAMPLE_PRODUCTS:
        created = create_product(ProductCreate(**product, image_urls=[], active=True))
        subcat_note = f", subcategory={created.subcategory}" if created.subcategory else ""
        print(f"Created product: {created.name} (id={created.id}, category={created.category}{subcat_note})")

    print("\nSeed complete.")


if __name__ == "__main__":
    main()
