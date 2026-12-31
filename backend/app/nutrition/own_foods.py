"""The app's own food table (foods.txt), looked up by Swedish or English ingredient name.

It goes before FoodDecider's matcher: that one searches USDA's American food names as text, which finds nothing
for much Swedish food without the USDA import, and sometimes the wrong thing (paprika the spice for paprika the
vegetable, cheddar for feta).
"""

import re
from functools import lru_cache
from pathlib import Path
from typing import Optional

from ..vocabulary import tokens, tokens_en, word_matches

_AND = re.compile(r"\s+(?:och|samt|and|&|\+)\s+.*$")
_OR = re.compile(r"\s+(?:eller|or|alt\.?|alternativt)\s+|\s*/\s*")
# English compounds are separate words, so "tomato soup" holds "tomato". These make it another food, unless the
# name in the table has the word too ("tomato sauce").
_OTHER_FOOD_EN = {"soup", "sauce", "powder", "juice", "oil", "stock", "vinegar", "paste", "seed", "crisp", "cake",
                  "biscuit", "pie", "gravy", "extract", "jelly", "chutney", "butter", "milk", "cream", "bread",
                  "flour", "salad", "cube"}


def _load() -> tuple[dict[str, dict], dict[str, list]]:
    foods: dict[str, dict] = {}
    names: dict[str, list] = {"sv": [], "en": []}
    for line in Path(__file__).with_name("foods.txt").read_text(encoding="utf-8").splitlines():
        if not line.strip() or line.startswith("#"):
            continue
        swedish, english, source, numbers, weights = (part.strip() for part in line.split(";"))
        kcal, protein, carbs, fat, fiber = map(float, numbers.split())
        key = swedish.split(",")[0].strip()
        foods[key] = {
            "key": key, "name_en": english.split(",")[0].strip() or key, "source": source,
            "energy_kcal": kcal, "protein_g": protein, "carbs_g": carbs, "fat_g": fat, "fiber_g": fiber,
            "weights": {k: float(v) for k, v in (w.split("=") for w in weights.split())}}
        for lang, listed, split in (("sv", swedish, tokens), ("en", english, tokens_en)):
            names[lang] += [(tuple(words), key) for name in listed.split(",") if (words := split(name))]
    for listed in names.values():                            # the most specific name first
        listed.sort(key=lambda n: (-sum(map(len, n[0])), -len(n[0])))
    return foods, names


FOODS, _NAMES = _load()


def _match(text: str, lang: str) -> Optional[str]:
    words = tokens(text) if lang == "sv" else tokens_en(text)
    best, best_rank = None, (0, 0)
    for name, key in _NAMES[lang]:
        length = sum(map(len, name))
        if length < best_rank[0]:
            break
        at = [next((i for i, w in enumerate(words) if (word_matches(w, n) if lang == "sv" else w == n)), None) for n in name]
        if None in at or (lang == "en" and (set(words) & _OTHER_FOOD_EN) - set(name)):
            continue
        rank = (length, max(at) + 1)                         # equally long: the last word is what the thing is
        if rank > best_rank:
            best, best_rank = key, rank
    return best


@lru_cache(maxsize=20_000)
def find(name: str, lang: str = "sv") -> Optional[dict]:
    """The food for an ingredient name, or None."""
    text = re.sub(r"\(.*?\)|\(.*$", " ", name.lower())
    head = re.sub(r"[,;].*$", "", text)
    for option in _OR.split(head):                           # "Oatly iMat eller vispgrädde": the first one we know
        for candidate in (_AND.sub("", option), option):
            if key := _match(candidate, lang):
                return FOODS[key]
    return None
