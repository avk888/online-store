"""Aggregate stats for the admin dashboard (total products, order counts, low stock)."""

from pydantic import BaseModel

from app.config import settings
from app.models.order import OrderStatus
from app.models.product import Product
from app.services.order_service import list_orders
from app.services.product_service import list_products, low_stock_products


class DashboardStats(BaseModel):
    total_products: int
    pending_orders: int
    confirmed_orders: int
    low_stock_products: list[Product]


def get_dashboard_stats() -> DashboardStats:
    total_products = list_products(page=1, limit=1, include_inactive=False).total
    pending_orders = list_orders(status=OrderStatus.PENDING, page=1, limit=1).total
    confirmed_orders = list_orders(status=OrderStatus.CONFIRMED, page=1, limit=1).total
    low_stock = low_stock_products(settings.low_stock_threshold)

    return DashboardStats(
        total_products=total_products,
        pending_orders=pending_orders,
        confirmed_orders=confirmed_orders,
        low_stock_products=low_stock,
    )
