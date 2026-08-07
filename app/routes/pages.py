"""
Customer-facing HTML pages, server-rendered with Jinja2.

Kept deliberately separate from the JSON API routers (app/routes/products.py,
orders.py, categories.py) -- these return HTML via TemplateResponse, call the
service layer directly (no internal HTTP round-trip), and use query-string
filters so the shop page works even with JavaScript disabled. The cart and
checkout pages are the exception: since there are no customer accounts, cart
state necessarily lives client-side (see static/js/cart.js), so those two
pages render a shell and hydrate via JS.
"""

import json
import logging
from typing import Optional

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse

from app.config import settings
from app.services.category_service import list_categories
from app.services.order_service import OrderNotFoundError, get_order
from app.services.product_service import ProductNotFoundError, get_product, list_products
from app.template_engine import templates

logger = logging.getLogger(__name__)
router = APIRouter(tags=["pages"])


def _safe_json_for_script_tag(data: dict) -> str:
    """
    Serialize a dict for embedding inside a <script type="application/json">
    tag. Escapes '</' so a value can never accidentally close the script tag
    early (basic defense-in-depth; this data originates from our own
    Firestore records, not raw user input, but costs nothing to guard).
    """
    return json.dumps(data, default=str).replace("</", "<\\/")


@router.get("/", response_class=HTMLResponse)
def home_page(request: Request):
    try:
        categories = list_categories()
    except Exception:
        logger.exception("Failed to load categories for home page")
        categories = []

    try:
        featured = list_products(page=1, limit=8).items
    except Exception:
        logger.exception("Failed to load featured products for home page")
        featured = []

    return templates.TemplateResponse(
        request,
        "index.html",
        {"categories": categories, "featured_products": featured},
    )


@router.get("/shop", response_class=HTMLResponse)
def shop_page(
    request: Request,
    category: Optional[str] = None,
    search: Optional[str] = None,
    variant: Optional[str] = None,
    page: int = 1,
):
    try:
        categories = list_categories()
    except Exception:
        logger.exception("Failed to load categories for shop page")
        categories = []

    try:
        result = list_products(
            category=category,
            search=search,
            variant=variant,
            page=page,
            limit=settings.default_page_size,
        )
    except Exception:
        logger.exception("Failed to load products for shop page")
        result = None

    context = {
        "products": result.items if result else [],
        "total": result.total if result else 0,
        "page": result.page if result else page,
        "limit": result.limit if result else settings.default_page_size,
        "has_next": result.has_next if result else False,
        "categories": categories,
        "category": category,
        "search": search,
        "variant": variant,
    }
    return templates.TemplateResponse(request, "products.html", context)


@router.get("/shop/{product_id}", response_class=HTMLResponse)
def product_detail_page(request: Request, product_id: str):
    try:
        product = get_product(product_id)
        if not product.active:
            raise ProductNotFoundError(product_id)
    except ProductNotFoundError:
        return templates.TemplateResponse(request, "404.html", {}, status_code=404)
    except Exception:
        logger.exception("Failed to load product %s", product_id)
        return templates.TemplateResponse(request, "404.html", {}, status_code=503)

    product_json = _safe_json_for_script_tag(product.model_dump(mode="json"))
    return templates.TemplateResponse(
        request,
        "product_detail.html",
        {"product": product, "product_json": product_json},
    )


@router.get("/cart", response_class=HTMLResponse)
def cart_page(request: Request):
    return templates.TemplateResponse(request, "cart.html", {})


@router.get("/checkout", response_class=HTMLResponse)
def checkout_page(request: Request):
    return templates.TemplateResponse(request, "checkout.html", {})


@router.get("/order-success", response_class=HTMLResponse)
def order_success_page(request: Request, order_id: Optional[str] = None):
    order = None
    if order_id:
        try:
            order = get_order(order_id)
        except OrderNotFoundError:
            order = None
        except Exception:
            logger.exception("Failed to load order %s for success page", order_id)
            order = None

    return templates.TemplateResponse(request, "order_success.html", {"order": order})


@router.get("/contact", response_class=HTMLResponse)
def contact_page(request: Request):
    """Contact Us page -- phone, WhatsApp, email, Instagram, all pulled from
    admin-editable store settings (see Admin -> Settings -> Contact & social)."""
    return templates.TemplateResponse(request, "contact.html", {})
