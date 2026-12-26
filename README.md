# Kampanjmiddag

Dinner recipes built on what's on offer at ICA, Willys, Coop and City Gross, with savings and nutrition per serving.
A sibling of FoodDecider: the ingredient parser and nutrition come from [FoodDecider](https://github.com/Samign/Foodddecider).

```
shops ─┐                                  ┌─ api (FastAPI, read only) ─ web (nginx, static site) ─ tunnel
       ├─ worker, once a day ─ Postgres ──┘
recept.se ─┘   └─ Ollama, headless Chromium
```

Visitors only ever read from the database. All fetching, parsing and LLM work happens in the worker.

## Start

```bash
docker compose down                    # stop the old version first
cp .env.example .env                   # fill in the two passwords: openssl rand -hex 32
docker compose up -d --build
docker compose logs -f worker          # the first refresh starts at once
```

The site is on <http://localhost:8090>. The first run takes a while: recipes are fetched with one second between
requests, as recept.se's robots.txt asks. Later runs only fetch new ones.

By default the worker shares FoodDecider's Ollama, so FoodDecider must be running. `.env.example` shows how to give
this app its own instead. If no LLM answers, the worker carries on with its built-in word list.

### Nutrition data

Some 40 basic foods are built in. For good coverage, import the USDA file FoodDecider also uses (once):

```bash
cp ../Foodddecider/src/api/Food_data_Importer/raw_data/FoodData_Central_sr_legacy_food_json_2018-04.json food_data/
docker compose exec worker python -m app.nutrition.importer /data/FoodData_Central_sr_legacy_food_json_2018-04.json
```

Recipes missing data for a main ingredient show no numbers, rather than numbers that are too low.

### Ports

All are bound to this machine only.

| | Kampanjmiddag | FoodDecider |
|---|---|---|
| Website | 8090 (`WEB_PORT`) | 8081 |
| Adminer | 8091 (`ADMINER_PORT`), with `--profile tools` | 8080 |
| Other | none | 3000, 8001, 9090, 11434 |

The tunnel can keep pointing at `http://php:80` or `http://php_app:80`; `http://web:80` is the new name.

## Everyday commands

```bash
docker compose exec worker python -m app.worker --once     # refresh now
docker compose exec kampanj-db psql -U kampanj kampanjmiddag -c "SELECT * FROM store_runs"   # did each shop work?
docker compose --profile tools up -d adminer
```

## Where things are

| | |
|---|---|
| `backend/app/stores/` | one file per shop |
| `backend/app/offers.py` | "2 för 30 kr", "köp 3 betala för 2" → price per item |
| `backend/app/products.py` | LLM: product name → ingredient |
| `backend/app/vocabulary.py` | Swedish food words; add one here when a product or ingredient isn't recognised |
| `backend/app/recipes.py` | finds and reads recipes |
| `backend/app/nutrition/` | FoodDecider's nutrition, ported from PHP |
| `backend/app/parsing/` | FoodDecider's parser files, unchanged |
| `frontend/assets/site.css` | this site's own look; `family.css` is the base shared with FoodDecider (fonts, icons, recipe view, nutrition ring) |

After changing `vocabulary.py`, rebuild and run
`docker compose exec worker python -c "from app.db import connect; from app.recipes import recalculate; recalculate(connect(autocommit=True))"`.

## Tests

```bash
cd backend && pip install -r requirements-dev.txt
TEST_DATABASE_URL=postgresql://user:pass@localhost/an_empty_test_db pytest    # the database is wiped
```
