import json

import pytest

from app.recipes import parse_minutes, parse_servings, read_page, read_with_llm, recipe_links

URL = "https://recept.se/recept/test"
LD = {"@context": "https://schema.org", "@graph": [{"@type": "Recipe", "name": "Kyckling i ugn", "recipeYield": "4 portioner",
      "totalTime": "PT45M", "image": ["https://img/x.jpg"],
      "recipeIngredient": ["600 g kycklingfilé", "2 dl vispgrädde", "1 gul lök, hackad", "salt"]}]}


def test_structured_data_needs_no_model():
    page = read_page(f'<html><script type="application/ld+json">{json.dumps(LD)}</script></html>', URL)
    r = page.recipe
    assert (r.title, r.parsed_by, r.servings, r.minutes, r.image_url) == (
        "Kyckling i ugn", "jsonld", 4, 45, "https://img/x.jpg")
    assert [(i["ingredient"], i["amount"], i["unit"]) for i in r.ingredients] == [
        ("Kycklingfilé", "600", "g"), ("Vispgrädde", "2", "dl"), ("Gul lök", "1", None), ("Salt", None, None)]


def test_ingredient_list_in_the_html():
    r = read_page("""<html><body><h1>Pannkakor</h1><p>4 portioner</p>
        <section class="ingredients"><h2>Ingredienser</h2><ul><li>2 dl vetemjöl</li><li>4 dl mjölk</li><li>3 ägg</li></ul>
        </section></body></html>""", URL).recipe
    assert (r.parsed_by, r.title, r.servings, len(r.ingredients)) == ("html", "Pannkakor", 4, 3)


def test_a_page_without_a_recipe():
    page = read_page("<html><h1>Vintips</h1><ul><li>Rött</li><li>Vitt</li></ul>"
                     '<script>dataLayer=[{"recipeIngredients":"l\\u00f6k, smör"}]</script></html>', URL)
    assert page.recipe is None and page.names_only == ["lök", "smör"]


async def test_llm_reads_plain_text_but_may_not_invent():
    class FakeLLM:
        async def json(self, prompt, schema):
            return {"servings": "2", "total_time": "20 min", "ingredients": [
                {"ingredient": "Räkor", "amount": "300", "unit": "g"},
                {"ingredient": "Vispgrädde", "amount": "2 dl", "unit": None},
                {"ingredient": "Saffran", "amount": "1", "unit": "g"}]}
    page = read_page("<h1>Räkpasta</h1><p>Du behöver räkor 300 g och vispgrädde 2 dl.</p>", URL)
    r = await read_with_llm(FakeLLM(), page, URL)
    assert [(i["ingredient"], i["amount"], i["unit"]) for i in r.ingredients] == [
        ("Räkor", "300", "g"), ("Vispgrädde", "2", "dl")]
    assert (r.servings, r.minutes) == (2, 20)


@pytest.mark.parametrize("value, minutes", [("PT1H30M", 90), ("1 tim 30 min", 90), ("1,5 timmar", 90), (45, 45), ("", None)])
def test_minutes(value, minutes):
    assert parse_minutes(value) == minutes


def test_servings():
    assert [parse_servings(v) for v in (["4", "4 port"], "4-6 port", "0", None)] == [4, 4, None, None]


def test_links_stay_on_the_site():
    assert recipe_links(["/recept/a", "/recept/a?x=1", "https://recept.se/recept/b/", "/kategori/recept/c",
                         "https://evil.example/recept/d", None]) == ["https://recept.se/recept/a", "https://recept.se/recept/b"]
