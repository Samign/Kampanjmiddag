"""From the shops' offers to what the website gets, on a real database."""

import os
from datetime import UTC, datetime, timedelta

import httpx
import pytest

from app import pipeline
from app.db import migrate
from app.nutrition.matcher import Matcher
from app.offers import Offer
from app.parsing.ingredient_parser import parse_ingredient_line
from app.recipes import NotAllowed, Recipe, recalculate, save
from app.worker import update_saved_recipes
from tests.test_products import FakeLLM

NO_LLM = FakeLLM(up=False)


def make_recipe(slug, lines, **kw):
    return Recipe(f"https://recept.se/recept/{slug}", slug.title(), "jsonld", [parse_ingredient_line(x) for x in lines],
                  **{"servings": 4, "minutes": 30, **kw})


def willys_offers():
    return [
        Offer("willys", "farsen", "Blandfärs 20% 800g", price=80, regular_price=100, url="https://w/1"),
        Offer("willys", "gradde", "Vispgrädde 36% 5dl", price=25, regular_price=30, url="https://w/2", min_qty=2,
              label="2 för 50 kr"),
        Offer("willys", "gammal", "Lax i bit 500g", price=50, regular_price=90, url="https://w/3",
              valid_to=datetime.now(UTC) - timedelta(days=1)),
        Offer("willys", "papper", "Toalettpapper", price=20, regular_price=40, url="https://w/4", category="hem-och-stad/papper"),
    ]


@pytest.fixture
async def site(conn, monkeypatch):
    async def ok(offers):
        return offers

    async def broken():
        raise httpx.ConnectError("no route")

    monkeypatch.setattr(pipeline, "STORES", {
        "willys": lambda h, b: ok(willys_offers()),
        "ica": lambda h, b: ok([Offer("ica", "tomat", "Körsbärstomater 500g", price=15, regular_price=30, url="https://i/1"),
                                Offer("ica", "fars", "Nötfärs 500g", price=50, regular_price=60, url="https://i/2")]),
        "coop": lambda h, b: broken(), "citygross": lambda h, b: ok([])})
    await pipeline.refresh_offers(conn, NO_LLM, None, None)
    matcher = Matcher(conn)
    for r in (make_recipe("kottfarssas", ["500 g köttfärs", "2 dl vispgrädde", "1 gul lök", "1 tsk salt"]),
              make_recipe("tomatsoppa", ["500 g tomater", "2 dl grädde"], minutes=15),
              make_recipe("lax", ["600 g laxfilé"]), make_recipe("utan-portioner", ["500 g nötfärs"], servings=None)):
        await save(conn, NO_LLM, matcher, r)

    from app.api import app
    os.environ["DATABASE_URL"] = os.environ["TEST_DATABASE_URL"]
    async with app.router.lifespan_context(app):
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app), base_url="http://test") as client:
            yield client


async def get(site, path, **params):
    response = await site.get(path, params=params)
    assert response.status_code == 200, response.text
    return response.json()


async def test_only_live_ingredients_are_listed(site):
    offers = await get(site, "/api/offers")
    assert [o["ingredient"] for o in offers] == ["körsbärstomater", "blandfärs", "nötfärs", "vispgrädde"]    # by discount
    assert [o["ingredient"] for o in await get(site, "/api/offers", stores="ica")] == ["körsbärstomater", "nötfärs"]


async def test_one_broken_shop_does_not_stop_the_rest(site, conn):
    status = {s["store"]: s for s in await get(site, "/api/status")}
    assert status["coop"]["failing"] and status["citygross"]["failing"] and not status["willys"]["failing"]
    # ...and a shop that breaks later keeps the offers it had
    before = conn.execute("SELECT count(*) AS n FROM products").fetchone()["n"]
    pipeline.STORES["willys"] = pipeline.STORES["coop"]
    await pipeline.refresh_offers(conn, NO_LLM, None, None)
    assert conn.execute("SELECT count(*) AS n FROM products").fetchone()["n"] == before
    assert conn.execute("SELECT succeeded_at IS NOT NULL AND error IS NOT NULL AS ok FROM store_runs WHERE store='willys'").fetchone()["ok"]


async def test_recipes_ranked_by_savings(site):
    data = await get(site, "/api/recipes")
    assert [(r["title"], r["matched"], r["savings"]) for r in data["recipes"]] == [
        ("Kottfarssas", 2, 25.0),          # blandfärs (20) beats nötfärs (10) for "köttfärs", plus vispgrädde
        ("Tomatsoppa", 2, 20.0),           # "tomater" and "grädde" are covered by the more specific products
        ("Utan-Portioner", 1, 10.0)]       # "nötfärs" is not covered by blandfärs; lax has expired
    assert data["total"] == 3


async def test_picking_an_offer(site):
    beef = next(o for o in await get(site, "/api/offers") if o["ingredient"] == "nötfärs")
    data = await get(site, "/api/recipes", offers=beef["id"])
    assert {r["title"]: r["savings"] for r in data["recipes"]} == {"Kottfarssas": 15.0, "Utan-Portioner": 10.0}
    detail = await get(site, f"/api/recipes/{data['recipes'][0]['id']}", offers=beef["id"])
    assert [i["offer"] and i["offer"]["store"] for i in detail["ingredients"]] == ["ica", "willys", None, None]
    assert (await get(site, "/api/recipes", stores="willys", offers=beef["id"]))["total"] == 0


async def test_sorting_paging_and_nutrition(site):
    assert [r["title"] for r in (await get(site, "/api/recipes", sort="time"))["recipes"]][0] == "Tomatsoppa"
    page = await get(site, "/api/recipes", limit=1, offset=1)
    assert page["total"] == 3 and [r["title"] for r in page["recipes"]] == ["Tomatsoppa"]
    recipe = (await get(site, "/api/recipes"))["recipes"][0]
    # 500 g mince (215 kcal), 2 dl cream (350), 1 onion of 110 g (40), salt (0)
    assert recipe["kcal"] == pytest.approx((5 * 215 + 2 * 350 + 1.1 * 40) / 4, abs=0.1)
    assert (recipe["counted"], recipe["total"]) == (4, 4)
    assert next(r for r in (await get(site, "/api/recipes"))["recipes"] if r["title"] == "Utan-Portioner")["kcal"] is None


@pytest.mark.parametrize("path", ["/api/offers?stores=lidl", "/api/recipes?offers=1;drop", "/api/recipes?sort=x",
                                  "/api/recipes?limit=1000"])
async def test_bad_input_is_refused(site, path):
    assert (await site.get(path)).status_code == 422


async def test_unknown_recipe(site):
    assert (await site.get("/api/recipes/999999")).status_code == 404


async def test_recalculate_gives_the_same_result(site, conn):
    query = "SELECT id, kcal, counted FROM recipes ORDER BY id"
    before = conn.execute(query).fetchall()
    assert recalculate(conn) == 4 and conn.execute(query).fetchall() == before


async def test_a_term_is_searched_once_and_known_recipes_are_not_read_again(site, conn):
    class Site:
        name = "recept.se"

        def __init__(self):
            self.searched, self.read = [], []

        async def search(self, term):
            self.searched.append(term)
            return ["https://recept.se/recept/kottfarssas", f"https://recept.se/recept/ny-{term}"]

        async def recipe(self, url):
            self.read.append(url)
            return make_recipe(url.rsplit("/", 1)[1], ["1 lök", "2 dl ris"])

    fake = Site()
    await pipeline.refresh_recipes(conn, NO_LLM, [fake])
    assert fake.searched[0] == "lax"                      # protein with the biggest saving first
    assert "https://recept.se/recept/kottfarssas" not in fake.read and len(fake.read) == len(fake.searched)
    count = len(fake.searched)
    await pipeline.refresh_recipes(conn, NO_LLM, [fake])
    assert len(fake.searched) == count

    # Another site has its own memory, and one that breaks or says no doesn't stop it
    class Broken(Site):
        name = "ica.se"

        async def search(self, term):
            raise NotAllowed("robots.txt")

    other = Site()
    other.name = "koket.se"
    await pipeline.refresh_recipes(conn, NO_LLM, [Broken(), other])
    assert len(other.searched) == count


async def test_english_recipe_meets_swedish_offers_and_the_page_fills_in_for_missing_data(site, conn):
    lines = [parse_ingredient_line(x) for x in ("500g beef mince", "200ml double cream", "300g jackfruit surprise")]
    url = "https://www.bbcgoodfood.com/recipes/x"
    nutrition = {"kcal": 600, "protein_g": 30, "carbs_g": 20, "fat_g": 44, "fiber_g": None}
    await save(conn, NO_LLM, Matcher(conn), Recipe(url, "X", "jsonld", lines, servings=4, nutrition=nutrition))
    found = next(r for r in (await get(site, "/api/recipes"))["recipes"] if r["url"] == url)
    assert (found["matched"], found["kcal"], found["reliable"], found["nutrition_source"]) == (2, 600, True, "site")
    recalculate(conn)
    assert (await get(site, f"/api/recipes/{found['id']}"))["nutrition_source"] == "site"


def test_an_older_database_is_upgraded_and_recalculated_once(conn):
    conn.execute("""DROP TABLE search_terms, meta;
                    ALTER TABLE recipes DROP COLUMN site_nutrition, DROP COLUMN nutrition_source;
                    CREATE TABLE search_terms (term TEXT PRIMARY KEY, searched_at TIMESTAMPTZ NOT NULL DEFAULT now(), found INT NOT NULL);
                    INSERT INTO search_terms (term, found) VALUES ('lax', 3);
                    INSERT INTO recipes (id, url, title, servings, parsed_by) OVERRIDING SYSTEM VALUE
                        VALUES (1, 'https://recept.se/recept/x', 'X', 4, 'jsonld');
                    INSERT INTO recipe_ingredients (recipe_id, position, raw, name, amount) VALUES (1, 0, '3 hg köttfärs', 'Hg köttfärs', 3)""")
    migrate(conn)
    migrate(conn)
    assert conn.execute("SELECT site FROM search_terms WHERE term = 'lax'").fetchone()["site"] == "recept.se"
    assert update_saved_recipes(conn) == 1 and update_saved_recipes(conn) == 0
    row = conn.execute("SELECT name, unit, grams, food_key FROM recipe_ingredients").fetchone()
    assert row == {"name": "Köttfärs", "unit": "g", "grams": 300, "food_key": "köttfärs"}


async def test_ingredients_are_searched_for_again_after_a_refusal(site, conn):
    class Refusing:
        name = "ica.se"

        async def search(self, term):
            return ["https://www.ica.se/recept/x-1/"]

        async def recipe(self, url):
            raise NotAllowed("403")

    await pipeline.refresh_recipes(conn, NO_LLM, [Refusing()])
    assert conn.execute("SELECT count(*) AS n FROM search_terms WHERE site = 'ica.se'").fetchone()["n"] == 0
