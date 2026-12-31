"""One refresh: offers from the four shops, then recipes for what's on offer."""

import asyncio
import logging

import httpx
import psycopg

from .browser import Browser
from .config import settings
from .llm import LLM
from .nutrition.matcher import Matcher
from .offers import Offer
from .products import Food, classify
from .recipes import NotAllowed, RecipeSite, save
from .sites import enabled
from .stores import base, citygross, coop, ica, willys
from .vocabulary import CARB, PROTEIN, VEGETABLE

log = logging.getLogger(__name__)

STORES = {
    "citygross": lambda http, browser: citygross.fetch(http),
    "willys": lambda http, browser: willys.fetch(http),
    "ica": lambda http, browser: ica.fetch(http),
    "coop": coop.fetch,
}


async def refresh(conn: psycopg.Connection) -> None:
    llm = LLM()
    try:
        async with base.client() as http, Browser() as browser:
            await refresh_offers(conn, llm, http, browser)
            await refresh_recipes(conn, llm, [RecipeSite(s, http, browser, llm) for s in enabled()])
    finally:
        await llm.close()


async def refresh_offers(conn, llm, http: httpx.AsyncClient, browser: Browser) -> None:
    results = await asyncio.gather(*(fetch(http, browser) for fetch in STORES.values()), return_exceptions=True)
    # A shop that fails keeps its previous offers and never stops the others
    for store, result in zip(STORES, results):
        error = None
        if isinstance(result, BaseException):
            error = f"{type(result).__name__}: {result}"[:300]
        elif not result:
            error = "the shop returned no offers"
        if error:
            log.error("%s failed: %s", store, error)
        else:
            foods = await classify(conn, llm, result)
            save_offers(conn, store, result, foods)
            log.info("%s: %d offers, %d of them ingredients", store, len(result), sum(1 for f in foods.values() if f))
        conn.execute(
            """INSERT INTO store_runs (store, attempted_at, succeeded_at, offers, error)
               VALUES (%(store)s, now(), CASE WHEN %(error)s::text IS NULL THEN now() END, %(n)s, %(error)s)
               ON CONFLICT (store) DO UPDATE SET attempted_at = now(), error = EXCLUDED.error,
                   succeeded_at = COALESCE(EXCLUDED.succeeded_at, store_runs.succeeded_at),
                   offers = CASE WHEN EXCLUDED.error IS NULL THEN EXCLUDED.offers ELSE store_runs.offers END""",
            {"store": store, "error": error, "n": 0 if error else len(result)})


def save_offers(conn, store: str, offers: list[Offer], foods: dict[str, Food | None]) -> None:
    """Replaces one shop's offers in a single transaction, so visitors never see a half-filled list."""
    rows = []
    for o in {o.external_id: o for o in offers}.values():
        food = foods.get(o.external_id)
        rows.append((store, o.external_id, o.name, o.brand, o.size, o.category, o.price, o.regular_price, o.price_unit,
                     o.saving, o.min_qty, o.label, o.member_only, o.url, o.image_url, o.valid_to,
                     food.ingredient if food else None, food.group if food else None, list(food.keys) if food else []))
    with conn.transaction(), conn.cursor() as cur:
        cur.executemany(
            """INSERT INTO products (store, external_id, name, brand, size, category, price, regular_price, price_unit,
                                     saving, min_qty, label, member_only, url, image_url, valid_to, ingredient,
                                     food_group, food_keys)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
               ON CONFLICT (store, external_id) DO UPDATE SET name = EXCLUDED.name, brand = EXCLUDED.brand,
                   size = EXCLUDED.size, category = EXCLUDED.category, price = EXCLUDED.price,
                   regular_price = EXCLUDED.regular_price, price_unit = EXCLUDED.price_unit, saving = EXCLUDED.saving,
                   min_qty = EXCLUDED.min_qty, label = EXCLUDED.label, member_only = EXCLUDED.member_only,
                   url = EXCLUDED.url, image_url = EXCLUDED.image_url, valid_to = EXCLUDED.valid_to,
                   ingredient = EXCLUDED.ingredient, food_group = EXCLUDED.food_group,
                   food_keys = EXCLUDED.food_keys, updated_at = now()""", rows)
        cur.execute("DELETE FROM products WHERE store = %s AND external_id <> ALL(%s)", (store, [r[1] for r in rows]))


async def refresh_recipes(conn, llm, sites: list[RecipeSite]) -> None:
    """Every site at its own pace, side by side. A site that is down or says no never stops the others."""
    matcher = Matcher(conn)
    results = await asyncio.gather(*(_search_site(conn, llm, matcher, site) for site in sites), return_exceptions=True)
    for site, result in zip(sites, results):
        if isinstance(result, psycopg.Error):
            raise result
        if isinstance(result, BaseException):
            log.error("%s failed: %s: %s", site.name, type(result).__name__, result)


async def _search_site(conn, llm, matcher: Matcher, site: RecipeSite) -> None:
    cfg = settings()
    # The ingredients a dinner is built on, biggest saving first; each is searched for once a fortnight
    terms = [r["ingredient"] for r in conn.execute(
        """SELECT ingredient FROM products p
           WHERE ingredient IS NOT NULL AND food_group = ANY(%s)
             AND NOT EXISTS (SELECT 1 FROM search_terms t WHERE t.site = %s AND t.term = p.ingredient
                             AND t.searched_at > now() - make_interval(days => %s))
           GROUP BY ingredient
           ORDER BY bool_or(food_group = %s) DESC, max(saving) DESC LIMIT %s""",
        ([PROTEIN, VEGETABLE, CARB], site.name, cfg.term_max_age_days, PROTEIN, cfg.terms_per_run))]
    saved = 0
    failures = 0
    for term in terms:
        try:
            urls = await site.search(term)
            have = {r["url"] for r in conn.execute("SELECT url FROM recipes WHERE url = ANY(%s)", (urls,))}
            for url in urls:
                if url not in have and (recipe := await _read(site, url)):
                    await save(conn, llm, matcher, recipe)
                    saved += 1
        except psycopg.Error:
            raise
        except NotAllowed as e:
            log.warning("%s: skipped", e)
            return
        except Exception as e:
            failures += 1
            log.warning("%s: search for %r failed: %s", site.name, term, e)
            if failures >= 5:                    # the site is down or blocking us: try again tomorrow
                log.error("%s: giving up for now", site.name)
                break
            continue
        if urls:
            failures = 0
        # Nothing found may be a hiccup on their side, so that isn't remembered for as long
        conn.execute(
            """INSERT INTO search_terms (site, term, found, searched_at)
               VALUES (%(s)s, %(t)s, %(n)s, now() - make_interval(days => %(back)s))
               ON CONFLICT (site, term) DO UPDATE SET found = EXCLUDED.found, searched_at = EXCLUDED.searched_at""",
            {"s": site.name, "t": term, "n": len(urls), "back": 0 if urls else max(0, cfg.term_max_age_days - 3)})
    log.info("%s: searched for %d ingredients, saved %d new recipes", site.name, len(terms), saved)


async def _read(site: RecipeSite, url: str):
    try:
        recipe = await site.recipe(url)
        if not recipe:
            log.info("No ingredients found on %s", url)
        return recipe
    except NotAllowed:
        raise                                    # stops this site; the ingredient is searched for again next time
    except Exception as e:
        log.warning("Could not read %s: %s", url, e)
        return None
