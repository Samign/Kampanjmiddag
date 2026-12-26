import json
from urllib.parse import parse_qsl, quote, urlencode, urlsplit, urlunsplit

import httpx

from ..browser import Browser
from ..config import settings
from ..offers import Offer, kr
from .base import MAX_PAGES, StoreError, dig, slug

PAGE = "https://www.coop.se/handla/aktuella-erbjudanden/"
API_PATH = "personalization/search/products/promotions"


async def fetch(http: httpx.AsyncClient, browser: Browser) -> list[Offer]:
    # The API needs a key that Coop's own page sends. Let the page make its request, then repeat it.
    async with browser.page() as page:
        async with page.expect_request(lambda r: API_PATH in r.url and r.method == "POST", timeout=30_000) as caught:
            await page.goto(PAGE, wait_until="domcontentloaded")
        request = await caught.value
        headers = await request.all_headers()
        body = json.loads(request.post_data or "{}")
        url = _with_store(request.url, settings().coop_store_id)

    key = headers.get("ocp-apim-subscription-key")
    if not key or not isinstance(body.get("resultsOptions"), dict):
        raise StoreError("Coop's page no longer sends the request we copy")

    offers: dict[str, Offer] = {}
    options = body["resultsOptions"]
    options["skip"] = 0
    for _ in range(MAX_PAGES):
        response = await http.post(url, headers={"Ocp-Apim-Subscription-Key": key}, json=body)
        response.raise_for_status()
        items = dig(response.json(), "results", "items")
        if not isinstance(items, list):
            raise StoreError("no 'results.items' in the answer")
        offers |= {o.external_id: o for o in map(parse, items) if o}
        options["skip"] += len(items)
        if not items or options["skip"] >= (dig(response.json(), "results", "count") or float("inf")):
            break
    return list(offers.values())


def _with_store(url: str, store: str) -> str:
    parts = urlsplit(url)
    query = dict(parse_qsl(parts.query)) | ({"store": store} if store else {})
    return urlunsplit(parts._replace(query=urlencode(query)))


def _category(product: dict) -> list[str]:
    """["frukt-gronsaker", "gronsaker", "tomater"], widest first."""
    node = next((c for c in product.get("navCategories") or [] if c.get("name")), None)
    names = []
    while node and len(names) < 5:
        names.append(slug(node.get("name")))
        node = dig(node, "superCategories", 0)
    return [n for n in reversed(names) if n]


def parse(product: dict) -> Offer | None:
    promotion = dig(product, "onlinePromotions", 0) or {}
    total = dig(promotion, "priceData", "b2cPrice")
    ean, name = product.get("ean"), (product.get("name") or "").strip()
    if not total or not ean or not name:
        return None
    count = promotion.get("numberOfProductRequired") or 1
    path = _category(product)
    return Offer(
        store="coop", external_id=str(ean), name=name, brand=product.get("manufacturerName"),
        size=product.get("packageSizeInformation"), category="/".join(path) or None,
        price=round(total / count, 2), regular_price=dig(product, "salesPriceData", "b2cPrice"),
        min_qty=count, label=f"{count} för {kr(total)}" if count > 1 else None,
        member_only=bool(promotion.get("medMeraRequired")),
        url="https://www.coop.se/handla/varor/" + "/".join([*path, quote(f"{slug(name)}-{ean}")]),
        image_url=product.get("imageUrl"),
    )
