"""The shops' answers, cut down from real ones (December 2026)."""

import json
from contextlib import asynccontextmanager

import httpx
import pytest
import respx

from app.config import settings
from app.stores import base, citygross, coop, ica, willys


def willys_product(code="100243933_ST", name="Risgröt", regular=13.9, promotions=None, **extra):
    return {"code": code, "name": name, "manufacturer": "Felix", "displayVolume": "500g", "priceValue": regular,
            "priceUnit": "kr/st", "googleAnalyticsCategory": "fardigmat|grot", "averageWeight": None,
            "image": {"url": "https://assets.axfood.se/x"}, **extra,
            "potentialPromotions": promotions or [
                {"price": {"value": 12.0}, "qualifyingCount": 2, "campaignType": "GENERAL", "code": "2500330535",
                 "validUntil": 1798239599000}]}


def test_willys_bundle_price_is_per_item():
    offer = willys.parse(willys_product())
    assert (offer.price, offer.regular_price, offer.min_qty, offer.label) == (12.0, 13.9, 2, "2 för 24 kr")
    assert offer.category == "fardigmat/grot" and offer.valid_to.year == 2026


def test_willys_sold_by_weight():
    offer = willys.parse(willys_product("100967045_KG", "Lammgrytbitar Fryst Nya Zeeland", 109.0, [
        {"price": {"value": 98.0}, "qualifyingCount": None, "campaignType": "LOYALTY", "code": "1"}],
        priceUnit="kr/kg", averageWeight=2.2))
    assert (offer.price_unit, offer.saving, offer.member_only, offer.min_qty) == ("kg", 24.2, True, 1)


def test_willys_takes_the_best_of_two_campaigns():
    offer = willys.parse(willys_product(regular=49.9, promotions=[
        {"price": {"value": 33.333333333333336}, "qualifyingCount": 3, "campaignType": "LOYALTY", "code": "a"},
        {"price": {"value": 39.9}, "qualifyingCount": 1, "campaignType": "GENERAL", "code": "b"}]))
    assert (offer.price, offer.label) == (33.33, "3 för 100 kr")


@pytest.mark.parametrize("promotions", [None, [], [{"price": None}]])
def test_willys_product_without_a_campaign_is_skipped(promotions):
    assert willys.parse({"code": "1_ST", "name": "x", "potentialPromotions": promotions}) is None


@respx.mock
async def test_willys_reads_every_page():
    """The old scraper added the page size to the page number (0, 20, 40...) and only ever got the first page."""
    def answer(request):
        page = int(request.url.params["page"])
        return httpx.Response(200, json={"results": [willys_product(f"{page}{i}_ST") for i in range(2)],
                                         "pagination": {"numberOfPages": 3}})
    route = respx.get(willys.URL).mock(side_effect=answer)
    async with base.client() as http:
        offers = await willys.fetch(http)
    assert route.call_count == 3 and len({o.external_id for o in offers}) == 6


CITYGROSS_EGGS = {
    "id": "101409084_ST", "name": "Ägg 15p Frigående inomhus", "brand": "STJÄRNÄGG", "category": "Ägg",
    "url": "/matvaror/mejeri-ost-och-agg/agg/stjärnägg-ägg-15p-frigående-inomhus-p101409084_ST",
    "productStoreDetails": {"prices": {
        "currentPrice": {"price": 42.5, "unit": "PCE"}, "ordinaryPrice": {"price": 42.5, "unit": "PCE"},
        "activePromotion": {"membersOnly": True, "minQuantity": 1, "value": 20, "to": "2026-12-27T23:59:00+01:00",
                            "priceDetails": {"price": 20, "unit": "PCE"}}}}}
CITYGROSS_COFFEE = {
    "id": "101880385_ST", "name": "Skånerost Bryggkaffe", "brand": "ZOÉGAS", "category": "Kaffe",
    "url": "/matvaror/dryck/kaffe/zoégas-p101880385_ST",
    "productStoreDetails": {"prices": {
        "currentPrice": {"price": 82.95}, "ordinaryPrice": {"price": 82.95},
        "activePromotion": {"membersOnly": False, "minQuantity": 2, "value": 115,
                            "priceDetails": {"price": 57.5, "unit": "PCE"}}}}}


def test_citygross():
    eggs, coffee = citygross.parse(CITYGROSS_EGGS), citygross.parse(CITYGROSS_COFFEE)
    assert (eggs.price, eggs.regular_price, eggs.member_only, eggs.label) == (20, 42.5, True, None)
    assert eggs.category == "mejeri-ost-och-agg/agg" and " " not in eggs.url
    assert (coffee.price, coffee.min_qty, coffee.label) == (57.5, 2, "2 för 115 kr")
    assert citygross.parse({"id": "1", "name": "x", "productStoreDetails": {"prices": {"activePromotion": None}}}) is None


@respx.mock
async def test_citygross_steps_by_what_it_got_and_stops():
    products = [CITYGROSS_EGGS | {"id": str(i)} for i in range(60)]
    respx.get(citygross.URL).mock(side_effect=lambda r: httpx.Response(200, json={
        "items": products[int(r.url.params["skip"]):][:24]}))                       # the site caps `take` at 24
    async with base.client() as http:
        assert len(await citygross.fetch(http)) == 60


def ica_page(products):
    state = {"data": {"products": {"productEntities": {p["retailerProductId"]: p for p in products}}}}
    return (f'<html><script data-test="initial-state-script">window.__INITIAL_STATE__ = {json.dumps(state)};\n'
            f'window.other = {{"a": 1}};</script></html>')


def ica_product(name, current, original=None, offer=None):
    price = {"current": {"amount": str(current)}} | ({"original": {"amount": str(original)}} if original else {})
    return {"retailerProductId": name[:8], "name": name, "price": price, "offer": offer and {"description": offer}}


@pytest.mark.parametrize("product, price, regular, count", [
    (ica_product("Smör Normalsaltat 500g Arla", 40.0, 58.9), 40.0, 58.9, 1),
    (ica_product("Lax Färsk Kallrökt 150g", 44.4, offer="2 för 75 kr"), 37.5, 44.4, 2),
    (ica_product("Senapssill 230g Abba", 24.9, offer="Köp 3 betala för 2"), 16.6, 24.9, 3),
    (ica_product("Julrevben Färska Tjocka ca 1,25kg", 86.25, 106.38, "69 kr/kg"), 86.25, 106.38, 1),
    (ica_product("Apelsiner Valencia Late 1kg", 15.0, 21.9, "15 kr/st"), 15.0, 21.9, 1),
])
def test_ica_prices(product, price, regular, count):
    offer = ica.parse(product)
    assert (offer.price, offer.regular_price, offer.min_qty) == (price, regular, count)


def test_ica_page_and_products_without_a_discount():
    products = ica.products_from_html(ica_page([
        ica_product("Smör 500g", 40, 58.9), ica_product("Mjölk utan rabatt", 15)]))
    assert [bool(ica.parse(p)) for p in products] == [True, False]
    with pytest.raises(base.StoreError):
        ica.products_from_html("<html>Vi har tekniska problem</html>")


def test_coop():
    offer = coop.parse({
        "ean": "7310865004703", "name": "Färskost Naturell", "manufacturerName": "Philadelphia",
        "onlinePromotions": [{"priceData": {"b2cPrice": 35.0}, "numberOfProductRequired": 2}],
        "salesPriceData": {"b2cPrice": 19.9},
        "navCategories": [{"name": ""}, {"name": "Färskost", "superCategories": [
            {"name": "Ost", "superCategories": [{"name": "Mejeri & ägg"}]}]}]})
    assert (offer.price, offer.regular_price, offer.label) == (17.5, 19.9, "2 för 35 kr")
    assert offer.category == "mejeri-agg/ost/farskost"
    assert offer.url == "https://www.coop.se/handla/varor/mejeri-agg/ost/farskost/farskost-naturell-7310865004703"
    assert coop.parse({"ean": "1", "name": "x", "onlinePromotions": []}) is None
    assert "store=730400" in coop._with_store("https://external.api.coop.se/p?api-version=v1&store=251300", "730400")


COOP_API = "https://external.api.coop.se/personalization/search/products/promotions?api-version=v1&store=251300"


class CoopBrowser:
    """Coop's page, as far as coop.fetch sees it: it asks for offers once the cookie dialog has been answered."""

    def __init__(self, url=COOP_API):
        self.url = url

    @asynccontextmanager
    async def page(self):
        api = self.url

        class Request:
            url, method, post_data = api, "POST", json.dumps({"resultsOptions": {"skip": 48, "take": 2}})

            async def all_headers(self):
                return {"ocp-apim-subscription-key": "k"}

        class Button:
            first = property(lambda self: self)

            async def count(self):
                return 1

            async def click(self, timeout):
                if api:
                    page.listener(Request())

        class Page:
            def on(self, event, listener):
                self.listener = listener

            def get_by_role(self, role, name):
                assert (role, name) == ("button", "Endast nödvändiga cookies")
                return Button()

            async def nothing(self, *_, **__):
                pass
            route = goto = nothing

            async def title(self):
                return "Coop"
        page = Page()
        yield page


def coop_product(i):
    return {"ean": str(i), "name": f"Nötfärs {i}", "onlinePromotions": [{"priceData": {"b2cPrice": 139}}],
            "salesPriceData": {"b2cPrice": 199}}


@pytest.fixture
def coop_store(monkeypatch):
    monkeypatch.setattr(coop, "WAIT_S", 1)

    def use(store):
        monkeypatch.setenv("COOP_STORE_ID", store)
        settings.cache_clear()
    yield use
    settings.cache_clear()


@respx.mock
@pytest.mark.parametrize("store, asked", [("730400", ["730400", "251300"]), ("", ["251300"]), ("251300", ["251300"])])
async def test_coop_shop_without_online_offers_falls_back_to_the_online_store(coop_store, store, asked):
    """An ordinary shop's number gives "200 OK, 0 products": that is why Coop returned nothing."""
    coop_store(store)
    stores = []

    def answer(request):
        if (s := request.url.params["store"]) not in stores:
            stores.append(s)
        skip = json.loads(request.content)["resultsOptions"]["skip"]
        items = [coop_product(i) for i in range(5)] if s == "251300" else []
        return httpx.Response(200, json={"results": {"count": len(items), "items": items[skip:skip + 2]}})
    respx.post(host="external.api.coop.se").mock(side_effect=answer)
    async with base.client() as http:
        offers = await coop.fetch(http, CoopBrowser())
    assert stores == asked and len(offers) == 5 and offers[0].saving == 60


@respx.mock
async def test_coop_says_so_when_the_format_has_changed(coop_store):
    coop_store("")
    respx.post(host="external.api.coop.se").respond(json={"results": {"count": 1, "items": [{"id": 1, "title": "x"}]}})
    async with base.client() as http:
        with pytest.raises(base.StoreError, match="format"):
            await coop.fetch(http, CoopBrowser())


@respx.mock
async def test_coop_uses_the_key_from_another_request_or_says_what_it_saw(coop_store):
    coop_store("")
    route = respx.post(host="external.api.coop.se").respond(json={"results": {"count": 1, "items": [coop_product(1)]}})
    async with base.client() as http:
        other = CoopBrowser("https://external.api.coop.se/personalization/search/recommend/popular?store=251300")
        assert len(await coop.fetch(http, other)) == 1
        assert route.calls.last.request.url.path == "/personalization/search/products/promotions"
        with pytest.raises(base.StoreError, match="never asked for offers.*'Coop'.*nothing"):
            await coop.fetch(http, CoopBrowser(url=None))
