"""
Public categories endpoint.

Not explicitly listed in the original API table, but required to power the
"Categories" navigation and filter UI on the customer site without
hardcoding category names in templates.
"""

import logging
from typing import List

from fastapi import APIRouter, HTTPException, status

from app.models.category import Category
from app.services.category_service import list_categories

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/categories", tags=["categories"])


@router.get("", response_model=List[Category])
def get_categories() -> List[Category]:
    try:
        return list_categories(include_inactive=False)
    except Exception:
        logger.exception("Failed to list categories")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Categories are temporarily unavailable. Please try again shortly.",
        )
