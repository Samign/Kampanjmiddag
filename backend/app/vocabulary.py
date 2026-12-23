"""The Swedish food words the app knows, and how a shop's product and a recipe's ingredient meet.

`food_key("Högrevsfärs 13% Sverige")` and `food_key("nötfärs")` both give "nötfärs", so a product and a
recipe line can be compared with plain equality in the database instead of fuzzy text matching (which used to pair
"ost" with "rostad" and "ägg" with "pålägg").

Each line:  key [< parent] : other names
A product can stand in for its own key and for its parents: "nötfärs" on offer fits a recipe that says
"köttfärs", but plain "köttfärs" doesn't fit one that asks for "lammfärs".
"""

import re
import unicodedata
from functools import lru_cache

PROTEIN, VEGETABLE, CARB, DAIRY, PANTRY = "protein", "vegetable", "carbohydrate", "dairy", "pantry"
GROUPS = (PROTEIN, VEGETABLE, CARB, DAIRY, PANTRY)

_WORDS = {
    PROTEIN: """
        kyckling: hel kyckling, majskyckling, grillkyckling
        kycklingfilé < kycklingbröst: kycklingbröstfilé, kycklinginnerfilé, minutfilé kyckling
        kycklingbröst
        kycklinglårfilé < kycklinglår
        kycklinglår: kycklingben
        kycklingklubba: kycklingklubbor, kycklingdrumsticks
        kycklingvingar: kycklingwings, chicken wings
        kycklingfärs
        kalkon: kalkonfilé, kalkonbröst
        anka: ankbröst
        köttfärs
        nötfärs < köttfärs: högrevsfärs, ryggbiffsfärs
        blandfärs < köttfärs
        fläskfärs
        lammfärs
        viltfärs: vildsvinsfärs, älgfärs, hjortfärs, renfärs
        vegofärs: sojafärs, quornfärs, vegansk färs
        fläskfilé
        fläskkarré: karré, karréskivor, benfri karré, karréspjäll
        fläskkotlett: kotlett, kotletter, benfri kotlett, kotlettrad, fläskytterfilé
        fläsklägg
        fläskschnitzel: schnitzel
        revbensspjäll: revben, julrevben, spareribs, tunna revben, tjocka revben, kamben
        sidfläsk: stekfläsk, färskt sidfläsk, rimmat sidfläsk
        bacon: baconskivor, bacontärningar
        pancetta < bacon
        skinka: julskinka, kokt skinka, rökt skinka
        prosciutto: parmaskinka, serranoskinka, lufttorkad skinka
        kassler
        salami
        chorizo < korv
        falukorv < korv
        prinskorv < korv
        korv: grillkorv, bratwurst, salsiccia, wienerkorv, isterband
        köttbullar
        entrecôte: entrecote
        ryggbiff
        oxfilé
        biff: lövbiff, utskuren biff, minutbiff, nötbiff
        rostbiff
        högrev
        bringa: oxbringa, nötbringa
        rostas < nötstek: roastbeef
        nötstek: fransyska, innanlår, ytterlår nöt, rulle nötkött
        oxkind: högrev på ben
        grytbitar: kalops, nötkött
        renskav
        lammgrytbitar: lammgryta
        lammkött: lammstek, lammfilé, lammracks, lammkotletter, lammlägg, lammbog
        lax: laxfilé, laxsida, laxportion, laxbitar, regnbågslax
        kallrökt lax: rökt lax
        gravad lax: gravlax
        varmrökt lax
        torsk: torskfilé, torskrygg, torskfile
        sej: sejfilé
        kolja: koljafilé
        vit fisk: fiskfilé
        rödspätta: rödspättafilé, spätta
        strömming: strömmingsfilé
        sill: inlagd sill, senapssill, löksill, skärgårdssill, matjessill
        makrill
        tonfisk: tonfisk i vatten, tonfisk i olja
        sardiner
        ansjovis
        räkor: handskalade räkor, jätteräkor, tigerräkor, scampi
        kräftor
        krabba: crabfish
        musslor: blåmusslor
        ägg: hönsägg
        tofu
        tempeh
        quorn: quornbitar, quornfilé
        linser: röda linser, gröna linser, belugalinser
        kikärter: kikärtor, kikärta
        bönor: kidneybönor, svarta bönor, vita bönor, cannellinibönor, bruna bönor, borlottibönor, smörbönor
        sojabönor: edamamebönor, edamame
    """,
    VEGETABLE: """
        potatis: fast potatis, mjölig potatis, bakpotatis, delikatesspotatis, mandelpotatis
        färskpotatis < potatis
        sötpotatis
        morötter: morot
        palsternacka: palsternackor
        rotselleri
        kålrot: kålrötter
        rödbetor: rödbeta
        jordärtskocka
        rädisor: rädisa
        lök
        gul lök < lök
        rödlök < lök: röd lök
        schalottenlök < lök
        vitlök: vitlöksklyfta, vitlöksklyftor
        purjolök: purjo
        salladslök: vårlök, knipplök
        tomater: tomat, plommontomater, kvisttomater, bifftomater
        körsbärstomater < tomater: körsbärstomat, cocktailtomater, babyplommontomater, småtomater
        soltorkade tomater: soltorkad tomat
        paprika: röd paprika, gul paprika, grön paprika, snackpaprika
        gurka: slanggurka
        zucchini: squash
        aubergine: äggplanta
        broccoli
        blomkål
        brysselkål
        vitkål < kål
        rödkål < kål
        grönkål < kål
        savojkål < kål
        spetskål < kål
        salladskål: kinakål
        pak choi: pak choy
        kål
        spenat: babyspenat, bladspenat
        ruccola: rucola, ruccolasallad, rucolasallad
        sallad: isbergssallad, romansallad, hjärtsallad, krispsallad, plocksallad, mâchesallad, bladsallad
        champinjoner: champinjon, skogschampinjoner, kastanjechampinjoner
        svamp: kantareller, ostronskivling, portabello, shiitake, karljohansvamp
        avokado: avocado
        majs: majskolv, majskorn, minimajs
        ärtor: gröna ärter, gröna ärtor, ärter
        sockerärter: sockerärtor
        haricots verts: gröna bönor, haricot vert, brytbönor
        sparris
        fänkål
        selleri: blekselleri, stjälkselleri
        pumpa: butternutpumpa, butternut
        ingefära
        chili: röd chili, chilifrukt, chilipeppar, jalapeño
        citron: citronsaft, pressad citron, citronjuice, citronskal
        lime: limesaft, pressad lime, limejuice
        apelsin: apelsiner, blodapelsin
        clementin: clementiner, småcitrus, satsumas, mandariner
        äpple: äpplen
        päron
        banan: bananer
        mango
        ananas
        granatäpple
        vindruvor: druvor
        bär: jordgubbar, hallon, blåbär
        persilja: bladpersilja, kruspersilja
        basilika
        koriander: färsk koriander
        dill
        gräslök
        mynta
        timjan
        rosmarin
    """,
    CARB: """
        pasta: penne, fusilli, tagliatelle, linguine, rigatoni, farfalle, makaroner, snabbmakaroner, orzo, risoni, pappardelle, conchiglie, gemelli
        spaghetti < pasta: spagetti
        lasagneplattor: lasagneplatta
        färsk pasta < pasta: tortellini, tortelloni, ravioli
        gnocchi
        nudlar: äggnudlar, risnudlar, glasnudlar, udonnudlar
        ris: jasminris, basmatiris, långkornigt ris, fullkornsris
        risottoris: arborioris, avorioris
        grötris
        couscous
        bulgur
        quinoa
        matvete
        tortilla: tortillabröd, vetetortilla, majstortilla, tortillas
        hamburgerbröd: briochebröd
        pitabröd
        bröd: surdegsbröd, baguette, ciabatta, formfranska, lantbröd, rågbröd
        pommes frites: pommes, strips
        klyftpotatis
        havregryn
        vetemjöl
        smördeg
        pizzadeg
        ströbröd: panko
    """,
    DAIRY: """
        mjölk: standardmjölk, mellanmjölk, lättmjölk
        grädde
        vispgrädde < grädde
        matlagningsgrädde < grädde: matgrädde
        crème fraiche: creme fraiche, cremefraiche, fraiche
        gräddfil
        yoghurt: naturell yoghurt, naturyoghurt, mild yoghurt naturell
        turkisk yoghurt < yoghurt: grekisk yoghurt, matyoghurt
        kvarg
        keso: cottage cheese
        smör
        ost: hushållsost, prästost, herrgårdsost, grevéost, greveost, gouda, edamer
        cheddar < ost: cheddarost
        västerbottensost < ost: västerbottenost
        mozzarella: mozzarellaost, buffelmozzarella
        parmesan: parmesanost, parmigiano reggiano, grana padano
        pecorino
        fetaost: feta, salladsost
        halloumi: halloumiost, grillost
        getost: chèvre, chevre
        ädelost: blåmögelost, gorgonzola, blåmögel, ädel
        brie
        camembert
        ricotta
        mascarpone
        färskost: philadelphiaost, cream cheese
    """,
    PANTRY: """
        krossade tomater: hela skalade tomater, passata, passerade tomater, finkrossade tomater, polpa
        tomatpuré
        kokosmjölk: kokosgrädde
        olivolja
        rapsolja: matolja, solrosolja
        sesamolja
        soja: sojasås, japansk soja
        fisksås
        ostronsås
        sweet chilisås: sweet chili sauce
        buljong: grönsaksbuljong, kycklingbuljong, hönsbuljong, köttbuljong, buljongtärning
        fond: kalvfond, kycklingfond, oxfond, grönsaksfond
        senap: dijonsenap
        ketchup: tomatketchup
        majonnäs
        pesto: grön pesto, röd pesto
        currypasta: röd currypasta, grön currypasta
        tacokrydda
        paprikapulver
        currypulver
        honung
        sirap
        socker: strösocker, farinsocker
        potatismjöl
        jordnötssmör
        jordnötter
        cashewnötter
        valnötter
        mandel
        pinjenötter
        oliver: kalamataoliver, gröna oliver, svarta oliver
        kapris
        vinäger: vitvinsvinäger, balsamvinäger, balsamico, äppelcidervinäger, rödvinsvinäger, risvinäger
        lingon: rårörda lingon
    """,
}

# Products and lines holding one of these word endings are something else than the food in their name
_TRAPS = """
    chips kaffe bryggkaffe te läsk julmust juice saft smoothie dryck dricka glass godis choklad kex kaka kakor bulle
    bullar tårta paj pizza soppa gröt gratäng lasagne wrap sandwich smörgås macka krutonger krisp
    pålägg leverpastej kaviar snackost ostbågar mjukost ostkaka dressing dippmix dipp marinad röra puddning pudding
    risifrutti vaniljyoghurt fruktyoghurt drickyoghurt yoghurtdryck hallonyoghurt jordgubbsyoghurt smaksatt
    schampo tvål papper ljus tvättmedel diskmedel kattmat hundmat blöjor barnmat välling
    skagenröra potatissallad rödbetssallad pastasallad räksallad kycklingsallad västkustsallad vitlöksbröd
    riskakor majskakor müsli granola popcorn
    havremjölk mandelmjölk sojamjölk kokosvatten piroger pirog vårrullar vårrulle vårrullar nuggets färdigrätt
    margarin mos sylt
""".split()

# ris(gris), ost(rost, frost), ägg(pålägg, vägg): short words that end other words
_NOT_COMPOUND = {"ris": ("gris", "paris"), "ost": ("rost", "frost", "kost"), "ägg": ("lägg", "vägg"),
                 "lax": ("relax",), "biff": ("vegobiff", "rostbiff"), "sill": ("persill",), "lime": ("slime",),
                 "bär": ("enbär",), "dill": ("krondill",), "chili": ("sweetchili",), "bringa": ("förbringa",)}
_COMPOUND_MIN = 3


def fold(text: str) -> str:
    """Lowercase, one spelling per letter: é/è/ê -> e, but å ä ö stay (they change the word)."""
    text = unicodedata.normalize("NFC", str(text or "")).lower()
    return "".join(c if c in "åäö" else unicodedata.normalize("NFD", c)[0] for c in text)


_IRREGULAR = (("rötter", "rot"), ("nötter", "nöt"), ("betor", "beta"), ("ärtor", "ärt"), ("ärter", "ärt"), ("ärta", "ärt"))


def stem(word: str) -> str:
    """Singular and plural give the same result: tomater/tomat, räkor/räka, filéer/filé."""
    for plural, singular in _IRREGULAR:
        if word.endswith(plural):
            return word[: -len(plural)] + singular
    if len(word) > 4:
        if word.endswith("or"):
            return word[:-2] + "a"
        for ending in ("er", "ar"):
            if word.endswith(ending):
                return word[:-2]
    return word


def tokens(text: str) -> list[str]:
    return [stem(w) for w in re.findall(r"[^\W\d_]+", fold(text))]


class _Food:
    __slots__ = ("key", "group", "parent")

    def __init__(self, key, group, parent):
        self.key, self.group, self.parent = key, group, parent


def _load() -> tuple[dict[str, _Food], list[tuple[tuple[str, ...], str]]]:
    foods, names = {}, []
    for group, block in _WORDS.items():
        for line in filter(None, map(str.strip, block.splitlines())):
            head, _, others = line.partition(":")
            key, _, parent = (p.strip() for p in head.partition("<"))
            foods[key] = _Food(key, group, parent or None)
            for name in [key, *filter(None, map(str.strip, others.split(",")))]:
                names.append((tuple(tokens(name)), key))
    # The most specific name first
    names.sort(key=lambda n: (-sum(map(len, n[0])), -len(n[0])))
    return foods, names


FOODS, _NAMES = _load()
_TRAP_STEMS = tuple({stem(fold(t)) for t in _TRAPS})


def _word_matches(word: str, name: str) -> bool:
    if word == name:
        return True
    if len(name) < _COMPOUND_MIN or not word.endswith(name):
        return False
    # Swedish compounds end in what the thing is: "babyplommontomat" is a tomato
    return not word.endswith(_NOT_COMPOUND.get(name, ("\0",)))


def _is_trap(word: str) -> bool:
    if word in ("köttbull", "köttbulle") or word.endswith("fläsk"):      # not a bun, not a soft drink (läsk)
        return False
    return any(word == t or (len(t) > 3 and word.endswith(t)) for t in _TRAP_STEMS)


@lru_cache(maxsize=20_000)
def food_key(text: str) -> str | None:
    """The known food in a product name or ingredient name, or None."""
    words = tokens(text)
    if not words or any(_is_trap(w) for w in words):
        return None
    for name, key in _NAMES:
        if all(any(_word_matches(w, n) for w in words) for n in name):
            return key
    return None


def with_parents(key: str) -> list[str]:
    keys = [key]
    while (food := FOODS.get(keys[-1])) and food.parent and food.parent not in keys:
        keys.append(food.parent)
    return keys


def group_of(key: str) -> str | None:
    return FOODS[key].group if key in FOODS else None
