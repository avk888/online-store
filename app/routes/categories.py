"""
Public categories endpoint.

Not explicitly listed in the original API table, but required to power the
"Categories" navigation and filter UI on the customer site without
hardcoding category names in templates.

Categories aren't a separately-managed collection -- whatever an admin
types into a product's Category field *is* the category. This endpoint
returns the distinct set currently in use across active products (see
product_service.list_distinct_categories), so it always matches reality
with no separate management step.
"""

import logging
from typing import List, Optional

from fastapi import APIRouter, HTTPException, Query, status

from app.services.product_service import list_distinct_categories, list_distinct_subcategories

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/categories", tags=["categories"])


@router.get("", response_model=List[str])
def get_categories() -> List[str]:
    try:
        return list_distinct_categories(include_inactive=False)
    except Exception:
        logger.exception("Failed to list categories")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Categories are temporarily unavailable. Please try again shortly.",
        )


@router.get("/subcategories", response_model=List[str])
def get_subcategories(category: Optional[str] = Query(None, description="Scope to this category's subcategories")) -> List[str]:
    """Distinct subcategories in use, optionally scoped to one category."""
    try:
        return list_distinct_subcategories(category=category, include_inactive=False)
    except Exception:
        logger.exception("Failed to list subcategories")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Subcategories are temporarily unavailable. Please try again shortly.",
        )
