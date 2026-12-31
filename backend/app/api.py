"""The website's API. Read only: it never fetches anything or runs the LLM while a visitor waits."""

from contextlib import asynccontextmanager
from typing import Annotated, Literal

from fastapi import Depends, FastAPI, HTTPException, Query, Response
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

from .config import settings

StoreName = Literal["citygross", "ica", "willys", "coop"]
ALL_STORES = ["citygross", "ica", "willys", "coop"]


@asynccontextmanager
async def lifespan(app: FastAPI):
    with ConnectionPool(settings().database_url, min_size=1, max_size=10, open=True, check=ConnectionPool.check_connection,
                        kwargs={"row_factory": dict_row, "autocommit": True}) as pool:
        app.state.pool = pool
        yield


app = FastAPI(title="Kampanjmiddag", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)


def db():
    with app.state.pool.connection() as conn:
        yield conn


def cached(response: Response):
    response.headers["Cache-Control"] = "public, max-age=300"      # the data changes once a day


def split_stores(stores: Annotated[str, Query(max_length=60)] = "") -> list[str]:
    wanted = [s for s in stores.split(",") if s] or ALL_STORES
    if not set(wanted) <= set(ALL_STORES):
        raise HTTPException(422, "Okänd butik")
    return wanted


def split_offers(offers: Annotated[str, Query(max_length=6000, pattern=r"^(\d{1,9}(,\d{1,9})*)?$")] = "") -> list[int]:
    return [int(i) for i in offers.split(",") if i]


Db = Annotated[object, Depends(db)]
Stores = Annotated[list[str], Depends(split_stores)]
Offers = Annotated[list[int], Depends(split_offers)]

_LIVE = "store = ANY(%(stores)s) AND ingredient IS NOT NULL AND (valid_to IS NULL OR valid_to > now())"
_OFFER = """p.id, p.store, p.name, p.brand, p.size, p.price::float, p.regular_price::float, p.price_unit, p.saving::float,
            p.min_qty, p.label, p.member_only, p.url, p.valid_to"""

# The best offer for every ingredient of every recipe: one the visitor picked first, then the biggest saving
_MATCHES = f"""
    offer_keys AS (
        SELECT p.id, p.saving, p.id = ANY(%(offers)s) AS picked, key
        FROM products p, unnest(p.food_keys) AS key WHERE {_LIVE}
    ),
    matches AS (
        SELECT DISTINCT ON (ri.recipe_id, ri.food_key) ri.recipe_id, ri.position, o.id AS offer_id, o.saving, o.picked
        FROM recipe_ingredients ri JOIN offer_keys o ON o.key = ri.food_key
        ORDER BY ri.recipe_id, ri.food_key, o.picked DESC, o.saving DESC, o.id
    )"""

_SORT = {
    "savings": "picks DESC, savings DESC, matched DESC",
    "matched": "matched DESC, savings DESC",
    "time": "r.minutes ASC NULLS LAST, savings DESC",
    "kcal": "r.reliable DESC, r.kcal ASC NULLS LAST",
    "protein": "r.reliable DESC, r.protein_g DESC NULLS LAST",
}


@app.get("/api/health")
def health(conn: Db):
    conn.execute("SELECT 1")
    return {"status": "ok"}


@app.get("/api/status", dependencies=[Depends(cached)])
def status(conn: Db):
    return conn.execute("""SELECT store, succeeded_at AS updated_at, error IS NOT NULL AS failing
                           FROM store_runs ORDER BY store""").fetchall()


@app.get("/api/offers", dependencies=[Depends(cached)])
def list_offers(conn: Db, stores: Stores):
    return conn.execute(f"""
        SELECT {_OFFER}, p.ingredient, p.food_group AS "group"
        FROM products p WHERE {_LIVE}
        ORDER BY CASE WHEN regular_price > 0 THEN 1 - price / regular_price ELSE 0 END DESC, name""",
        {"stores": stores}).fetchall()


@app.get("/api/recipes", dependencies=[Depends(cached)])
def list_recipes(conn: Db, stores: Stores, offers: Offers,
                 sort: Literal["savings", "matched", "time", "kcal", "protein"] = "savings",
                 limit: Annotated[int, Query(ge=1, le=60)] = 24, offset: Annotated[int, Query(ge=0, le=5000)] = 0):
    # Picking offers narrows the list to recipes that use at least one of them
    rows = conn.execute(f"""
        WITH {_MATCHES},
        packages AS (      -- one package can cover two lines, but is only bought and saved on once
            SELECT *, row_number() OVER (PARTITION BY recipe_id, offer_id) = 1 AS first FROM matches
        ),
        scored AS (
            SELECT recipe_id, count(*) AS matched, coalesce(sum(saving) FILTER (WHERE first), 0) AS savings,
                   count(*) FILTER (WHERE picked) AS picks
            FROM packages GROUP BY recipe_id
            HAVING cardinality(%(offers)s::int[]) = 0 OR bool_or(picked)
        )
        SELECT r.id, r.title, r.url, r.image_url, r.servings, r.minutes, r.kcal, r.protein_g, r.counted, r.total,
               s.matched, s.savings::float, s.picks, r.reliable, r.nutrition_source,
               count(*) OVER () AS hits
        FROM scored s JOIN recipes r ON r.id = s.recipe_id
        ORDER BY {_SORT[sort]}, r.id
        LIMIT %(limit)s OFFSET %(offset)s""",
        {"stores": stores, "offers": offers, "limit": limit, "offset": offset}).fetchall()
    return {"total": rows[0]["hits"] if rows else 0,
            "recipes": [{k: v for k, v in r.items() if k != "hits"} for r in rows]}


@app.get("/api/recipes/{recipe_id}", dependencies=[Depends(cached)])
def one_recipe(recipe_id: int, conn: Db, stores: Stores, offers: Offers):
    recipe = conn.execute("""SELECT id, title, url, image_url, servings, minutes, kcal, protein_g, carbs_g, fat_g, fiber_g,
                                    counted, total, reliable, nutrition_source FROM recipes WHERE id = %s""", (recipe_id,)).fetchone()
    if not recipe:
        raise HTTPException(404, "Receptet finns inte")
    recipe["ingredients"] = conn.execute(f"""
        WITH {_MATCHES}
        SELECT ri.raw, ri.grams IS NOT NULL AND ri.food_id IS NOT NULL AS counted,
               CASE WHEN p.id IS NOT NULL THEN to_jsonb(o) END AS offer
        FROM recipe_ingredients ri
        LEFT JOIN matches m ON m.recipe_id = ri.recipe_id AND m.position = ri.position
        LEFT JOIN products p ON p.id = m.offer_id
        LEFT JOIN LATERAL (SELECT {_OFFER}) o ON true
        WHERE ri.recipe_id = %(id)s ORDER BY ri.position""",
        {"stores": stores, "offers": offers, "id": recipe_id}).fetchall()
    return recipe
