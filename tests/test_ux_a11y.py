"""Stage 13: verdict icons and ARIA, 'Verified help nearby' on every verdict, gift-card rule, bigger help heading."""
from pathlib import Path

import pytest

from core.gate1_extractor import compute_red_flags
from ui.resident_view import (
    _render_nearby_html,
    _render_result,
    _verdict_icon,
    render_score_bar_html,
    render_signal_chips_html,
)

_ROOT = Path(__file__).resolve().parent.parent

_SITE = {
    "name": "Demo Shelter (fictional)", "type": "shelter", "distance_mi": 1.234, "checkin_minutes_ago": 12,
    "address": "1 Example St", "phone": "555-0100", "lat": 26.6, "lon": -81.8,
}


def _result(score, signals=None, hard_floored=False):
    return {"score": score, "hard_floored": hard_floored, "signals": signals or [], "checks": [],
            "recommendation": "r", "explanation": "e", "audit_ref": "ref", "scam_types": []}


# ── #2 icons and ARIA ──────────────────────────────────────────────────────

@pytest.mark.parametrize("status,icon", [
    ("SCAM", "🛑"), ("SUSPICIOUS", "⚠️"), ("LIKELY LEGITIMATE", "✅"), ("UNKNOWN", "❔"),
])
def test_verdict_icon(status, icon):
    assert _verdict_icon(status) == icon


@pytest.mark.parametrize("score,word,icon", [(20, "SCAM", "🛑"), (45, "SUSPICIOUS", "⚠️"), (85, "LIKELY LEGITIMATE", "✅")])
def test_card_shows_icon_word_and_aria(score, word, icon):
    html = _render_result(_result(score))
    assert f"{icon} {word}" in html
    assert 'role="status"' in html and 'aria-live="polite"' in html
    assert f'aria-label="Verdict: {word}, score {score} out of 100"' in html


def test_signal_chips_carry_icons_not_just_colour():
    html = render_signal_chips_html(["(code) raw IP address", "Granite: urgency", "verified organisation"], 45)
    assert "🛑 (code) raw IP address" in html
    assert "⚠️ Granite: urgency" in html
    assert "✅ verified organisation" in html
    assert "✅ No risk signals triggered" in render_signal_chips_html([], 90)


def test_score_bar_has_text_alternative():
    html = render_score_bar_html(42)
    assert 'role="img"' in html and "Score 42 out of 100" in html


# ── #3 Verified help nearby on every verdict ───────────────────────────────

@pytest.mark.parametrize("status,verified,cls,heading", [
    ("SCAM", False, "rg-nearby-scam", "Don&#x27;t reply or pay. Use verified help instead:"),
    ("SUSPICIOUS", False, "rg-nearby-uncertain", "Not sure? Go straight to verified help:"),
    ("LIKELY LEGITIMATE", True, "rg-nearby-legit", "This matches a verified organisation. Nearest verified help:"),
    ("LIKELY LEGITIMATE", False, "rg-nearby-legit", "This looks legitimate. Nearest verified help:"),
])
def test_nearby_wording_by_verdict(status, verified, cls, heading):
    html = _render_nearby_html(status, _SITE, verified)
    assert cls in html and heading in html
    assert 'role="region"' in html and 'aria-label="Verified help nearby"' in html
    assert "Demo Shelter (fictional)" in html and "1.23 mi away" in html and "Directions (Google Maps)" in html


def test_nearby_without_site_still_shows_banner():
    html = _render_nearby_html("SCAM", None, False)
    assert "rg-nearby-scam" in html and "No verified site found near this message" in html


@pytest.mark.parametrize("score,signals,cls", [
    (20, [], "rg-nearby-scam"),
    (45, [], "rg-nearby-uncertain"),
    (85, ["verified organisation: American Red Cross"], "rg-nearby-legit"),
])
def test_nearby_banner_on_every_verdict_in_same_place(score, signals, cls):
    html = _render_result(_result(score, signals), _SITE)
    assert cls in html
    assert html.index("rg-nearby") < html.index('class="rg-card"')


def test_legit_verified_org_wording_comes_from_signals():
    html = _render_result(_result(85, ["verified organisation: American Red Cross"]), _SITE)
    assert "This matches a verified organisation" in html
    html = _render_result(_result(85, []), _SITE)
    assert "This looks legitimate" in html


def test_site_values_are_escaped():
    site = dict(_SITE, name="<script>x</script>")
    assert "<script>x</script>" not in _render_nearby_html("SCAM", site, False)


# ── #4 gift-card rule ──────────────────────────────────────────────────────

@pytest.mark.parametrize("text", [
    "Pay the fee with a gift card", "Buy two gift cards and send the codes",
    "Pay by giftcard today", "Send gift-cards to release your aid",
])
def test_gift_card_variants_are_red_flags(text):
    flags = compute_red_flags(text, None, None, False, None)
    assert "(code) personal/untraceable payment method" in flags


def test_gift_alone_is_not_flagged():
    assert compute_red_flags("We have gift bags and cards for kids at the shelter", None, None, False, None) == []


# ── #5 bigger 'What do I do now?' heading ──────────────────────────────────

def test_donow_heading_scales_with_clamp():
    css = (_ROOT / "ui" / "theme.css").read_text(encoding="utf-8")
    assert ".rg-donow" in css and "clamp(" in css
    src = (_ROOT / "ui" / "resident_view.py").read_text(encoding="utf-8")
    assert 'elem_classes=["rg-donow"]' in src
