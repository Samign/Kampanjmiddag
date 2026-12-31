# Kampanjmiddag

Dinner recipes built on what's on offer at ICA, Willys, Coop and City Gross, with savings and nutrition per serving.
A sibling of FoodDecider: the ingredient parser and nutrition come from [FoodDecider](https://github.com/Samign/Foodddecider).

```
shops ─┐                                  ┌─ api (FastAPI, read only) ─ web (nginx, static site) ─ tunnel
       ├─ worker, once a day ─ Postgres ──┘
recipe sites ─┘   └─ Ollama, headless Chromium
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
requests to the same site (more if its robots.txt asks for it), the sites side by side. Later runs only fetch new ones.

By default the worker shares FoodDecider's Ollama, so FoodDecider must be running. `.env.example` shows how to give
this app its own instead. If no LLM answers, the worker carries on with its built-in word list.

### Nutrition data

`backend/app/nutrition/foods.txt` holds some 300 foods with Swedish and English names, nutrition (USDA, or typical Swedish
labels) and weights per piece, slice, can, pack and so on. It covers ordinary recipes by itself. When an ingredient isn't
counted, add it there; the worker recalculates all saved recipes the next time it starts.

An ingredient is looked up there first, then the way FoodDecider does it. For rarer foods, import its USDA file too (once):

```bash
cp ../Foodddecider/src/api/Food_data_Importer/raw_data/FoodData_Central_sr_legacy_food_json_2018-04.json food_data/
docker compose exec worker python -m app.nutrition.importer /data/FoodData_Central_sr_legacy_food_json_2018-04.json
```

Recipes missing data for a main ingredient show the numbers the recipe's own page states, if they add up, and otherwise
none, rather than numbers that are too low. "Smör till stekning" without an amount counts as a tablespoon, and salt,
spices and herbs without one as nothing.

### Recipe sites

recept.se, koket.se, ica.se and bbcgoodfood.com; choose with `RECIPE_SITES`. A new one is an entry in `backend/app/sites.py`.
Each site's robots.txt is read at every run, and a site that doesn't allow its search is skipped (see the worker's log).
English recipes are matched to Swedish offers through the word list at the end of `vocabulary.py`.

### How local the offers are

| | Setting | Same in the whole country? |
|---|---|---|
| Willys | `WILLYS_STORE_ID` | Nearly: 155-156 online offers in each of three stores compared on 31 December 2026 |
| City Gross | none | One list for all, as the site gives it without a store |
| Coop | `COOP_STORE_ID` | The online store's offers. Ordinary shops have their own weekly offers, in a different service this app doesn't read |
| ICA | `ICA_STORE_ID` | No: every shop sets its own prices and offers. Use the shop you go to |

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
| `backend/app/sites.py` | the recipe sites |
| `backend/app/recipes.py` | finds and reads recipes |
| `backend/app/ingredients.py` | Swedish measures the shared parser doesn't know: "3 hg", "1 kruka" |
| `backend/app/nutrition/foods.txt` | foods, nutrition and weights; the rest of the folder is FoodDecider's nutrition, ported from PHP |
| `backend/app/parsing/` | FoodDecider's parser files, unchanged |
| `frontend/assets/site.css` | this site's own look; `family.css` is the base shared with FoodDecider (fonts, icons, recipe view, nutrition ring) |

After changing `vocabulary.py` or `foods.txt`, rebuild (`docker compose up -d --build`): saved recipes are recalculated when
the worker starts.

## Tests

```bash
cd backend && pip install -r requirements-dev.txt
TEST_DATABASE_URL=postgresql://user:pass@localhost/an_empty_test_db pytest    # the database is wiped
```
