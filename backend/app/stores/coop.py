import asyncio
import copy
import json
import logging
from urllib.parse import parse_qsl, quote, urlencode, urlsplit, urlunsplit

import httpx

from ..browser import Browser
from ..config import settings
from ..offers import Offer, kr
from .base import MAX_PAGES, StoreError, dig, slug

log = logging.getLogger(__name__)
PAGE = "https://www.coop.se/handla/aktuella-erbjudanden/"
API_HOST = "external.api.coop.se"
API_PATH = "personalization/search/products/promotions"
ONLINE_STORE = "251300"
NECESSARY_COOKIES = "Endast nödvändiga cookies"
WAIT_S = 45


async def fetch(http: httpx.AsyncClient, browser: Browser) -> list[Offer]:
    # The API needs a key that Coop's own page sends. Let the page make its request, then repeat it.
    url, key, body = await _page_request(browser)

    # This service only knows Coop's online stores. For an ordinary shop's number it answers "200 OK, 0 products",
    # so an empty answer means: use the online store Coop's page itself asked for.
    wanted, own = settings().coop_store_id, dict(parse_qsl(urlsplit(url).query)).get("store", "")
    for store in dict.fromkeys(s for s in (wanted, own) if s) or [""]:
        try:
            if offers := await _offers(http, _with_store(url, store), key, body):
                return offers
        except httpx.HTTPStatusError:
            if store == own or not own:
                raise
        log.warning("Coop has no online offers for store %s", store or "(none)")
    return []


async def _page_request(browser: Browser) -> tuple[str, str, dict]:
    """(address, key, body) of the request for offers that Coop's page makes."""
    seen = []
    async with browser.page() as page:
        page.on("request", lambda r: seen.append(r) if API_HOST in r.url else None)
        await page.route("**/*", _with_styles)
        await page.goto(PAGE, wait_until="domcontentloaded")
        answered = False
        for _ in range(WAIT_S * 2):
            if found := next((r for r in seen if API_PATH in r.url and r.method == "POST"), None):
                break
            # Without an answer to the cookie dialog the page may load no offers. Only the necessary ones.
            if not answered and await (button := page.get_by_role("button", name=NECESSARY_COOKIES)).count():
                try:
                    await button.first.click(timeout=2_000)
                    answered = True
                except Exception as e:
                    log.debug("Cookie dialog: %s", type(e).__name__)
            await asyncio.sleep(0.5)
        else:
            # Another request to the same service carries the same key: ask for the offers with that
            found = next((r for r in seen if "/personalization/" in r.url and r.method != "OPTIONS"), None)
            if not found:
                asked = sorted({urlsplit(r.url).path for r in seen})[:8]
                raise StoreError(f"Coop's page never asked for offers. Title: {await page.title()!r}, "
                                 f"cookie dialog answered: {answered}, it asked for: {', '.join(asked) or 'nothing'}")
            log.warning("Coop's page didn't ask for offers itself, using the key from %s", urlsplit(found.url).path)
        key = (await found.all_headers()).get("ocp-apim-subscription-key")
        if not key:
            raise StoreError("Coop's page no longer sends the key we copy")
        body = json.loads(found.post_data or "{}") if API_PATH in found.url else {}
        if not isinstance(body, dict) or not isinstance(body.get("resultsOptions"), dict):
            body = {"resultsOptions": {"skip": 0, "take": 48}}
        store = dict(parse_qsl(urlsplit(found.url).query)).get("store") or ONLINE_STORE
        url = found.url if API_PATH in found.url else f"https://{API_HOST}/{API_PATH}?api-version=v1&store={store}"
        return url, key, body


async def _with_styles(route) -> None:
    """The shared browser skips stylesheets, but this page loads parts of itself together with theirs."""
    if route.request.resource_type == "stylesheet":
        await route.continue_()
    else:
        await route.fallback()


async def _offers(http: httpx.AsyncClient, url: str, key: str, body: dict) -> list[Offer]:
    offers: dict[str, Offer] = {}
    body = copy.deepcopy(body)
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
    if options["skip"] and not offers:
        raise StoreError(f"could not read any of Coop's {options['skip']} products: the format has changed")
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
