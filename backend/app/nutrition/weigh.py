"""What one ingredient line weighs in grams, using the weights in foods.txt and then FoodDecider's tables."""

import re
from typing import Optional

from .calculator import _VOLUME, _WEIGHT, grams

# Unit -> weights to try, in order. A recipe's "paket" is often what the table calls a can or a box.
_TRY = {"can": ("can", "jar", "pack"), "pack": ("pack", "box", "can", "bunch"), "box": ("box", "pack"),
        "jar": ("jar", "can", "pack"), "pot": ("pot", "bunch", "pack"), "bunch": ("bunch", "pot", "pack"),
        "net": ("net", "pack"), "tube": ("tube", "can"), "bottle": ("bottle",), "stalk": ("stalk", "st"),
        "stick": ("stick", "st"), "sprig": ("sprig",), "cube": ("cube", "st"), "leaf": ("blad",), "bit": ("bit", "st"),
        "fillet": ("st",), "head": ("head", "st"), "clove": ("clove", "st"), "slice": ("slice",), "cm": ("cm",),
        "portion": ("portion",), "dollop": ("dollop",), "": ("st",), "piece": ("st",)}
_ML = {"dollop": 15, "splash": 15, "handful": 100, "glass": 150, "pinch": 0.4, "sprig": 5, "slice": 20}
_CONTAINER = re.compile(r"\b(?:burk|burkar|förp|förpackning|tetra|can|cans|tin|tins|carton)\b", re.I)
_DEEP_FRY = re.compile(r"friter|deep[- ]?fry", re.I)
_SMALL, _LARGE = re.compile(r"\b(?:liten|litet|små|small)\b", re.I), re.compile(r"\b(?:stor|stort|stora|large|big)\b", re.I)
FRYING_FAT_G = 15                        # "smör till stekning": about a tablespoon


def weigh(item: dict, food: Optional[dict]) -> Optional[float]:
    """item: ingredient, amount (number or None), unit, raw."""
    name, unit, raw = item["ingredient"], (item.get("unit") or "").lower(), item.get("raw") or ""
    amount = float(item["amount"]) if item.get("amount") not in (None, "") else None
    weights = (food or {}).get("weights")
    if weights is None:
        return grams(name, amount, unit, food)
    if amount is None:
        if weights.get("seasoning"):
            return 0.0
        return FRYING_FAT_G if food["fat_g"] >= 80 else None

    if unit in _WEIGHT:
        weight = amount * _WEIGHT[unit]
        if "drained" in weights and _CONTAINER.search(raw) and "avrunn" not in raw.lower():
            weight *= weights["drained"]
    elif unit in _VOLUME:
        weight = amount * _VOLUME[unit] * weights["ml"] if "ml" in weights else grams(name, amount, unit)
    else:
        each = next((weights[k] for k in _TRY.get(unit, ()) if k in weights), None)
        if each is None and unit in _ML and "ml" in weights:
            each = _ML[unit] * weights["ml"]
        if each is None:
            return grams(name, amount, unit)
        if unit in ("", "piece", "head", "bunch", "pack") and food["key"] != "ägg":      # "2 large eggs" are normal eggs
            each *= 0.7 if _SMALL.search(raw) else 1.3 if _LARGE.search(raw) else 1
        weight = amount * each
    if food["fat_g"] >= 99 and _DEEP_FRY.search(raw):
        weight *= 0.1                    # most of it stays in the pan
    return weight
