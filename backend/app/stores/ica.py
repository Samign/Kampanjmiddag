import json

import httpx
from bs4 import BeautifulSoup

from ..config import settings
from ..offers import Offer, unit_price
from .base import StoreError, dig, slug

BASE = "https://handlaprivatkund.ica.se/stores"


async def fetch(http: httpx.AsyncClient) -> list[Offer]:
    response = await http.get(f"{BASE}/{settings().ica_store_id}/promotions")
    response.raise_for_status()
    products = products_from_html(response.text)
    return [o for o in map(parse, products) if o]


def products_from_html(html: str) -> list[dict]:
    """The page carries its data as `window.__INITIAL_STATE__ = {...}`."""
    marker = "window.__INITIAL_STATE__"
    for script in BeautifulSoup(html, "html.parser").find_all("script"):
        text = script.string or ""
        start = text.find("{", text.find(marker)) if marker in text else -1
        if start < 0:
            continue
        # raw_decode stops at the end of the object, whatever JavaScript follows it
        state, _ = json.JSONDecoder().raw_decode(text[start:].replace(":undefined", ":null"))
        entities = _find(state, "productEntities")
        if isinstance(entities, dict):
            return list(entities.values())
    raise StoreError("no product data in the page")


def _find(node, key):
    stack = [node]
    while stack:
        current = stack.pop()
        if isinstance(current, dict):
            if key in current:
                return current[key]
            stack.extend(current.values())
        elif isinstance(current, list):
            stack.extend(current)
    return None


def _amount(value) -> float | None:
    value = value.get("amount") if isinstance(value, dict) else value
    try:
        return float(value) if value is not None else None
    except (TypeError, ValueError):
        return None


def parse(product: dict) -> Offer | None:
    name, product_id = product.get("name"), product.get("retailerProductId")
    current, original = _amount(dig(product, "price", "current")), _amount(dig(product, "price", "original"))
    if not name or not product_id or not current:
        return None

    offer = product.get("offer") or dig(product, "offers", 0) or {}
    text = " ".join(str(offer.get("description") or "").split())
    regular = original or current
    price, count = current, 1
    if parsed := unit_price(text, regular):
        # "30 kr/kg" next to a price per piece: the shop has already worked out `current`
        if parsed[1] > 1 or not (original and original > current):
            price, count = parsed
            if count == 1 and "/kg" in text.lower() and price > regular:
                price = current
    if price >= regular:
        return None                                  # no real discount (the page lists those too)

    path = product.get("categoryPath") or product.get("category")
    path = path if isinstance(path, list) else [path] if path else []
    return Offer(
        store="ica", external_id=str(product_id), name=name, brand=product.get("brand"),
        category="/".join(slug(p) for p in path) or None,
        price=price, regular_price=regular, min_qty=count, label=text or None,
        member_only="stammis" in text.lower(),
        url=f"{BASE}/{settings().ica_store_id}/products/{product_id}",
        image_url=dig(product, "image", "src"),
    )
