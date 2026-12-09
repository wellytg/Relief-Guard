"""Stage 10: extra demo messages, one per new check."""
import pytest

from core.pipeline import run
from ui.resident_view import _MORE_EXAMPLES

EXPECT = {
    "Scam: fake 'FEMA' callback number": "archive",
    "Scam: hijacked shelter message": "archive",
    "Scam: look-alike Red Cross link": "lookalike",
    "Scam: flood alert link to a bare IP address": "raw IP",
    "Caution: unknown 'help line' number": "not on a verified list",
    "Legit: Red Cross shelter notice": "verified organisation",
}


def test_six_examples_with_fictional_numbers():
    assert set(_MORE_EXAMPLES) == set(EXPECT)
    for text, _url in _MORE_EXAMPLES.values():
        for digits in ("405-555-0142", "405-555-0199"):
            if digits[:3] in text:
                assert "555" in text


@pytest.mark.parametrize("name", list(EXPECT))
def test_each_example_triggers_its_check(name):
    text, url = _MORE_EXAMPLES[name]
    r = run({"id": f"live_more_{abs(hash(name))}", "text": text, "url": url or None})
    assert any(EXPECT[name] in s for s in r["signals"]), r["signals"]
    if name.startswith("Scam"):
        assert r["score"] <= 30
    elif name.startswith("Caution") and not r.get("unverified"):
        assert 31 <= r["score"] < 80
