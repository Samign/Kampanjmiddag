"""The fallback behind the app's own food table (test_own_foods.py): its numbers must equal FoodDecider's. tests/data/nutrition_golden.json holds what its PHP
(includes/nutrition.php + ingredient_matcher.php) answered for the same ingredients and foods."""

import json
from pathlib import Path

import pytest

from app.nutrition.calculator import grams, per_serving
from app.nutrition.matcher import Matcher

GOLDEN = json.loads((Path(__file__).parent / "data/nutrition_golden.json").read_text(encoding="utf-8"))


def test_same_food_grams_and_totals_as_fooddecider(conn):
    matcher, items = Matcher(conn, own=False), []
    for case in GOLDEN["ingredients"]:
        food = matcher.match(case["name"], case["en"])
        weight = grams(case["name"], case["amount"], case["unit"], food)
        assert (food["name_en"] if food else None) == case["food"], case
        assert weight == (None if case["grams"] is None else pytest.approx(case["grams"], abs=0.02)), case
        items.append((weight, food))
    got, want = per_serving(items, GOLDEN["servings"]), GOLDEN["per_serving"]
    assert (got["counted"], got["total"]) == (want["matched"], want["total"])
    assert got["kcal"] == pytest.approx(want["kcal"], abs=0.6)
    for ours, theirs in (("protein_g", "protein"), ("carbs_g", "carbs"), ("fat_g", "fat"), ("fiber_g", "fiber")):
        assert got[ours] == pytest.approx(want[theirs], abs=0.11)


def test_corrections_to_fooddeciders_matcher(conn):
    """Two foods it gets wrong: salt was counted as salted butter, chickpeas as green peas."""
    matcher = Matcher(conn, own=False)
    assert matcher.match("Salt")["name_en"] == "Salt, table"
    for name in ("Kikärtor", "kikärter"):
        assert matcher.match(name)["name_en"].startswith("Chickpeas")
    assert matcher.match("Gröna ärtor")["name_en"].startswith("Peas")


def test_not_reliable_when_the_main_ingredient_is_unknown():
    onion = {"energy_kcal": 40}
    assert not per_serving([(1000, None), (100, onion), (100, onion)], 4)["reliable"]
    assert per_serving([(5, None), (100, onion), (100, onion)], 4)["reliable"]


def test_no_per_serving_numbers_without_servings():
    food = {"energy_kcal": 100}
    assert per_serving([(200, food)], None)["kcal"] is None
    assert per_serving([(200, food)], 2)["kcal"] == 100
