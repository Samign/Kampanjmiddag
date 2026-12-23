import pytest

from app.offers import Offer
from app.products import classify, is_cooking_category, settle, supported


def offer(name, category=None, id="1"):
    return Offer("ica", id, name, price=10, url="", category=category)


class FakeLLM:
    model = "test"

    def __init__(self, answers=None, up=True):
        self.answers, self.up, self.prompts = answers or {}, up, []

    async def available(self):
        return self.up

    async def json(self, prompt, schema, max_tokens=0):
        self.prompts.append(prompt)
        if isinstance(self.answers, Exception):
            raise self.answers
        return [{"id": i, "ingredient": a, "group": g} for i, (a, g) in self.answers.items()]


@pytest.mark.parametrize("category, cooking", [
    ("kott-chark-och-fagel/kott", True), ("skafferi/pasta", True), ("brod-och-kakor/tortilla", True), (None, True),
    ("hem-och-stad/disk", False), ("glass-godis-och-snacks/chips", False), ("dryck/kaffe", False),
    ("halsa-och-skonhet/tandvard", False), ("djurmat-tillbehor/katt", False), ("fardigmat/pizza", False),
])
def test_categories(category, cooking):
    assert is_cooking_category(category) is cooking


def test_an_answer_without_support_in_the_name_is_refused():
    assert supported("kycklinglårfilé", "Kycklinglårfilé mörad 700g")
    assert supported("plommontomater", "Babyplommontomater 500g")
    assert not supported("olivolja", "Zeta Classico 500ml")
    assert settle(offer("Rödlök 1kg ICA"), "vitlök", "vegetable").ingredient == "rödlök"      # the word list wins


def test_not_an_ingredient():
    assert settle(offer("Kyckling Tikka Masala 400g Felix"), None, "none") is None
    # On the raw meat shelf the word list is trusted over a "no" from the model
    assert settle(offer("Lammgrytbitar Fryst", "kott-chark-och-fagel/kott"), None, "none").ingredient == "lammgrytbitar"


def test_foods_outside_the_word_list_still_match_recipes():
    from app.products import ingredient_key
    food = settle(offer("Romanesco Klass 1"), "romanesco", "vegetable")
    assert (food.ingredient, food.group, food.keys) == ("romanesco", "vegetable", (ingredient_key("Romanesco"),))


async def test_every_name_is_asked_about_once(conn):
    offers = [offer("Kycklinglårfilé mörad 700g", id="a"), offer("Mystisk röra 200g", id="b"),
              offer("Toalettpapper 6-p", "hushall/papper", id="c")]
    llm = FakeLLM({1: ("kycklinglårfilé", "protein"), 2: (None, "none")})
    foods = await classify(conn, llm, offers)
    assert foods["a"].keys == ("kycklinglårfilé", "kycklinglår") and foods["b"] is None and foods["c"] is None
    assert len(llm.prompts) == 1 and "Toalettpapper" not in llm.prompts[0]
    assert await classify(conn, llm, offers) == foods and len(llm.prompts) == 1


@pytest.mark.parametrize("llm", [FakeLLM(up=False), FakeLLM(TimeoutError())])
async def test_works_without_the_llm_and_does_not_remember_that(conn, llm):
    foods = await classify(conn, llm, [offer("Nötfärs 12% 500g", id="a"), offer("Läsk Cola Zero 2l", id="b")])
    assert foods["a"].keys == ("nötfärs", "köttfärs") and foods["b"] is None
    assert conn.execute("SELECT count(*) AS n FROM product_parses").fetchone()["n"] == 0
