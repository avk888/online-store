"""
Product image upload service.

Handles the "Image optimization" requirement by re-encoding every upload as
a size-capped, stripped-metadata JPEG before it ever reaches Firebase
Storage -- keeps storage costs and page-load weight down regardless of what
an admin uploads from their phone or camera.
"""

import io
import logging
import uuid
from typing import List

from fastapi import UploadFile
from PIL import Image, ImageOps

from app.firebase.firebase_config import get_storage_bucket

logger = logging.getLogger(__name__)

MAX_DIMENSION = 1600  # px, longest side
JPEG_QUALITY = 85
ALLOWED_CONTENT_TYPES = {"image/jpeg", "image/png", "image/webp", "image/gif"}
MAX_UPLOAD_BYTES = 8 * 1024 * 1024  # 8 MB per file, pre-optimization


class InvalidImageError(Exception):
    pass


def _optimize_image(raw_bytes: bytes) -> bytes:
    """Downscale to MAX_DIMENSION, strip EXIF/metadata, re-encode as JPEG."""
    try:
        img = Image.open(io.BytesIO(raw_bytes))
        img = ImageOps.exif_transpose(img)  # respect original orientation, then drop the EXIF tag
        if img.mode not in ("RGB", "L"):
            img = img.convert("RGB")
    except Exception as exc:
        raise InvalidImageError(f"File is not a readable image: {exc}") from exc

    img.thumbnail((MAX_DIMENSION, MAX_DIMENSION), Image.LANCZOS)

    buffer = io.BytesIO()
    img.save(buffer, format="JPEG", quality=JPEG_QUALITY, optimize=True)
    return buffer.getvalue()


def upload_product_image(file: UploadFile, product_id: str = "unassigned") -> str:
    """
    Optimize and upload a single image to Firebase Storage under
    `products/{product_id}/{uuid}.jpg`, make it publicly readable, and
    return its public download URL for storage on the product's
    `image_urls` field in Firestore.
    """
    if file.content_type not in ALLOWED_CONTENT_TYPES:
        raise InvalidImageError(
            f"Unsupported file type '{file.content_type}'. Allowed: {', '.join(sorted(ALLOWED_CONTENT_TYPES))}"
        )

    raw_bytes = file.file.read()
    if len(raw_bytes) > MAX_UPLOAD_BYTES:
        raise InvalidImageError(f"Image exceeds the {MAX_UPLOAD_BYTES // (1024 * 1024)} MB upload limit")

    optimized = _optimize_image(raw_bytes)

    filename = f"products/{product_id}/{uuid.uuid4().hex}.jpg"
    bucket = get_storage_bucket()
    blob = bucket.blob(filename)
    blob.upload_from_string(optimized, content_type="image/jpeg")
    blob.make_public()

    logger.info(
        "Uploaded image for product=%s (%d -> %d bytes) to %s",
        product_id, len(raw_bytes), len(optimized), filename,
    )
    return blob.public_url


def upload_product_images(files: List[UploadFile], product_id: str = "unassigned") -> List[str]:
    if len(files) > 10:
        raise InvalidImageError("A product may have at most 10 images")
    return [upload_product_image(f, product_id) for f in files]
