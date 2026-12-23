import pytest

from app.offers import Offer, kr, unit_price


@pytest.mark.parametrize("text, regular, expected", [
    ("2 för 75 kr", 44.40, (37.50, 2)),
    ("3 för 69 kr", 27.90, (23.00, 3)),
    ("Stammispris 2 för 49,90 kr", 32.0, (24.95, 2)),
    ("köp 3 betala för 2", 24.90, (16.60, 3)),
    ("Ta 3 betala för 2", 30.0, (20.0, 3)),
    ("15 kr/st", 21.90, (15.0, 1)),
    ("69 kr/kg", 85.10, (69.0, 1)),
    ("12,90 kr/hg", 199.0, (129.0, 1)),
    ("25 % rabatt", 40.0, (30.0, 1)),
    ("1 299 kr/st", 1500.0, (1299.0, 1)),
    ("Max 3 köp per hushåll", 40.0, None),
    ("", 40.0, None),
    (None, 40.0, None),
])
def test_unit_price(text, regular, expected):
    assert unit_price(text, regular) == expected


def test_saving():
    offer = Offer("ica", "1", "x", price=37.5, url="", regular_price=44.4)
    assert offer.saving == 6.9
    assert Offer("ica", "1", "x", price=10, url="").saving == 0                    # regular price unknown
    # Sold per kilo: what a 2.2 kg package saves
    assert Offer("willys", "1", "x", price=98, regular_price=109, url="", price_unit="kg", package_kg=2.2).saving == 24.2


def test_kr():
    assert kr(30) == "30 kr" and kr(49.9) == "49,90 kr"
