-- Safe to run on every start (IF NOT EXISTS throughout).

CREATE TABLE IF NOT EXISTS products (
    id            INT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    store         TEXT NOT NULL,
    external_id   TEXT NOT NULL,              -- the shop's own id: keeps ours stable between refreshes
    name          TEXT NOT NULL,
    brand         TEXT,
    size          TEXT,
    category      TEXT,                       -- the shop's category path, "kott-chark-och-fagel/kott"
    price         NUMERIC(10,2) NOT NULL,     -- for ONE item (or one kg), also in "3 för 100 kr"
    regular_price NUMERIC(10,2),              -- NULL when the shop doesn't say
    price_unit    TEXT NOT NULL DEFAULT 'st' CHECK (price_unit IN ('st', 'kg')),
    saving        NUMERIC(10,2) NOT NULL DEFAULT 0,   -- kr per package
    min_qty       INT NOT NULL DEFAULT 1,     -- how many you must buy to get the price
    label         TEXT,                       -- "3 för 100 kr"
    member_only   BOOLEAN NOT NULL DEFAULT FALSE,
    url           TEXT NOT NULL,
    image_url     TEXT,
    valid_to      TIMESTAMPTZ,
    ingredient    TEXT,                       -- "kycklingfilé"; NULL = not something you cook with
    food_group    TEXT,
    food_keys     TEXT[] NOT NULL DEFAULT '{}',  -- recipe ingredients this can be used for
    updated_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (store, external_id)
);
CREATE INDEX IF NOT EXISTS products_store_idx ON products (store) WHERE ingredient IS NOT NULL;

-- The LLM's answers, so every product name is only asked about once
CREATE TABLE IF NOT EXISTS product_parses (
    name_key   TEXT PRIMARY KEY,
    ingredient TEXT,
    food_group TEXT,
    model      TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS store_runs (
    store        TEXT PRIMARY KEY,
    attempted_at TIMESTAMPTZ NOT NULL,
    succeeded_at TIMESTAMPTZ,
    offers       INT NOT NULL DEFAULT 0,
    error        TEXT
);

-- Food data per 100 g: built-in basics plus, if imported, USDA (python -m app.nutrition.importer)
CREATE TABLE IF NOT EXISTS foods (
    id              INT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    source          TEXT NOT NULL,
    source_id       TEXT NOT NULL,
    name_en         TEXT NOT NULL,
    energy_kcal     REAL,
    protein_g       REAL,
    carbs_g         REAL,
    fat_g           REAL,
    fiber_g         REAL,
    grams_per_ml    REAL,
    grams_per_piece REAL,
    UNIQUE (source, source_id)
);
CREATE INDEX IF NOT EXISTS foods_name_fts ON foods USING GIN (to_tsvector('english', name_en));

CREATE TABLE IF NOT EXISTS ingredient_translations (
    source_name TEXT PRIMARY KEY,
    name_en     TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS recipes (
    id         INT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    url        TEXT NOT NULL UNIQUE,
    title      TEXT NOT NULL,
    image_url  TEXT,
    servings   INT CHECK (servings > 0),
    minutes    INT CHECK (minutes > 0),
    -- Per serving; NULL when servings are unknown or nothing could be counted
    kcal       REAL,
    protein_g  REAL,
    carbs_g    REAL,
    fat_g      REAL,
    fiber_g    REAL,
    counted    INT NOT NULL DEFAULT 0,        -- ingredients included in the numbers above...
    total      INT NOT NULL DEFAULT 0,        -- ...out of this many
    reliable   BOOLEAN NOT NULL DEFAULT FALSE, -- enough of the food was counted to show the numbers
    parsed_by  TEXT NOT NULL,                 -- jsonld | html | llm | datalayer
    fetched_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS recipe_ingredients (
    recipe_id INT NOT NULL REFERENCES recipes(id) ON DELETE CASCADE,
    position  INT NOT NULL,
    raw       TEXT NOT NULL,                  -- as the page wrote it
    name      TEXT NOT NULL,
    amount    REAL,
    unit      TEXT,
    food_key  TEXT,                           -- matched against products.food_keys
    food_id   INT REFERENCES foods(id) ON DELETE SET NULL,
    grams     REAL,
    PRIMARY KEY (recipe_id, position)
);
CREATE INDEX IF NOT EXISTS recipe_ingredients_key_idx ON recipe_ingredients (food_key) WHERE food_key IS NOT NULL;

-- When each ingredient was last searched for on each recipe site
CREATE TABLE IF NOT EXISTS search_terms (
    term        TEXT NOT NULL,
    searched_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    found       INT NOT NULL
);
-- Added when more sites than recept.se came along
ALTER TABLE search_terms ADD COLUMN IF NOT EXISTS site TEXT NOT NULL DEFAULT 'recept.se';
ALTER TABLE search_terms DROP CONSTRAINT IF EXISTS search_terms_pkey;
CREATE UNIQUE INDEX IF NOT EXISTS search_terms_site_term_idx ON search_terms (site, term);

-- What the recipe page itself says per serving, and whose numbers are shown: 'calculated' (ours) or 'site'
ALTER TABLE recipes ADD COLUMN IF NOT EXISTS site_nutrition JSONB;
ALTER TABLE recipes ADD COLUMN IF NOT EXISTS nutrition_source TEXT NOT NULL DEFAULT 'calculated';

CREATE TABLE IF NOT EXISTS meta (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
