"""
Admin-facing HTML pages. All routes except /admin/login are protected by
require_admin_page, which redirects to /admin/login (with a `next` param)
instead of returning a 401 -- see app/dependencies.py and the
AdminAuthRequired handler in app/main.py.

These pages render a shell with server-fetched initial data where cheap
(dashboard stats, first page of products/orders) and hand off to
static/js/admin/*.js for interactive actions (create/edit/delete/confirm),
which call the JSON API in app/routes/admin.py directly.
"""

import logging
import json
from typing import Optional

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, RedirectResponse

from app.config import settings
from app.dependencies import get_current_admin, require_admin_page
from app.models.admin import Admin
from app.models.order import OrderStatus
from app.services.dashboard_service import get_dashboard_stats
from app.services.product_service import (
    ProductNotFoundError,
    get_product,
    list_distinct_categories,
    list_distinct_subcategories,
    list_products,
)
from app.services.order_service import list_orders
from app.services.settings_service import get_settings as get_store_settings
from app.template_engine import templates

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/admin", tags=["admin-pages"])


@router.get("/login", response_class=HTMLResponse)
def admin_login_page(request: Request, next: Optional[str] = "/admin"):
    # Already signed in? Skip straight past the login form.
    existing = get_current_admin(request)
    if existing:
        return RedirectResponse(url=next or "/admin", status_code=303)

    firebase_web_config = {
        "apiKey": settings.firebase_web_api_key,
        "authDomain": settings.firebase_web_auth_domain_resolved,
        "projectId": settings.firebase_project_id,
    }
    return templates.TemplateResponse(
        request,
        "admin/login.html",
        {"next_path": next or "/admin", "firebase_web_config": firebase_web_config},
    )


@router.get("", response_class=HTMLResponse)
def admin_dashboard_page(request: Request, admin: Admin = Depends(require_admin_page)):
    try:
        stats = get_dashboard_stats()
    except Exception:
        logger.exception("Failed to load dashboard stats")
        stats = None

    return templates.TemplateResponse(request, "admin/dashboard.html", {"admin": admin, "stats": stats})


@router.get("/products", response_class=HTMLResponse)
def admin_products_page(
    request: Request,
    admin: Admin = Depends(require_admin_page),
    search: Optional[str] = None,
    page: int = 1,
):
    try:
        result = list_products(search=search, page=page, limit=20, include_inactive=True)
    except Exception:
        logger.exception("Failed to load products for admin page")
        result = None

    return templates.TemplateResponse(
        request,
        "admin/products.html",
        {
            "admin": admin,
            "products": result.items if result else [],
            "total": result.total if result else 0,
            "page": result.page if result else page,
            "limit": result.limit if result else 20,
            "has_next": result.has_next if result else False,
            "search": search,
        },
    )


@router.get("/products/new", response_class=HTMLResponse)
def admin_new_product_page(request: Request, admin: Admin = Depends(require_admin_page)):
    try:
        categories = list_distinct_categories(include_inactive=True)
    except Exception:
        logger.exception("Failed to load categories for new-product page")
        categories = []
    try:
        subcategories = list_distinct_subcategories(include_inactive=True)
    except Exception:
        logger.exception("Failed to load subcategories for new-product page")
        subcategories = []
    return templates.TemplateResponse(
        request,
        "admin/product_form.html",
        {
            "admin": admin,
            "product": None,
            "product_json": "null",
            "categories": categories,
            "subcategories": subcategories,
        },
    )


@router.get("/products/{product_id}/edit", response_class=HTMLResponse)
def admin_edit_product_page(request: Request, product_id: str, admin: Admin = Depends(require_admin_page)):
    try:
        product = get_product(product_id)
    except ProductNotFoundError:
        return templates.TemplateResponse(request, "404.html", {}, status_code=404)
    except Exception:
        logger.exception("Failed to load product %s for admin edit page", product_id)
        return templates.TemplateResponse(request, "404.html", {}, status_code=503)

    try:
        categories = list_distinct_categories(include_inactive=True)
    except Exception:
        logger.exception("Failed to load categories for edit-product page")
        categories = []
    try:
        subcategories = list_distinct_subcategories(include_inactive=True)
    except Exception:
        logger.exception("Failed to load subcategories for edit-product page")
        subcategories = []

    product_json = json.dumps(product.model_dump(mode="json"), default=str).replace("</", "<\\/")
    return templates.TemplateResponse(
        request,
        "admin/product_form.html",
        {
            "admin": admin,
            "product": product,
            "product_json": product_json,
            "categories": categories,
            "subcategories": subcategories,
        },
    )


@router.get("/orders/pending", response_class=HTMLResponse)
def admin_pending_orders_page(request: Request, admin: Admin = Depends(require_admin_page), page: int = 1):
    """
    A focused queue for working through orders that need a decision --
    every pending order, full line-item detail visible without expanding
    anything, Confirm/Reject side by side. Complements the general
    /admin/orders list (which covers all statuses with a filter dropdown).
    """
    try:
        result = list_orders(status=OrderStatus.PENDING, page=page, limit=20)
    except Exception:
        logger.exception("Failed to load pending orders for admin page")
        result = None

    return templates.TemplateResponse(
        request,
        "admin/pending_orders.html",
        {
            "admin": admin,
            "orders": result.items if result else [],
            "total": result.total if result else 0,
            "page": result.page if result else page,
            "limit": result.limit if result else 20,
            "has_next": result.has_next if result else False,
        },
    )


@router.get("/orders", response_class=HTMLResponse)
def admin_orders_page(
    request: Request,
    admin: Admin = Depends(require_admin_page),
    status_filter: Optional[OrderStatus] = None,
    page: int = 1,
):
    try:
        result = list_orders(status=status_filter, page=page, limit=20)
    except Exception:
        logger.exception("Failed to load orders for admin page")
        result = None

    return templates.TemplateResponse(
        request,
        "admin/orders.html",
        {
            "admin": admin,
            "orders": result.items if result else [],
            "total": result.total if result else 0,
            "page": result.page if result else page,
            "limit": result.limit if result else 20,
            "has_next": result.has_next if result else False,
            "status_filter": status_filter,
        },
    )


@router.get("/settings", response_class=HTMLResponse)
def admin_settings_page(request: Request, admin: Admin = Depends(require_admin_page)):
    try:
        current_settings = get_store_settings(force_refresh=True)
    except Exception:
        logger.exception("Failed to load store settings for admin settings page")
        current_settings = None

    return templates.TemplateResponse(
        request, "admin/settings.html", {"admin": admin, "current_settings": current_settings}
    )
