"""
Public product endpoints (read-only). Corresponds to:
    GET /products
    GET /products/{id}
"""

import logging
from typing import Optional

from fastapi import APIRouter, HTTPException, Query, status

from app.config import settings
from app.models.product import Product, ProductListResponse
from app.services.product_service import ProductNotFoundError, get_product, list_products

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/products", tags=["products"])


@router.get("", response_model=ProductListResponse)
def get_products(
    category: Optional[str] = Query(None, description="Filter by category name"),
    subcategory: Optional[str] = Query(None, description="Filter by subcategory name (nested under category)"),
    search: Optional[str] = Query(None, min_length=1, max_length=100, description="Search by product name"),
    page: int = Query(1, ge=1),
    limit: int = Query(settings.default_page_size, ge=1, le=settings.max_page_size),
) -> ProductListResponse:
    """List active products with optional category/subcategory/search filters."""
    try:
        return list_products(category=category, subcategory=subcategory, search=search, page=page, limit=limit)
    except Exception:
        logger.exception("Failed to list products")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Product catalog is temporarily unavailable. Please try again shortly.",
        )


@router.get("/{product_id}", response_model=Product)
def get_product_detail(product_id: str) -> Product:
    """Fetch a single product's full detail (used by the product detail page)."""
    try:
        product = get_product(product_id)
    except ProductNotFoundError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Product not found")
    except Exception:
        logger.exception("Failed to fetch product %s", product_id)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Product catalog is temporarily unavailable. Please try again shortly.",
        )

    if not product.active:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Product not found")

    return product
