"""
Admin JSON API. Every route here requires a valid admin session (see
app/dependencies.py::require_admin_api). Corresponds to the spec's:

    GET /admin/orders
    POST /admin/products
    PUT /admin/products/{id}
    DELETE /admin/products/{id}
    PUT /admin/orders/{id}/confirm
    PUT /admin/orders/{id}/cancel
    POST /admin/upload-image

Plus a dashboard stats endpoint used by the admin dashboard page.
"""

import logging
from typing import List, Optional

from fastapi import APIRouter, BackgroundTasks, Depends, File, HTTPException, UploadFile, status

from app.dependencies import require_admin_api
from app.models.admin import Admin
from app.models.order import Order, OrderListResponse, OrderStatus
from app.models.product import Product, ProductCreate, ProductListResponse, ProductUpdate
from app.models.settings import StoreSettings, StoreSettingsUpdate
from app.services.dashboard_service import DashboardStats, get_dashboard_stats
from app.services.settings_service import get_settings as get_store_settings
from app.services.settings_service import update_settings as update_store_settings
from app.services.order_service import (
    InvalidOrderStateError,
    OrderNotFoundError,
    cancel_order,
    confirm_order,
    list_orders,
)
from app.services.product_service import (
    ProductNotFoundError,
    ProductStillActiveError,
    create_product,
    get_product,
    hard_delete_product,
    list_products,
    soft_delete_product,
    update_product,
)
from app.services.storage_service import InvalidImageError, upload_product_images
from app.services.webhook_service import send_order_confirmed_webhook

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/admin", tags=["admin"], dependencies=[Depends(require_admin_api)])


# --- Dashboard -----------------------------------------------------------
@router.get("/dashboard", response_model=DashboardStats)
def dashboard_stats() -> DashboardStats:
    try:
        return get_dashboard_stats()
    except Exception:
        logger.exception("Failed to compute dashboard stats")
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Dashboard data is temporarily unavailable.")


# --- Products -----------------------------------------------------------
@router.get("/products", response_model=ProductListResponse)
def admin_list_products(
    category: Optional[str] = None,
    search: Optional[str] = None,
    page: int = 1,
    limit: int = 20,
) -> ProductListResponse:
    """Admin product listing -- includes inactive (soft-deleted) products, unlike the public catalog."""
    try:
        return list_products(category=category, search=search, page=page, limit=limit, include_inactive=True)
    except Exception:
        logger.exception("Failed to list products for admin")
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Products are temporarily unavailable.")


@router.get("/products/{product_id}", response_model=Product)
def admin_get_product(product_id: str) -> Product:
    try:
        return get_product(product_id)
    except ProductNotFoundError:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Product not found")
    except Exception:
        logger.exception("Failed to fetch product %s for admin", product_id)
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Product is temporarily unavailable.")


@router.post("/products", response_model=Product, status_code=status.HTTP_201_CREATED)
def admin_create_product(payload: ProductCreate, admin: Admin = Depends(require_admin_api)) -> Product:
    try:
        product = create_product(payload)
        logger.info("Admin %s created product %s", admin.email, product.id)
        return product
    except Exception:
        logger.exception("Failed to create product")
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Could not create the product right now.")


@router.put("/products/{product_id}", response_model=Product)
def admin_update_product(product_id: str, payload: ProductUpdate, admin: Admin = Depends(require_admin_api)) -> Product:
    try:
        product = update_product(product_id, payload)
        logger.info("Admin %s updated product %s", admin.email, product_id)
        return product
    except ProductNotFoundError:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Product not found")
    except Exception:
        logger.exception("Failed to update product %s", product_id)
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Could not update the product right now.")


@router.delete("/products/{product_id}", status_code=status.HTTP_204_NO_CONTENT)
def admin_delete_product(product_id: str, admin: Admin = Depends(require_admin_api)) -> None:
    """Soft delete -- marks the product inactive rather than removing it,
    so past orders referencing it remain intact."""
    try:
        soft_delete_product(product_id)
        logger.info("Admin %s soft-deleted product %s", admin.email, product_id)
    except ProductNotFoundError:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Product not found")
    except Exception:
        logger.exception("Failed to delete product %s", product_id)
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Could not delete the product right now.")


@router.delete("/products/{product_id}/permanent", status_code=status.HTTP_204_NO_CONTENT)
def admin_hard_delete_product(product_id: str, admin: Admin = Depends(require_admin_api)) -> None:
    """
    Permanently removes an already-inactive product from Firestore. Only
    allowed once a product is inactive (soft-deleted first) -- deliberately
    a two-step process so a live product can't be wiped out in one click.
    Safe for order history: orders snapshot product name/price at order
    time, so past orders stay fully readable after this.
    """
    try:
        hard_delete_product(product_id)
        logger.info("Admin %s permanently deleted product %s", admin.email, product_id)
    except ProductNotFoundError:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Product not found")
    except ProductStillActiveError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc))
    except Exception:
        logger.exception("Failed to permanently delete product %s", product_id)
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Could not permanently delete the product right now.")


# --- Image upload -----------------------------------------------------------
@router.post("/upload-image", response_model=List[str])
def admin_upload_images(
    images: List[UploadFile] = File(...),
    product_id: Optional[str] = None,
    admin: Admin = Depends(require_admin_api),
) -> List[str]:
    """
    Upload one or more product images. Pass `product_id` when editing an
    existing product so images are grouped under it in Storage; omit it
    when creating a new product (images are uploaded before the product
    document exists) -- the returned URLs are attached to the product on
    the following POST /admin/products call.
    """
    try:
        urls = upload_product_images(images, product_id=product_id or "unassigned")
        logger.info("Admin %s uploaded %d image(s)", admin.email, len(urls))
        return urls
    except InvalidImageError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(exc))
    except Exception:
        logger.exception("Image upload failed")
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Image upload is temporarily unavailable.")


# --- Orders -----------------------------------------------------------
@router.get("/orders", response_model=OrderListResponse)
def admin_list_orders(
    status_filter: Optional[OrderStatus] = None,
    page: int = 1,
    limit: int = 20,
) -> OrderListResponse:
    try:
        return list_orders(status=status_filter, page=page, limit=limit)
    except Exception:
        logger.exception("Failed to list orders")
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Orders are temporarily unavailable.")


@router.put("/orders/{order_id}/confirm", response_model=Order)
def admin_confirm_order(
    order_id: str, background_tasks: BackgroundTasks, admin: Admin = Depends(require_admin_api)
) -> Order:
    """
    Marks a pending order confirmed. Stock was already reserved when the
    customer placed the order (see order_service.create_order), so this
    doesn't touch stock -- it just flips the status. If an order webhook
    URL is configured (Admin -> Settings), the "order.confirmed" event is
    POSTed to it in the background -- see app/services/webhook_service.py
    -- so a slow/failing webhook never delays or breaks this response.
    """
    try:
        order = confirm_order(order_id)
        logger.info("Admin %s confirmed order %s", admin.email, order_id)
        background_tasks.add_task(send_order_confirmed_webhook, order)
        return order
    except OrderNotFoundError:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Order not found")
    except InvalidOrderStateError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc))
    except Exception:
        logger.exception("Failed to confirm order %s", order_id)
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Could not confirm the order right now.")


@router.put("/orders/{order_id}/cancel", response_model=Order)
def admin_cancel_order(order_id: str, admin: Admin = Depends(require_admin_api)) -> Order:
    """Cancels an order (from pending or confirmed) and restores stock for every line item."""
    try:
        order = cancel_order(order_id)
        logger.info("Admin %s cancelled order %s (stock restored)", admin.email, order_id)
        return order
    except OrderNotFoundError:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Order not found")
    except InvalidOrderStateError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc))
    except Exception:
        logger.exception("Failed to cancel order %s", order_id)
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Could not cancel the order right now.")


# --- Store settings -----------------------------------------------------------
@router.get("/settings", response_model=StoreSettings)
def admin_get_settings() -> StoreSettings:
    try:
        return get_store_settings()
    except Exception:
        logger.exception("Failed to load store settings")
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Store settings are temporarily unavailable.")


@router.put("/settings", response_model=StoreSettings)
def admin_update_settings(payload: StoreSettingsUpdate, admin: Admin = Depends(require_admin_api)) -> StoreSettings:
    try:
        settings = update_store_settings(payload)
        logger.info("Admin %s updated store settings", admin.email)
        return settings
    except Exception:
        logger.exception("Failed to update store settings")
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Could not save store settings right now.")
