"""Stage 5: when Granite is unavailable, no '(Granite)' signals are claimed."""
from core import gate3_scorer as g3


def _cv(error: bool, v: float = 0.5):
    return {"id": "t", "urgency_pressure": v, "impersonation": v, "geo_implausible": v,
            "template_match": v, "gate2_error": error}


def test_no_granite_signals_when_model_unavailable():
    r = g3.score(_cv(True), org_verified=False, red_flags=[], checks=[], live_lookup_note=None)
    assert r["unverified"] is True
    assert not [s for s in r["signals"] if s.startswith("(Granite)")]


def test_granite_signals_still_shown_when_model_ran():
    r = g3.score(_cv(False, 0.9), org_verified=False, red_flags=[], checks=[], live_lookup_note=None)
    assert any(s.startswith("(Granite)") for s in r["signals"])
