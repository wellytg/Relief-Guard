"""Acceptance checks for stage 2: callback-number caution."""
from core.callback_check import CAUTION_SIGNAL, apply_callback_caution, find_phone_numbers
from core.pipeline import run
from core.scam_types import classify


def _base(score=80):
    return {"score": score, "signals": [], "checks": [], "recommendation": "Likely legitimate."}


def test_finds_numbers_and_skips_premium_rate():
    assert find_phone_numbers("call (405) 555-0199, 405.555.0199 or +1-900-555-0100") == ["4055550199"]


def test_unknown_number_lowers_score_and_advises_contacts():
    r = apply_callback_caution(_base(80), "For help call 405-555-0199")
    assert r["score"] == 65
    assert CAUTION_SIGNAL in r["signals"]
    assert r["checks"][-1]["status"] == "WARN"
    assert "contacts" in r["recommendation"]


def test_caution_never_turns_into_scam():
    assert apply_callback_caution(_base(40), "call 405-555-0199")["score"] == 31
    assert apply_callback_caution(_base(30), "call 405-555-0199")["score"] == 30


def test_verified_site_number_passes():
    r = apply_callback_caution(_base(80), "Shelter info: call (239) 555-0114")
    assert r["score"] == 80 and r["checks"][-1]["status"] == "PASS"


def test_input_is_not_mutated():
    base = _base(80)
    apply_callback_caution(base, "call 405-555-0199")
    assert base["score"] == 80 and base["signals"] == []


def test_callback_chip_only_when_flagged():
    t = "For help call 405-555-0199"
    assert "callback" in [c["key"] for c in classify(t, "", [CAUTION_SIGNAL], 65)]
    assert "callback" not in [c["key"] for c in classify("call (239) 555-0114 for shelter", "", [], 80)]


def test_pipeline_applies_caution_end_to_end():
    r = run({"id": "live_cb_test", "text": "Flood help line: for shelter and food help call 405-555-0199 any time.", "url": None})
    assert CAUTION_SIGNAL in r["signals"] or r.get("unverified")
