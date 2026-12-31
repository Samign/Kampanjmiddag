"""The app's own food table and what an ingredient line weighs."""

import pytest

from app.ingredients import refine
from app.nutrition.own_foods import FOODS, find
from app.nutrition.weigh import weigh
from app.parsing.ingredient_parser import parse_ingredient_line
from app.vocabulary import food_key_en


def read(line, lang="sv"):
    item = refine(parse_ingredient_line(line))
    food = find(item["ingredient"], lang)
    grams = weigh(item, food)
    return food and food["key"], None if grams is None else round(grams)


@pytest.mark.parametrize("line, food, grams", [
    # Real lines from koket.se and ica.se
    ("1 kruka dill", "dill", 20), ("10 cm färsk pepparrot, skalad", "pepparrot", 100), ("smör, till stekning", "smör", 15),
    ("1/2 purjolök (1/2 purjolök motsvarar ca 150 g)", "purjolök", 150), ("1 pkt saffran (à 0,5 g)", "curry", 0),
    ("4 kycklingfiléer (à ca 150 g)", "kycklingfilé", 600), ("4 port ris eller couscous", "ris", 300),
    ("1 krm peppar", "peppar", 0), ("2 1/2 dl matlagningsgrädde", "matlagningsgrädde", 250),
    # Measures the shared parser doesn't know
    ("3 hg köttfärs", "nötfärs", 300), ("ca 600 g laxfilé", "lax", 600), ("2 matskedar olja", "olivolja", 28),
    ("1 ask körsbärstomater (à 250 g)", "körsbärstomater", 250), ("2 stjälkar selleri", "selleri", 100),
    ("1 pkt halloumi (200 g)", "halloumi", 200), ("rivet skal och saft av 1 citron", "citronsaft", 40),
    # Total or each?
    ("4 laxfiléer (ca 500 g)", "lax", 500), ("4 laxfiléer (125 g)", "lax", 500),
    # Cans: what is in them, not the 400 g every can used to weigh
    ("2 burkar tonfisk", "tonfisk", 260), ("1 burk kikärter (à 400 g)", "kikärter", 240), ("400 g kikärter", "kikärter", 400),
    # Used to be matched to something else
    ("1 paprika", "paprika", 150), ("150 g fetaost", "fetaost", 150), ("2 grönsaksbuljongtärningar", "buljongtärning", 20),
    # Nothing to weigh, or most of it isn't eaten
    ("Salt och peppar", "salt", 0), ("1 l olja till fritering", "olivolja", 92),
    ("kokt potatis", "potatis", None), ("vaniljsås", None, None),
])
def test_swedish(line, food, grams):
    assert read(line) == (food, grams)


@pytest.mark.parametrize("line, food, grams, key", [
    ("2 skinless chicken breasts", "kycklingfilé", 300, "kycklingfilé"),
    ("400g can chickpeas, drained and rinsed", "kikärter", 240, "kikärter"),
    ("small pack coriander, chopped", "koriander", 14, "koriander"), ("zest and juice 1 lime", "limesaft", 30, "lime"),
    ("2 bay leaves", "torkad timjan", 1, None), ("1 chicken stock cube", "buljongtärning", 10, None),
    ("2 tbsp tomato purée", "tomatpuré", 33, "tomatpuré"), ("8 rashers smoked streaky bacon", "bacon", 112, "bacon"),
    ("2 large eggs", "ägg", 110, "ägg"), ("300ml tomato soup", None, 309, None), ("1 tsp chilli flakes", "paprikapulver", 2, None),
])
def test_english(line, food, grams, key):
    assert read(line, "en") == (food, grams)
    assert food_key_en(refine(parse_ingredient_line(line))["ingredient"]) == key


def test_refining_twice_changes_nothing():
    for line in ("3 hg köttfärs", "1 kruka dill", "4 laxfiléer (125 g)", "ca 600 g laxfilé"):
        once = refine(parse_ingredient_line(line))
        assert refine(once) == once


def test_the_numbers_in_the_table_add_up():
    """Typing errors: kcal must follow from protein, carbs and fat. Alcohol, acid and fibre-rich powders don't."""
    odd = {"vinäger", "balsamvinäger", "vitt vin", "rödvin", "sherry", "konjak", "öl", "bakpulver", "kakao", "tacokrydda"}
    for key, f in FOODS.items():
        expected = 4 * f["protein_g"] + 4 * (f["carbs_g"] - f["fiber_g"]) + 2 * f["fiber_g"] + 9 * f["fat_g"]
        assert key in odd or abs(expected - f["energy_kcal"]) <= max(13, 0.16 * f["energy_kcal"]), key
    names = [n for n in (line.split(";")[0] for line in open("app/nutrition/foods.txt", encoding="utf-8")
                         if ";" in line and not line.startswith("#")) for n in map(str.strip, n.split(","))]
    assert not {n for n in names if names.count(n) > 1}
