"""
Single shared Jinja2Templates instance, so app/main.py and every page route
module reference the same templating environment (and its registered
globals/filters) instead of creating separate ones.
"""

from datetime import datetime, timezone
from urllib.parse import urlencode

from fastapi.templating import Jinja2Templates
from jinja2 import pass_context

from app.config import settings
from app.services.settings_service import get_settings as get_store_settings

templates = Jinja2Templates(directory="app/templates")


@pass_context
def query_string(context, **overrides):
    """
    Jinja helper used by pagination links: rebuilds the current URL's query
    string with the given overrides applied (e.g. `page`), keeping every
    other active filter (category/search/size) intact.

    Usage in a template: `?{{ query_string(page=page + 1) }}`
    """
    request = context["request"]
    params = dict(request.query_params)
    for key, value in overrides.items():
        if value is None or value == "":
            params.pop(key, None)
        else:
            params[key] = value
    return urlencode(params)


templates.env.globals["query_string"] = query_string
templates.env.globals["current_year"] = datetime.now(timezone.utc).year
templates.env.globals["low_stock_threshold"] = settings.low_stock_threshold
templates.env.globals["store_settings"] = get_store_settings


def currency_filter(amount) -> str:
    """Format a number with the store's configured currency symbol, e.g. `{{ product.price|currency }}`."""
    try:
        symbol = get_store_settings().currency_symbol
    except Exception:
        symbol = "$"
    return f"{symbol}{amount:.2f}"


templates.env.filters["currency"] = currency_filter
