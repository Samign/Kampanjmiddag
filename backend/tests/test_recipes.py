import json

import pytest
import respx

from app.recipes import NotAllowed, RecipeSite, parse_minutes, parse_nutrition, parse_servings, read_page, read_with_llm
from app.robots import Robots
from app.sites import SITES, language
from app.stores import base
from app.vocabulary import ENGLISH, FOODS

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
    assert SITES["recept.se"].recipe_links(["/recept/a", "/recept/a?x=1", "https://recept.se/recept/b/", "/kategori/recept/c",
                                            "https://evil.example/recept/d", None]) == ["https://recept.se/recept/a", "https://recept.se/recept/b"]


def test_links_on_the_other_sites():
    """Addresses from the sites' real search pages, 31 December 2026 (BBC Good Food: its usual form)."""
    assert SITES["ica.se"].recipe_links(["https://www.ica.se/recept/flygande-jacob-717569/", "/recept/middag/?q=x", "/recept/"]) == [
        "https://www.ica.se/recept/flygande-jacob-717569/"]
    assert SITES["koket.se"].recipe_links(["/bankad-kycklingfile", "/mat/ingredienser/kyckling/kycklingfile", "/kockar/x",
                                           "/glenn_stromberg/varmratter/kyckling_och_fagel/kycklingfile_caprese", "/"]) == [
        "https://www.koket.se/bankad-kycklingfile",
        "https://www.koket.se/glenn_stromberg/varmratter/kyckling_och_fagel/kycklingfile_caprese"]
    assert SITES["bbcgoodfood.com"].recipe_links(["/recipes/lamb-stew", "/recipes/collection/lamb-recipes", "/howto/x"]) == [
        "https://www.bbcgoodfood.com/recipes/lamb-stew"]


def test_search_words():
    assert SITES["ica.se"].search_url("kycklingfilé") == "https://www.ica.se/recept/?q=kycklingfil%C3%A9"
    assert SITES["bbcgoodfood.com"].search_url("kycklingfilé") == "https://www.bbcgoodfood.com/search?q=chicken%20breast"
    assert SITES["bbcgoodfood.com"].search_url("falukorv") is None
    assert {language("https://www.bbcgoodfood.com/recipes/x"), language("https://www.koket.se/x")} == {"en", "sv"}
    assert not set(ENGLISH) - set(FOODS)


def test_robots():
    robots = Robots("User-agent: GPTBot\nDisallow: /\n\nUser-agent: *\nDisallow: /sok\nDisallow: /recept/*sort=\nAllow: /sok/ok$\nCrawl-delay: 10")
    assert robots.delay == 10
    assert [robots.allows("https://x.se" + p) for p in ("/recept/a", "/sok?q=x", "/recept/a?b&sort=1", "/sok/ok", "/sok/oks")] == [
        True, False, False, True, False]
    assert Robots("").allows("https://x.se/") and not Robots(blocked=True).allows("https://x.se/")


def test_nutrition_from_the_page_must_add_up():
    ica = {"calories": "662 calories", "fatContent": "43 g", "carbohydrateContent": "20 g", "proteinContent": "47 g"}
    assert parse_nutrition(ica)["kcal"] == 662
    recept = {"calories": "87424 calories", "fatContent": "3.7 g", "carbohydrateContent": "12.6 g", "proteinContent": "0.7 g"}
    assert parse_nutrition(recept)["kcal"] == 87.4                      # calories, not kilocalories
    assert parse_nutrition(ica | {"calories": "2770 kJ"})["kcal"] == 662
    assert parse_nutrition(ica | {"calories": "166"}) is None and parse_nutrition({"calories": "500"}) is None


@respx.mock
async def test_articles_are_skipped_without_a_browser():
    respx.get("https://www.koket.se/robots.txt").respond(404)
    respx.get("https://www.koket.se/artikel").respond(text="<h1>Så blir den saftig</h1><ul><li>2 dl mjölk</li><li>3 ägg</li><li>1 dl mjöl</li></ul>")
    respx.get("https://www.koket.se/gryta").respond(text=f'<script type="application/ld+json">{json.dumps(LD)}</script>')
    async with base.client() as http:
        site = RecipeSite(SITES["koket.se"], http, None, None)
        assert await site.recipe("https://www.koket.se/artikel") is None
        assert (await site.recipe("https://www.koket.se/gryta")).title == "Kyckling i ugn"


@respx.mock
async def test_a_site_that_refuses_is_left_alone():
    """ICA answered every page with 403 and was still asked for the next one."""
    respx.get("https://www.ica.se/robots.txt").respond(404)
    page = respx.get(url__startswith="https://www.ica.se/recept/").respond(403)
    async with base.client() as http:
        site = RecipeSite(SITES["ica.se"], http, None, None)
        assert [await site.recipe(f"https://www.ica.se/recept/x-{i}/") for i in range(2)] == [None, None]
        with pytest.raises(NotAllowed):
            await site.recipe("https://www.ica.se/recept/x-2/")
    assert page.calls.last.request.headers["user-agent"].startswith("Kampanjmiddag/")
