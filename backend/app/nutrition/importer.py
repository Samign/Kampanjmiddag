"""Imports USDA FoodData Central (JSON), for better nutrition coverage than the built-in basics.

    python -m app.nutrition.importer /data/FoodData_Central_sr_legacy_food_json_2018-04.json

Download "SR Legacy" (and optionally "Foundation Foods") from https://fdc.nal.usda.gov/download-datasets
The same files FoodDecider uses. Recipes already in the database are recalculated afterwards.
"""

import json
import sys
from pathlib import Path

from ..db import connect, migrate
from .matcher import install_basics

_NUTRIENTS = {1008: "kcal", 2048: "atwater_specific", 2047: "atwater_general", 1062: "kj",
              1003: "protein", 1005: "carbs", 1004: "fat", 1079: "fiber"}
_ML = {"cup": 240.0, "tablespoon": 14.79, "teaspoon": 4.92, "fl oz": 29.57, "fluid ounce": 29.57,
       "milliliter": 1.0, "liter": 1000.0}
_PIECES = {"medium", "large", "small", "extra large", "whole", "piece"}


def row(food: dict) -> tuple | None:
    n = {}
    for item in food.get("foodNutrients") or []:
        name = _NUTRIENTS.get((item.get("nutrient") or {}).get("id"))
        if name and item.get("amount") is not None:
            n.setdefault(name, float(item["amount"]))
    if not food.get("fdcId") or not food.get("description") or not n.keys() & {"protein", "carbs", "fat"}:
        return None
    kcal = next((n[k] for k in ("kcal", "atwater_specific", "atwater_general") if n.get(k)), None)
    if kcal is None:
        kcal = (n["kj"] / 4.184 if n.get("kj") else
                4 * n.get("protein", 0) + 4 * n.get("carbs", 0) + 9 * n.get("fat", 0))
    ml = piece = None
    for portion in food.get("foodPortions") or []:
        amount, weight = float(portion.get("amount") or 0), float(portion.get("gramWeight") or 0)
        if amount <= 0 or weight <= 0:
            continue
        unit = str((portion.get("measureUnit") or {}).get("name") or "").lower()
        modifier = str(portion.get("modifier") or "").lower()
        if ml is None and unit in _ML:
            ml = round(weight / (amount * _ML[unit]), 4)
        if modifier == "medium" or (piece is None and modifier in _PIECES):
            piece = round(weight / amount, 2)
    return (str(food["fdcId"]), food["description"], round(kcal, 2), n.get("protein"), n.get("carbs"),
            n.get("fat"), n.get("fiber"), ml, piece)


def main(paths: list[str]) -> None:
    if not paths:
        sys.exit(__doc__)
    from ..recipes import recalculate
    with connect(autocommit=True) as conn:
        migrate(conn)
        install_basics(conn)
        for path in paths:
            data = json.loads(Path(path).read_text(encoding="utf-8"))
            foods = data.get("SRLegacyFoods") or data.get("FoundationFoods")
            if not foods:
                sys.exit(f"{path}: not a USDA SR Legacy or Foundation Foods file")
            rows = [r for r in map(row, foods) if r]
            with conn.transaction(), conn.cursor() as cur:
                cur.executemany(
                    """INSERT INTO foods (source, source_id, name_en, energy_kcal, protein_g, carbs_g, fat_g, fiber_g,
                                          grams_per_ml, grams_per_piece)
                       VALUES ('usda', %s, %s, %s, %s, %s, %s, %s, %s, %s)
                       ON CONFLICT (source, source_id) DO UPDATE SET name_en = EXCLUDED.name_en,
                           energy_kcal = EXCLUDED.energy_kcal, protein_g = EXCLUDED.protein_g,
                           carbs_g = EXCLUDED.carbs_g, fat_g = EXCLUDED.fat_g, fiber_g = EXCLUDED.fiber_g,
                           grams_per_ml = EXCLUDED.grams_per_ml, grams_per_piece = EXCLUDED.grams_per_piece""", rows)
            print(f"{path}: {len(rows)} foods")
        print(f"Recalculated {recalculate(conn)} recipes")


if __name__ == "__main__":
    main(sys.argv[1:])
