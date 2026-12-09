"""Stage 9: simulated scam archive."""
import json
import re

from core.pipeline import run
from core.scam_archive import ARCHIVE_SIGNAL_PREFIX, apply_archive_match, find_matches, load_archive


def test_archive_is_labelled_simulated_and_uses_fictional_numbers():
    data = json.load(open("data/scam_archive.json", encoding="utf-8"))
    assert "SIMULATED" in data["notice"]
    for e in data["entries"]:
        assert "simulated" in e["summary"]
        if e["kind"] == "phone":
            assert re.fullmatch(r"\d{3}555\d{4}", e["value"])


def test_matches_phone_domain_and_handle():
    assert [m["id"] for m in find_matches("Call (405) 555-0142 now")] == ["SIM-006"]
    assert [m["id"] for m in find_matches("Give at https://www.redcross-relief.net/give")] == ["SIM-001"]
    assert [m["id"] for m in find_matches("CashApp $relieffund")] == ["SIM-010"]


def test_no_false_matches():
    for t in ["Visit redcross.org to donate", "go to notredcross-relief.network", "call 405-555-0199"]:
        assert find_matches(t) == [], t


def test_match_caps_score_and_explains():
    r = apply_archive_match({"score": 80, "signals": [], "checks": []}, "call 405.555.0142")
    assert r["score"] == 30 and r["signals"][0].startswith(ARCHIVE_SIGNAL_PREFIX)
    assert r["checks"][-1]["status"] == "FAIL" and "SIM-006" in r["checks"][-1]["detail"]


def test_no_match_adds_pass_row():
    r = apply_archive_match({"score": 80, "signals": [], "checks": []}, "Food boxes at the church today")
    assert r["score"] == 80 and r["checks"][-1]["status"] == "PASS"


def test_pipeline_end_to_end():
    r = run({"id": "live_arch_test", "text": "FEMA grant line: call 405-555-0142 to claim your payment", "url": None})
    assert r["score"] <= 30 and any(s.startswith(ARCHIVE_SIGNAL_PREFIX) for s in r["signals"])


def test_load_archive_has_entries():
    assert len(load_archive()) == 10
