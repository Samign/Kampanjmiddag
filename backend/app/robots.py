"""robots.txt, read the way RFC 9309 says: longest matching rule wins, * and $ are wildcards.
(Python's own urllib.robotparser takes wildcards literally, and recipe sites use them.)"""

import logging
import re
from urllib.parse import urlsplit

import httpx

log = logging.getLogger(__name__)
MAX_DELAY = 30.0


class Robots:
    def __init__(self, text: str = "", blocked: bool = False):
        self.blocked = blocked
        self.delay = 0.0
        self._rules: list[tuple[int, bool, re.Pattern]] = []     # (length, allowed, pattern) for "User-agent: *"
        agents: list[str] = []
        in_rules = False
        for line in text.splitlines():
            field, _, value = line.partition("#")[0].partition(":")
            field, value = field.strip().lower(), value.strip()
            if field == "user-agent":
                agents = [value] if in_rules else [*agents, value]
                in_rules = False
            elif field in ("allow", "disallow", "crawl-delay"):
                in_rules = True
                if "*" not in agents:
                    continue
                if field == "crawl-delay":
                    try:
                        self.delay = min(float(value), MAX_DELAY)
                    except ValueError:
                        pass
                elif value:
                    pattern = "".join(".*" if c == "*" else re.escape(c) for c in value.removesuffix("$"))
                    self._rules.append((len(value), field == "allow", re.compile(pattern + ("$" if value.endswith("$") else ""))))

    def allows(self, url: str) -> bool:
        parts = urlsplit(url)
        path = (parts.path or "/") + (f"?{parts.query}" if parts.query else "")
        hits = [(length, allowed) for length, allowed, pattern in self._rules if pattern.match(path)]
        return not self.blocked and (max(hits)[1] if hits else True)


async def fetch(http: httpx.AsyncClient, base: str, headers: dict | None = None) -> Robots:
    """No robots.txt = everything is allowed. A site that can't answer is left alone for now."""
    try:
        response = await http.get(f"{base}/robots.txt", headers=headers)
    except httpx.HTTPError as e:
        log.warning("%s: robots.txt can't be read (%s), skipping the site this time", base, type(e).__name__)
        return Robots(blocked=True)
    if response.status_code >= 500 or response.status_code == 429:
        return Robots(blocked=True)
    return Robots(response.text if response.status_code == 200 else "")
