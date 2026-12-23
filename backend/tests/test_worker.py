from datetime import datetime

from app.nutrition.importer import row
from app.worker import next_run


def test_next_run():
    assert next_run(datetime(2026, 12, 23, 4, 0), "05:30") == datetime(2026, 12, 23, 5, 30)
    assert next_run(datetime(2026, 12, 31, 5, 30), "05:30") == datetime(2027, 1, 1, 5, 30)


def test_usda_row_without_kcal():
    food = {"fdcId": 1, "description": "Butter", "foodNutrients": [
        {"nutrient": {"id": 1004}, "amount": 81}, {"nutrient": {"id": 1003}, "amount": 1}],
        "foodPortions": [{"amount": 1, "gramWeight": 227, "measureUnit": {"name": "cup"}}]}
    assert row(food)[2] == 733 and row(food)[7] == 0.9458
    assert row({"fdcId": 2, "description": "x", "foodNutrients": []}) is None
