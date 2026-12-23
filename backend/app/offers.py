"""What a campaign price means per item.

Shops write offers in several ways: "2 för 30 kr", "köp 3 betala för 2", "69 kr/kg", "25 % rabatt".
Everything is turned into the price of ONE item, so offers can be compared with the regular price.
"""

import re
from dataclasses import dataclass
from datetime import datetime
from typing import Optional

_NUM = r"(\d{1,3}(?:[ \u00a0]\d{3})+(?:[.,]\d+)?|\d+(?:[.,]\d+)?)"
_PAY_FOR = re.compile(r"(?:köp|ta)\s*(\d+)\D{0,12}betala\s*(?:för|bara\s*för)?\s*(\d+)", re.I)
_BUNDLE = re.compile(rf"(\d+)\s*(?:st\s*)?för\s*{_NUM}\s*(?:kr|:-)?", re.I)
_PER_UNIT = re.compile(rf"{_NUM}\s*(?:kr|:-)?\s*/\s*(st|kg|hg|förp)\b", re.I)
_PERCENT = re.compile(r"(\d{1,2})\s*%\s*(?:rabatt|billigare)|(?:-|spara\s*)(\d{1,2})\s*%", re.I)


@dataclass(slots=True)
class Offer:
    store: str
    external_id: str
    name: str
    price: float
    url: str
    regular_price: Optional[float] = None
    price_unit: str = "st"
    package_kg: Optional[float] = None      # average weight of a package sold per kg
    min_qty: int = 1
    label: Optional[str] = None
    member_only: bool = False
    brand: Optional[str] = None
    size: Optional[str] = None
    category: Optional[str] = None
    image_url: Optional[str] = None
    valid_to: Optional[datetime] = None

    @property
    def saving(self) -> float:
        """Kronor saved per package; 0 when the regular price is unknown."""
        if not self.regular_price or self.regular_price <= self.price:
            return 0.0
        packages = (self.package_kg or 1.0) if self.price_unit == "kg" else 1.0
        return round((self.regular_price - self.price) * packages, 2)


def number(text: str) -> float:
    return float(re.sub(r"[ \u00a0]", "", text).replace(",", "."))


def kr(value: float) -> str:
    return f"{value:.0f} kr" if value == int(value) else f"{value:.2f} kr".replace(".", ",")


def unit_price(text: Optional[str], regular: Optional[float]) -> Optional[tuple[float, int]]:
    """(price per item, how many you must buy) from an offer text, or None if it says neither."""
    text = text or ""
    if (m := _PAY_FOR.search(text)) and regular:
        take, pay = int(m[1]), int(m[2])
        if take > pay > 0:
            return round(regular * pay / take, 2), take
    if (m := _BUNDLE.search(text)) and int(m[1]) > 0:
        return round(number(m[2]) / int(m[1]), 2), int(m[1])
    if m := _PER_UNIT.search(text):
        price = number(m[1])
        return (price * 10 if m[2].lower() == "hg" else price), 1
    if (m := _PERCENT.search(text)) and regular:
        return round(regular * (100 - int(m[1] or m[2])) / 100, 2), 1
    return None
