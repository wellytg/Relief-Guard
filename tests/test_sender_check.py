"""Acceptance checks for stage 3: 'Is the sender in your contacts?'"""
import inspect

from core.sender_check import NOT_IN_CONTACTS_SIGNAL, apply_sender_context
from ui import resident_view


def _base(score=80):
    return {"score": score, "signals": [], "checks": [], "recommendation": "Likely legitimate."}


def test_not_in_contacts_lowers_score_and_warns():
    r = apply_sender_context(_base(80), "No")
    assert r["score"] == 70
    assert NOT_IN_CONTACTS_SIGNAL in r["signals"]
    assert r["checks"][-1]["status"] == "WARN"
    assert "unknown sender" in r["recommendation"]


def test_not_in_contacts_never_makes_scam_alone():
    assert apply_sender_context(_base(35), "No")["score"] == 31
    assert apply_sender_context(_base(30), "No")["score"] == 30


def test_in_contacts_keeps_score_but_warns_about_spoofing():
    r = apply_sender_context(_base(80), "Yes")
    assert r["score"] == 80 and "spoofed" in r["checks"][-1]["detail"]


def test_not_sure_is_default_and_neutral():
    for answer in ("Not sure", None, ""):
        r = apply_sender_context(_base(80), answer)
        assert r["score"] == 80 and r["checks"][-1]["status"] == "INFO"


def test_unverified_result_is_not_changed_by_no():
    r = apply_sender_context({**_base(40), "unverified": True}, "No")
    assert r["score"] == 40


def test_input_not_mutated():
    base = _base(80)
    apply_sender_context(base, "No")
    assert base == _base(80)


def test_scan_handler_accepts_contacts_answer():
    params = inspect.signature(resident_view._on_submit).parameters
    assert params["in_contacts"].default == "Not sure"
