import re
import unicodedata
from typing import Any

import httpx

USER_AGENT = ("Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) "
              "Chrome/131.0.0.0 Safari/537.36")
MAX_PAGES = 60          # stops a paging bug (theirs or ours) from looping forever


class StoreError(Exception):
    """The shop's answer couldn't be used. The offers we already have are kept."""


def client() -> httpx.AsyncClient:
    return httpx.AsyncClient(
        timeout=30, follow_redirects=True,
        headers={"User-Agent": USER_AGENT, "Accept-Language": "sv-SE,sv;q=0.9"},
        transport=httpx.AsyncHTTPTransport(retries=2),
    )


def dig(obj: Any, *path) -> Any:
    """obj[a][0][b]... or None as soon as something is missing. Shops leave fields out all the time."""
    for key in path:
        try:
            obj = obj[key]
        except (KeyError, IndexError, TypeError):
            return None
    return obj


def slug(text: Any) -> str:
    text = unicodedata.normalize("NFKD", str(text or "").lower()).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", text).strip("-")
