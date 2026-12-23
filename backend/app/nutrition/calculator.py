"""Grams and nutrition per serving. A port of FoodDecider's includes/nutrition.php: same tables, same
rules, so both apps give the same numbers for the same recipe (tests/test_nutrition_parity.py)."""

import json
import re
from collections.abc import Iterable
from pathlib import Path
from typing import Optional

TABLES = json.loads(Path(__file__).with_name("tables.json").read_text(encoding="utf-8"))


def _compile(pairs: list) -> list[tuple[re.Pattern, float]]:
    # \m and \M are Postgres' word start and end
    return [(re.compile(p.replace(r"\m", r"\b").replace(r"\M", r"\b"), re.I), v) for p, v in pairs]


_DENSITY = _compile(TABLES["fallback_density"])
_PIECE = _compile(TABLES["fallback_piece"])
_PACK = _compile(TABLES["pack_grams"])
_PORTION = _compile(TABLES["portion_grams"])
_HEAD = _compile(TABLES["head_grams"])
_FIXED = TABLES["unit_grams"]
_WEIGHT = {"g": 1, "kg": 1000, "mg": 0.001, "oz": 28.35, "lb": 453.6}
_VOLUME = {"ml": 1, "cl": 10, "dl": 100, "l": 1000, "krm": 1, "tsp": 5, "tbsp": 15, "cup": 240,
           "fl_oz": 29.57, "pint": 568}
RELIABLE_WEIGHT = 0.85
NUTRIENTS = ("kcal", "protein_g", "carbs_g", "fat_g", "fiber_g")


def _first(table, text: str) -> Optional[float]:
    return next((value for pattern, value in table if pattern.search(text)), None)


def grams(name: str, amount: Optional[float], unit: Optional[str], food: Optional[dict] = None) -> Optional[float]:
    """Weight of one ingredient line, or None when it can't be known (better left out than guessed)."""
    if amount is None:
        return None
    food = food or {}
    unit = (unit or "").lower()
    text = f"{name} {food.get('name_en') or ''}"
    if unit in _WEIGHT:
        each = _WEIGHT[unit]
    elif unit in _VOLUME:
        density = food.get("grams_per_ml") or _first(_DENSITY, text)
        each = _VOLUME[unit] * density if density else None
    elif unit in _FIXED:
        each = _FIXED[unit]
    elif unit == "head":
        each = _first(_HEAD, text) or 400
    elif unit == "pack":
        each = _first(_PACK, text)
    elif unit == "portion":
        each = _first(_PORTION, text)
    else:                                       # pieces, cloves, slices, no unit
        each = food.get("grams_per_piece") or _first(_PIECE, text)
    return amount * each if each is not None else None


def kcal_per_100g(food: dict) -> Optional[float]:
    if food.get("energy_kcal") is not None:
        return food["energy_kcal"]
    protein, carbs, fat = (food.get(k) for k in ("protein_g", "carbs_g", "fat_g"))
    if protein is None and carbs is None and fat is None:
        return None
    return 4 * (protein or 0) + 4 * (carbs or 0) + 9 * (fat or 0)


def per_serving(items: Iterable[tuple[Optional[float], Optional[dict]]], servings: Optional[int]) -> dict:
    """items: (grams, food) per ingredient. The numbers are a lower bound when counted < total, and None
    when the page doesn't say how many it serves: the whole pot is not one portion."""
    totals = dict.fromkeys(NUTRIENTS, 0.0)
    counted = total = 0
    weighed = weighed_counted = 0.0
    for weight, food in items:
        total += 1
        weighed += weight or 0
        kcal = kcal_per_100g(food) if food else None
        if weight is None or kcal is None:
            continue
        counted += 1
        weighed_counted += weight
        values = {"kcal": kcal, **{k: food.get(k) or 0 for k in NUTRIENTS[1:]}}
        for key in NUTRIENTS:
            totals[key] += weight * values[key] / 100
    known = bool(counted and servings)
    return {**{k: round(v / servings, 1) if known else None for k, v in totals.items()},
            "counted": counted, "total": total,
            # Half the ingredients AND most of the weight: a lamb stew without the lamb is not "115 kcal"
            "reliable": known and counted * 2 >= total and weighed_counted >= RELIABLE_WEIGHT * weighed}
