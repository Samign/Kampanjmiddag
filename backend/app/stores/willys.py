from datetime import UTC, datetime

import httpx

from ..config import settings
from ..offers import Offer, kr
from .base import MAX_PAGES, StoreError, dig

URL = "https://www.willys.se/search/campaigns/online"
PAGE_SIZE = 100


async def fetch(http: httpx.AsyncClient) -> list[Offer]:
    offers: list[Offer] = []
    for page in range(MAX_PAGES):
        response = await http.get(URL, params={"q": settings().willys_store_id, "type": "PERSONAL_GENERAL",
                                               "page": page, "size": PAGE_SIZE})
        response.raise_for_status()
        data = response.json()
        if not isinstance(data.get("results"), list):
            raise StoreError("no 'results' in the answer")
        offers += [o for o in map(parse, data["results"]) if o]
        # `page` is a page number, not an offset
        if page + 1 >= (dig(data, "pagination", "numberOfPages") or 0):
            break
    return offers


def parse(product: dict) -> Offer | None:
    promotions = [p for p in product.get("potentialPromotions") or [] if dig(p, "price", "value")]
    if not promotions or not product.get("name") or not product.get("code"):
        return None
    # Several campaigns on one product: the lowest price per item. `value` is already per item.
    best = min(promotions, key=lambda p: p["price"]["value"])
    count = best.get("qualifyingCount") or 1
    per_kg = product["code"].endswith("_KG") or "/kg" in str(product.get("priceUnit"))
    price = round(best["price"]["value"], 2)
    until = best.get("validUntil")
    return Offer(
        store="willys", external_id=product["code"], name=product["name"],
        brand=product.get("manufacturer"), size=product.get("displayVolume"),
        category=(product.get("googleAnalyticsCategory") or "").replace("|", "/") or None,
        price=price, regular_price=product.get("priceValue"),
        price_unit="kg" if per_kg else "st", package_kg=product.get("averageWeight"),
        min_qty=count, label=f"{count} för {kr(round(best['price']['value'] * count, 2))}" if count > 1 else None,
        member_only=best.get("campaignType") == "LOYALTY",
        url=f"https://www.willys.se/erbjudanden/offline-{best.get('code', '')}",
        image_url=dig(product, "image", "url"),
        valid_to=datetime.fromtimestamp(until / 1000, UTC) if until else None,
    )
