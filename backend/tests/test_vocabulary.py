import pytest

from app.vocabulary import FOODS, food_key, with_parents


@pytest.mark.parametrize("text, key", [
    # Real product names from the four shops
    ("Kycklinglårfilé mörad 700g Kronfågel", "kycklinglårfilé"),
    ("Babyplommontomater 500g", "körsbärstomater"),
    ("Potatis Fast Klass 1", "potatis"),
    ("Rödlök 1kg ICA", "rödlök"),
    ("Ärtor Fryst 600g ICA", "ärtor"),
    ("Lax Färsk Kallrökt 150g", "kallrökt lax"),
    ("Räkor handskalade i lake 280g ICA", "räkor"),
    ("Färsk vispgrädde 40% 5dl Arla", "vispgrädde"),
    ("Västerbottensost riven 32% 150g", "västerbottensost"),
    ("Creamy Blue Blåmögelost 42% 150g Castello", "ädelost"),
    ("Präst ost mellan 31% ca 720g Arla", "ost"),
    ("Julrevben Färska Tjocka ca 1,25kg ICA", "revbensspjäll"),
    ("Karréspjäll Sverige", "fläskkarré"),
    ("Lammgrytbitar Fryst Nya Zeeland", "lammgrytbitar"),
    ("Vildsvinsfärs Färsk Sverige", "viltfärs"),
    ("Högrevsfärs 13% Sverige", "nötfärs"),
    ("Stjärnägg Ägg 15p Frigående inomhus", "ägg"),
    ("Smör Normalsaltat 500g Arla", "smör"),
    ("Crunchy Jordnötssmör", "jordnötssmör"),
    ("Ädel Grädd 36%", "ädelost"),
    # Not ingredients, though they contain food words
    ("Mellanrost Classic Bryggkaffe", None),
    ("Chips Sourcream & Onion 275g Estrella", None),
    ("Snackost Original 6st Mini Babybel", None),
    ("Rödbetssallad 400g Rydbergs", None),
    ("Vaniljyoghurt Mild 2% 1000g Arla", None),
    ("Risgröt", None),
    ("Toalettpapper 6-p", None),
    ("Original Maskindiskmedel", None),
    ("Kalkonpålägg", None),
    # How recipes write the same foods
    ("kycklingfiléer", "kycklingfilé"),
    ("klyftor vitlök", "vitlök"),
    ("vitlöksklyftor", "vitlök"),
    ("morötter", "morötter"),
    ("Gula lökar", "lök"),
    ("krossade tomater", "krossade tomater"),
    ("körsbärstomater", "körsbärstomater"),
    ("créme fraiche", "crème fraiche"),
    ("champinjoner", "champinjoner"),
    ("tomatpuré", "tomatpuré"),
    ("paprikapulver", "paprikapulver"),
    ("salt och peppar", None),
    ("vatten", None),
])
def test_food_key(text, key):
    assert food_key(text) == key


def test_a_specific_product_fits_a_general_recipe_but_not_the_reverse():
    assert with_parents("nötfärs") == ["nötfärs", "köttfärs"]
    assert "lammfärs" not in with_parents("köttfärs")


def test_every_parent_exists_and_every_key_finds_itself():
    for key, food in FOODS.items():
        assert food.parent is None or food.parent in FOODS, key
        assert food_key(key) == key
