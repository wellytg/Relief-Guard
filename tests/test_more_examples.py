"""Stage 12: example messages grouped by scam type; each one triggers a rule the app checks."""
import pytest

from core.pipeline import run
from ui.resident_view import _EXAMPLE_CATEGORIES, _MORE_EXAMPLES

# (category, example) -> text that must appear in one of the result signals
EXPECT = {
    ("Banking or personal details", "Asks for bank details to release a 'payout'"): "bank details",
    ("Banking or personal details", "Asks for your Social Security number"): "bank details",
    ("Banking or personal details", "Alert link to a bare IP address"): "raw IP",
    ("Shelter diversion", "'Shelter is full, pay to register elsewhere'"): "archive",
    ("Shelter diversion", "'Shelter moved', short link"): "shortened",
    ("Fake aid or FEMA", "Fake FEMA callback number"): "archive",
    ("Fake aid or FEMA", "Look-alike Red Cross link"): "lookalike",
    ("Fake aid or FEMA", "Unknown 'help line' number (caution)"): "not on a verified list",
    ("Contractor or repair", "Roof repair deposit by Zelle"): "deposit",
    ("Contractor or repair", "Tree removal paid with a gift card"): "untraceable payment",
    ("Charity or donations", "Fake food-bank appeal by CashApp"): "untraceable payment",
    ("Charity or donations", "'Relief fund' asking for crypto"): "untraceable payment",
    ("Real messages (for comparison)", "Red Cross shelter notice"): "verified organisation",
    ("Real messages (for comparison)", "Second Harvest food distribution"): "verified organisation",
}


def test_categories_have_two_or_three_examples():
    assert len(_EXAMPLE_CATEGORIES) == 6
    for cat, examples in _EXAMPLE_CATEGORIES.items():
        assert 2 <= len(examples) <= 3, cat


def test_every_example_is_listed_and_flat_view_matches():
    listed = {(c, n) for c, ex in _EXAMPLE_CATEGORIES.items() for n in ex}
    assert listed == set(EXPECT)
    assert len(_MORE_EXAMPLES) == len(EXPECT)
    for (cat, name) in EXPECT:
        assert _MORE_EXAMPLES[f"{cat}: {name}"] == _EXAMPLE_CATEGORIES[cat][name]


def test_phone_numbers_are_fictional_555():
    import re
    for text, _url in _MORE_EXAMPLES.values():
        for num in re.findall(r"\b\d{3}-\d{3}-\d{4}\b", text):
            assert num[4:7] == "555", num


@pytest.mark.parametrize("key", list(EXPECT), ids=[n for _, n in EXPECT])
def test_each_example_triggers_its_check(key):
    cat, name = key
    text, url = _EXAMPLE_CATEGORIES[cat][name]
    r = run({"id": f"live_cat_{abs(hash(name))}", "text": text, "url": url or None})
    assert any(EXPECT[key] in s for s in r["signals"]), r["signals"]
    if cat.startswith("Real"):
        assert r["score"] >= 80
    elif "(caution)" in name:
        if not r.get("unverified"):
            assert 31 <= r["score"] < 80
    else:
        assert r["score"] <= 30
