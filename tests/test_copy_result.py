"""Stage 8: copy-result text."""
from ui.resident_view import verdict_to_text

CARD = ('<div class="rg-card"><style>.x{color:red}</style><div>SCAM</div><div>Score 30/100</div>'
        '<div>30</div><div>60</div><div>100 (Verified)</div><div>Ref: audit_live_x</div>'
        '<div>What to do next</div><ul><li>Do not pay &amp; stop.</li><li>Report it.</li></ul></div>')


def test_plain_text_keeps_verdict_and_steps():
    t = verdict_to_text(CARD)
    assert t.startswith("ReliefGuard check")
    assert "Score 30/100" in t and "- Do not pay & stop." in t
    assert "call 911" in t and "reportfraud.ftc.gov" in t


def test_noise_is_removed():
    t = verdict_to_text(CARD)
    assert "Ref:" not in t and "100 (Verified)" not in t and "color:red" not in t
    assert "\n30\n" not in t and "<" not in t


def test_placeholder_card_gives_empty_text():
    assert verdict_to_text("") == ""
    assert verdict_to_text('<div>Enter a message or URL on the left</div>') == ""


def test_long_cards_are_truncated():
    t = verdict_to_text("<div>" + "word " * 1000 + "</div>")
    assert " ..." in t and len(t) < 1800
