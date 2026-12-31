"""The recipe sites: where to search, which links are recipes, and the language they are in.

A new site is one more entry here, as long as its recipe pages carry schema.org data (nearly all do)."""

import re
from dataclasses import dataclass
from urllib.parse import quote, urljoin, urlsplit

from .config import settings
from .vocabulary import ENGLISH

APP_NAME = "Kampanjmiddag/1.0 (+https://github.com/Samign/Kampanjmiddag)"


@dataclass(frozen=True, slots=True)
class Site:
    name: str                       # also the host name, with or without www
    base: str
    search: str                     # {} = the search words
    recipe: re.Pattern              # path of a recipe page
    links: str = "a[href]"          # the links in the search results
    not_recipes: str = ""           # links ending in one of these labels ("Artikel|Temasida") are something else
    lang: str = "sv"
    # Only pages with schema.org recipe data are read. False = also try the page's HTML, a browser and the LLM.
    structured_only: bool = True
    slash: bool = False             # the site's own addresses end in /
    # What we call ourselves. None = the shared client's browser name. ICA answers that one with 403.
    user_agent: str | None = None

    def search_url(self, term: str) -> str | None:
        """None when the site's language has no word for it."""
        words = term if self.lang == "sv" else ENGLISH.get(term)
        return self.base + self.search.format(quote(words)) if words else None

    def recipe_links(self, hrefs: list[str]) -> list[str]:
        """Recipe pages on the site itself, without duplicates or query strings, in the site's order."""
        links = {}
        for href in hrefs:
            parts = urlsplit(urljoin(self.base, href or ""))
            if (parts.hostname or "").removeprefix("www.") == self.name and self.recipe.fullmatch(parts.path):
                links[f"{self.base}{parts.path.rstrip('/')}{'/' if self.slash else ''}"] = None
        return list(links)


SITES = {s.name: s for s in (
    Site("recept.se", "https://recept.se", "/sok?q={}", re.compile(r"/recept/[^/]+/?"), "a[href*='/recept/']",
         structured_only=False),
    # Recipes sit directly under / or under the cook's name; articles, theme pages and people are not recipes
    Site("koket.se", "https://www.koket.se", "/search?searchtext={}",
         re.compile(r"/(?!(?:mat|kockar|tv-program|search|artiklar|tema)(?:/|$)).+"), "h2 a[href]",
         not_recipes="Artikel|Temasida"),
    Site("ica.se", "https://www.ica.se", "/recept/?q={}", re.compile(r"/recept/[^/]+-\d+/?"), "a[href*='/recept/']",
         slash=True, user_agent=APP_NAME),
    Site("bbcgoodfood.com", "https://www.bbcgoodfood.com", "/search?q={}",
         re.compile(r"/(?:recipes|premium)/(?!collection|category)[^/]+/?"), "a[href*='/recipes/'], a[href*='/premium/']",
         lang="en"),
)}


def enabled() -> list[Site]:
    names = [n.strip().removeprefix("www.") for n in settings().recipe_sites.split(",") if n.strip()]
    if unknown := set(names) - set(SITES):
        raise ValueError(f"RECIPE_SITES: unknown {', '.join(sorted(unknown))}. Known: {', '.join(SITES)}")
    return [SITES[n] for n in names]


def language(url: str) -> str:
    site = SITES.get((urlsplit(url).hostname or "").removeprefix("www."))
    return site.lang if site else "sv"
