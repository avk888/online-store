"""
Application entry point.

Run locally with:
    uvicorn app.main:app --reload

Wires together config, logging, Firebase initialization, static/template
mounts, the public API routers (products/orders/categories), and global
exception handling. Admin routers and page routers (for the Jinja2
storefront) are added in later stages of this build.
"""

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from app.config import settings
from app.dependencies import AdminAuthRequired
from app.firebase.firebase_config import init_firebase
from app.logging_config import configure_logging
from app.routes import admin, admin_auth, admin_pages, categories, orders, pages, products
from app.template_engine import templates

configure_logging()
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Starting Online Store API (env=%s)", settings.app_env)
    init_firebase()
    yield
    logger.info("Shutting down Online Store API")


app = FastAPI(
    title="Online Store API",
    description="Backend for a general-purpose full-stack online store.",
    version="0.1.0",
    lifespan=lifespan,
)

# Static assets (CSS/JS/images) for the storefront UI.
app.mount("/static", StaticFiles(directory="app/static"), name="static")

# --- API routers (JSON) -----------------------------------------------------------
app.include_router(products.router, prefix="/api")
app.include_router(orders.router, prefix="/api")
app.include_router(categories.router, prefix="/api")
app.include_router(admin_auth.router, prefix="/api")
app.include_router(admin.router, prefix="/api")

# --- Page routers (server-rendered HTML) -----------------------------------------------------------
app.include_router(pages.router)
app.include_router(admin_pages.router)


@app.exception_handler(AdminAuthRequired)
async def admin_auth_required_handler(request: Request, exc: AdminAuthRequired):
    """Unauthenticated access to a protected admin page -> bounce to login."""
    return RedirectResponse(url=f"/admin/login?next={exc.next_path}", status_code=status.HTTP_303_SEE_OTHER)


# --- Global error handling -----------------------------------------------------------
@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    """Return a clean 422 with field-level detail instead of FastAPI's default trace-heavy body."""
    logger.warning("Validation error on %s %s: %s", request.method, request.url.path, exc.errors())
    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        content={"detail": "Invalid request data.", "errors": exc.errors()},
    )


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception):
    logger.exception("Unhandled error on %s %s", request.method, request.url.path)
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={"detail": "An unexpected error occurred. Please try again."},
    )


@app.get("/health", tags=["health"])
def health_check():
    """Simple liveness endpoint for uptime checks / container orchestration."""
    return {"status": "ok", "env": settings.app_env}
