from datetime import datetime
from urllib.parse import quote

import httpx

from ..offers import Offer, kr
from .base import MAX_PAGES, StoreError, dig, slug

URL = "https://www.citygross.se/api/v1/Loop54/category/2930/products"
PAGE_SIZE = 100


async def fetch(http: httpx.AsyncClient) -> list[Offer]:
    offers: list[Offer] = []
    seen: set[str] = set()
    skip = 0
    for _ in range(MAX_PAGES):
        response = await http.get(URL, params={"categoryName": "Veckans erbjudanden",
                                               "currentWeekDiscountOnly": "true", "skip": skip, "take": PAGE_SIZE})
        response.raise_for_status()
        items = response.json().get("items")
        if not isinstance(items, list):
            raise StoreError("no 'items' in the answer")
        new = [i for i in items if str(i.get("id")) not in seen]
        seen |= {str(i.get("id")) for i in new}
        offers += [o for o in map(parse, new) if o]
        # Step by what we actually got: the site may cap `take` below what we asked for
        skip += len(items)
        if not items or not new:
            break
    return offers


def _category(product: dict) -> str | None:
    # "/matvaror/mejeri-ost-och-agg/agg/<product>": the url holds the whole path, `category` only the last step
    parts = [p for p in str(product.get("url") or "").split("/") if p]
    if parts and parts[0] == "matvaror":
        parts = parts[1:]
    category = product.get("category")
    name = category.get("name") if isinstance(category, dict) else category
    return "/".join(slug(p) for p in parts[:-1]) or slug(name) or None


def parse(product: dict) -> Offer | None:
    prices = dig(product, "productStoreDetails", "prices") or {}
    promotion = prices.get("activePromotion") or {}
    price = dig(promotion, "priceDetails", "price")        # per item, also for "2 för 115"
    if not price or not product.get("name") or not product.get("id"):
        return None
    count = promotion.get("minQuantity") or 1
    until = promotion.get("to")
    return Offer(
        store="citygross", external_id=str(product["id"]), name=product["name"], brand=product.get("brand"),
        category=_category(product), price=round(price, 2),
        regular_price=dig(prices, "ordinaryPrice", "price") or dig(prices, "currentPrice", "price"),
        price_unit="kg" if dig(promotion, "priceDetails", "unit") == "KGM" else "st",
        min_qty=count, label=f"{count} för {kr(promotion.get('value') or price * count)}" if count > 1 else None,
        member_only=bool(promotion.get("membersOnly")),
        url="https://www.citygross.se" + quote(str(product.get("url") or "/matvaror/veckans-erbjudande")),
        valid_to=datetime.fromisoformat(until) if until else None,
    )
