"""Finishes what the shared ingredient parser (app/parsing, the same file as FoodDecider's) leaves of an ingredient
line: Swedish measures it doesn't know ("3 hg", "1 kruka", "2 matskedar"), "ca 600 g", and weights in brackets.

refine() can be run again on a line it has already done, so saved recipes can be updated too."""

import re

from .nutrition.own_foods import find
from .parsing.ingredient_parser import format_amount, parse_ingredient_line

# First word of what the parser took for the name -> (unit, factor)
_UNITS = {word: (unit, factor) for unit, factor, words in (
    ("g", 100, "hg hekto"), ("tbsp", 1, "matsked matskedar mks"), ("tsp", 1, "tesked teskedar"),
    ("dl", 1, "deciliter"), ("cl", 1, "centiliter"), ("dl", 2.5, "kopp koppar"),
    ("pot", 1, "kruka krukor pot pots"), ("box", 1, "ask askar box punnet punnets tråg"),
    ("pack", 1, "pkt pkt. paket pack bag bags pouch pouches sachet sachets block ball påse påsar kartong rulle"),
    ("can", 1, "burk burkar konservburk"), ("jar", 1, "jar jars"), ("glass", 1, "glas"),
    ("tube", 1, "tub tuber tube"), ("bottle", 1, "flaska flaskor bottle"), ("net", 1, "nät"),
    ("cube", 1, "tärning tärningar"), ("stalk", 1, "stjälk stjälkar stång stänger stalk stalks spear spears"),
    ("leaf", 1, "blad leaf leaves"), ("bunch", 1, "knippa knippor bunt buntar bunch"), ("head", 1, "huvud huvuden"),
    ("bit", 1, "bit bitar piece pieces"), ("cm", 1, "cm"), ("dollop", 1, "klick klickar knob dollop"),
    ("splash", 1, "skvätt splash dash drizzle ringla"), ("handful", 1, "näve nävar handfull handful handfuls"),
    ("slice", 1, "rasher rashers"), ("pinch", 1, "nypa nypor pinch"), ("portion", 1, "portion portioner")) for word in words.split()}
_CONTAINERS = {"pot", "box", "pack", "can", "jar", "tube", "bottle", "net", "glass"}
_ABOUT = re.compile(r"^(?:ca\.?|cirka|c:a|ungefär|omkring|runt|drygt|knappt|minst|ev\.?|eventuellt|about|approx\.?|around|roughly)\s+", re.I)
_SIZE = r"(?:(?:small|medium|large|big|good|generous|liten|litet|stor|stort|små|stora|rejäl|rejält)\s+)?"
_BRACKET = re.compile(r"(?P<each>\b[àáa]\b\s*)?(?:ca\.?|cirka|about|approx\.?|totalt)?\s*(?P<n>\d+(?:[.,]\d+)?)\s*(?P<u>g|kg|hg)\b(?P<each2>\s*(?:each|styck|/st|per st))?", re.I)
_JUICE = re.compile(
    r"^(?:(?:finrivet|rivet|finely|grated|fint|freshly|squeezed|pressad)\s+)*(?P<what>saft\w*|juice|skal\w*|zest)"
    r"(?:\s*(?:och|and|&|\+)\s*(?:finrivet\s+|rivet\s+|grated\s+)?(?P<too>saft\w*|juice|skal\w*|zest))?\s*(?:av|från|of|from)?\s+"
    r"(?P<n>\d+(?:[.,/]\d+)?|½|¼|en halv|half an?|en|ett|an?)\s+(?:stor\s+|large\s+)?(?:ekologisk\s+|unwaxed\s+)?(?P<fruit>[^\W\d_]+)", re.I)
_COUNT = {"½": "0.5", "1/2": "0.5", "¼": "0.25", "1/4": "0.25", "en halv": "0.5", "half a": "0.5", "half an": "0.5"}
_FRUIT = {"citron": "Citron", "lemon": "Lemon", "lime": "Lime", "apelsin": "Apelsin", "orange": "Orange"}


def _capital(text: str) -> str:
    return text[:1].upper() + text[1:]


def refine(item: dict) -> dict:
    item = dict(item)
    raw = item.get("raw") or item["ingredient"]
    name = item["ingredient"].strip()

    if item.get("amount") in (None, "") and re.match(r"[\d½¼¾⅓⅔]", rest := _ABOUT.sub("", name)):
        # "ca 600 g laxfilé": the parser wants the number first
        tail = _ABOUT.sub("", raw.strip())
        if (again := parse_ingredient_line(tail)) and again["amount"]:
            item |= {k: again[k] for k in ("amount", "unit", "ingredient", "notes")}
            name = item["ingredient"]
        else:
            name = rest
    elif item.get("amount") in (None, ""):
        name = re.sub(r"^ev(?:\.|entuellt)\s*", "", name, flags=re.I) or name
        if m := _JUICE.match(raw.strip()):                           # "rivet skal och saft av 1 citron"
            fruit = next((v for k, v in _FRUIT.items() if m["fruit"].lower().startswith(k)), None)
            if fruit:
                count = _COUNT.get(m["n"].lower(), "1" if m["n"].isalpha() else m["n"].replace(",", "."))
                english = fruit in ("Lemon", "Orange") or m["what"].lower() in ("juice", "zest")
                both = m["what"][0].lower() in "sj" and not re.match(r"skal|zest", m["what"], re.I) or m["too"]
                kind = ("juice " if both else "zest ") if english else ("saft" if both else "skal")
                name = f"{kind}{fruit.lower()}" if english else f"{fruit}{kind}"
                item |= {"amount": count, "unit": None}

    # "Hg köttfärs", "Kruka basilika", "Small bunch parsley"
    if m := re.match(rf"{_SIZE}(?P<w>[^\W\d_]+\.?)\s+(?:of\s+|av\s+|med\s+)?(?P<rest>\S.*)$", name, re.I):
        unit, factor = _UNITS.get(m["w"].lower(), (None, 1))
        counted = item.get("amount") not in (None, "")
        if unit and not item.get("unit") and not (unit == "cube" and "buljong" not in m["rest"].lower()):
            if counted or unit not in ("bit", "cm", "slice", "leaf"):
                amount = float(item["amount"]) if counted else 1
                item |= {"amount": format_amount(amount * factor), "unit": unit}
                name = m["rest"]
        elif unit in _CONTAINERS and item.get("unit") in ("g", "kg", "ml", "cl", "dl", "l"):
            name = m["rest"]                                         # "0,5 g Pkt saffran": the weight is known
    item["ingredient"] = _capital(name)

    # "1 pkt halloumi (200 g)", "4 laxfiléer (ca 500 g)", "4 laxfiléer (125 g)"
    if item.get("amount") not in (None, "") and item.get("unit") not in ("g", "kg", "mg", "oz", "lb", "ml", "cl", "dl", "l", "tbsp", "tsp", "krm", "cup"):
        if (m := _BRACKET.search(item.get("notes") or "")) and (m["each"] or m["n"]):
            grams = float(m["n"].replace(",", ".")) * {"g": 1, "hg": 100, "kg": 1000}[m["u"].lower()]
            count = float(item["amount"])
            each = bool(m["each"] or m["each2"]) or item.get("unit") in _CONTAINERS
            if not each and count > 1:                               # total or each? Whichever is closer to normal
                usual = ((find(name) or find(name, "en") or {}).get("weights") or {}).get("st")
                each = bool(usual) and abs(grams - usual) < abs(grams / count - usual)
            item |= {"amount": format_amount(grams * count if each else grams), "unit": "g"}
    return item
