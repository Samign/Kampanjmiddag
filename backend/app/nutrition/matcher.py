"""Finds the food (USDA or built-in) for an ingredient name. A port of FoodDecider's
includes/ingredient_matcher.php; the word lists live in tables.json."""

import re
import unicodedata
from typing import Optional

import psycopg

from . import own_foods
from .calculator import TABLES

_SYNONYMS = [(re.compile(p), words) for p, words in TABLES["ingredient_synonyms"]]
_NOISE = re.compile(TABLES["noise"].removeprefix("/").removesuffix("/u"))
_GENERIC, _AVOID, _BASICS = TABLES["generic_foods"], TABLES["avoid"], TABLES["basics"]
_VAGUE = {"sauce", "sås", "mix", "powder", "pulver", "dressing", "paste", "seasoning", "spread", "crisps", "chips"}
_FORMS = re.compile(r"\b(canned|dried|dry|smoked|frozen|cooked|fresh|ground|raw|roasted|low fat|light|whole grain|wholemeal)\b")
_AND = r"\s+(and|&|or|och|eller)\s+.*$"
_COLUMNS = "id, name_en, energy_kcal, protein_g, carbs_g, fat_g, fiber_g, grams_per_ml, grams_per_piece"


def install_basics(conn: psycopg.Connection) -> None:
    """The staple foods that are always there, whatever has been imported."""
    with conn.transaction(), conn.cursor() as cur:
        cur.executemany(
            """INSERT INTO foods (source, source_id, name_en, energy_kcal, protein_g, carbs_g, fat_g, fiber_g,
                                  grams_per_ml, grams_per_piece)
               VALUES ('basic', %s, %s, %s, %s, %s, %s, %s, %s, %s)
               ON CONFLICT (source, source_id) DO UPDATE SET name_en = EXCLUDED.name_en,
                   energy_kcal = EXCLUDED.energy_kcal, protein_g = EXCLUDED.protein_g, carbs_g = EXCLUDED.carbs_g,
                   fat_g = EXCLUDED.fat_g, fiber_g = EXCLUDED.fiber_g, grams_per_ml = EXCLUDED.grams_per_ml,
                   grams_per_piece = EXCLUDED.grams_per_piece""",
            [(key, name, kcal, protein, carbs, fat, fiber, ml, piece)
             for key, name, kcal, protein, carbs, fat, fiber, _sugar, ml, piece in _BASICS])
        # The app's own table (foods.txt), so recipe_ingredients can point at its rows
        cur.executemany(
            """INSERT INTO foods (source, source_id, name_en, energy_kcal, protein_g, carbs_g, fat_g, fiber_g)
               VALUES ('own', %(key)s, %(name_en)s, %(energy_kcal)s, %(protein_g)s, %(carbs_g)s, %(fat_g)s, %(fiber_g)s)
               ON CONFLICT (source, source_id) DO UPDATE SET name_en = EXCLUDED.name_en,
                   energy_kcal = EXCLUDED.energy_kcal, protein_g = EXCLUDED.protein_g, carbs_g = EXCLUDED.carbs_g,
                   fat_g = EXCLUDED.fat_g, fiber_g = EXCLUDED.fiber_g""", list(own_foods.FOODS.values()))
        cur.execute("DELETE FROM foods WHERE source = 'own' AND source_id <> ALL(%s)", (list(own_foods.FOODS),))


def clean_name(name: str) -> str:
    """"Coarsely grated mature cheddar" -> "cheddar"."""
    s = name.lower()
    s = re.sub(r"\(.*?\)", " ", s)
    s = re.sub(r"[,;].*$", "", s)
    s = re.sub(r"^[\d\s.,/½¼¾⅓⅔x×-]+(g|kg|ml|l|oz|lb)?\b", " ", s)
    s = re.sub(r"\d+([.,]\d+)?\s*(g|kg|ml|cl|dl|l|oz|lb)\b", " ", s)
    s = re.sub(_AND, "", s)
    s = re.sub(r"\b(for|to)\s+(the\s+)?(serve|serving|garnish|decorate|dust|dusting|top|topping).*$", "", s)
    s = re.sub(r"[^\w\s%'-]+|_", " ", s)
    return " ".join(_NOISE.sub(" ", s).split())


def search_words(cleaned: str, original: str) -> tuple[str, bool]:
    """(words to look for, whether our own word list knew the name)."""
    if cleaned in _GENERIC:
        return _GENERIC[cleaned], True
    context = re.sub(_AND, " ", re.sub(r"\(.*?\)", " ", original.lower())) + " " + cleaned
    for pattern, words in _SYNONYMS:
        if pattern.search(context):
            return words, True
    return re.sub(r"\s+(in|with|i|med)\s+.*$", "", cleaned).strip(), False


def is_known(name: str) -> bool:
    """True when a word list covers it, so no translation is needed."""
    return own_foods.find(name) is not None or _in_word_list(name)


def _in_word_list(name: str) -> bool:
    return search_words(clean_name(name), name)[1]


class Matcher:
    """The app's own food table first, then FoodDecider's search in USDA's names (own=False: only that)."""

    def __init__(self, conn: psycopg.Connection, own: bool = True):
        self.conn = conn
        self._ids = {r["source_id"]: r["id"] for r in conn.execute(
            "SELECT source_id, id FROM foods WHERE source = 'own'")} if own else {}
        self._cache: dict[tuple[str, str, str], Optional[dict]] = {}

    def match(self, name: str, english: Optional[str] = None, lang: str = "sv") -> Optional[dict]:
        name = unicodedata.normalize("NFC", name)
        key = (name.lower().strip(), (english or "").lower().strip(), lang)
        if key not in self._cache:
            self._cache[key] = self._own(*key) or self._match(*key[:2])
        return self._cache[key]

    def _own(self, name: str, english: str, lang: str) -> Optional[dict]:
        food = own_foods.find(name, lang) or (own_foods.find(english, "en") if english else None)
        return food | {"id": self._ids[food["key"]]} if food and food["key"] in self._ids else None

    def _match(self, name: str, english: str) -> Optional[dict]:
        # The hand-checked word list beats the model's translation
        known = _in_word_list(name)
        if not known and english and english != name and (hit := self._one(_english_name(english))):
            return hit
        return self._one(name) or (self._one(_english_name(english)) if known and english else None)

    def _one(self, name: str) -> Optional[dict]:
        cleaned = clean_name(name)
        words, synonym = search_words(cleaned, name)
        for option in words.split("|"):
            if hit := self._search(option):
                return hit
        if synonym and cleaned and (hit := self._search(cleaned)):
            return hit
        parts = cleaned.split()
        if len(parts) > 1 and len(parts[-1]) >= 4 and parts[-1] not in _VAGUE:
            return self._search(parts[-1])
        return None

    def _search(self, words: str) -> Optional[dict]:
        words = words.strip()
        if not re.search(r"[^\W\d_]{2,}", words):
            return None
        asked = re.split(r"[\s-]+", words)
        avoid = r"\m(" + "|".join(re.escape(w) for w in _AVOID if w not in asked) + r")\M"
        first = r"\m(" + "|".join(re.escape(w) for w in asked if len(w) > 2) + ")"
        # The plainest food whose name has all the words
        return self.conn.execute(
            f"""SELECT {_COLUMNS} FROM foods
                WHERE source <> 'own' AND to_tsvector('english', name_en) @@ plainto_tsquery('english', %(words)s)
                  AND (energy_kcal IS NOT NULL OR protein_g IS NOT NULL OR carbs_g IS NOT NULL OR fat_g IS NOT NULL)
                ORDER BY (name_en ~ '[A-Z]{{4,}}'),
                         (SELECT count(*) FROM regexp_matches(lower(name_en), %(avoid)s, 'g')),
                         (split_part(lower(name_en), ',', 1) ~ %(first)s) DESC,
                         (source = 'basic'),
                         (energy_kcal IS NULL),
                         array_length(string_to_array(name_en, ','), 1),
                         length(name_en)
                LIMIT 1""",
            {"words": words, "avoid": avoid, "first": first}).fetchone()


def _english_name(english: str) -> str:
    """"white beans, canned" -> "canned white beans": the form matters, and the cleaner drops what follows a comma."""
    head, comma, tail = english.partition(",")
    forms = _FORMS.findall(tail) if comma else []
    return " ".join([*forms, head.strip()]) if forms else english
