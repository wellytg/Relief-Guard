"""Acceptance checks for stage 1: scam-type labels on the verdict card."""
import pytest

from core.scam_types import CATEGORIES, classify
from ui.resident_view import _render_result, render_scam_types_html


def _keys(text, score=30, url="", signals=None):
    return [c["key"] for c in classify(text, url, signals or [], score)]


@pytest.mark.parametrize("text,score,expected", [
    ("URGENT: flood victims need help. Send $50 via Zelle to helpfund@gmail.com", 30, {"payment", "urgency"}),
    ("FEMA grant: verify your identity, send SSN and bank account to claim $750", 20, {"bank_id", "impersonation"}),
    ("Riverside shelter is closed, send families to 12 Oak St instead", 50, {"shelter_redirect"}),
    ("Roof repair after the storm, 50% deposit upfront by Cash App", 30, {"payment", "contractor"}),
    ("For help call 405-555-0199", 65, set()),
    ("Donate to flood relief at www.redcross-help.xyz", 30, {"fake_charity", "link"}),
])
def test_categories(text, score, expected):
    assert expected <= set(_keys(text, score))


def test_email_is_not_a_link():
    assert "link" not in _keys("Send $50 via Zelle to helpfund@gmail.com")


def test_order_follows_categories_and_no_duplicates():
    keys = _keys("URGENT donate now via Zelle at www.x.xyz or call 405-555-0199", 20)
    assert keys == [k for k in CATEGORIES if k in keys]
    assert len(keys) == len(set(keys))


def test_card_shows_scam_types_section():
    result = {"score": 30, "hard_floored": True, "signals": [], "checks": [], "recommendation": "x",
              "explanation": "y", "audit_ref": "r", "scam_types": classify("Send $50 via Zelle", "", [], 30)}
    html = _render_result(result)
    assert "Scam Types Found" in html and "Risky payment request" in html


def test_empty_types_message_escapes_nothing_bad():
    assert "No known scam pattern" in render_scam_types_html([])


def test_link_chip_not_shown_for_verified_official_link():
    from core.scam_types import classify as _c
    keys = [x["key"] for x in _c("Red Cross shelter at redcross.org", "https://www.redcross.org/x",
                                 ["(code) verified organisation on its own domain"], 100)]
    assert "link" not in keys


def test_link_chip_shown_for_raw_ip_and_lookalike_signals():
    from core.scam_types import classify as _c
    for sig in ("(code) link is a raw IP address, not a named website",
                "(code) lookalike of official site redcross.org (redcross-relief.net)"):
        assert "link" in [x["key"] for x in _c("see http://x.example/a", "", [sig], 70)]
