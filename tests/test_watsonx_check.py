"""PR #17: watsonx self-check. Every outcome is mocked; no real watsonx call is made."""
import time

import pytest

from core import gate2_model, watsonx_check as wc

SECRET = "SECRET-KEY-abc123"


@pytest.fixture(autouse=True)
def _watsonx_env(monkeypatch):
    wc._reset_for_tests()
    monkeypatch.setattr(gate2_model, "_get_backend", lambda: "watsonx")
    monkeypatch.setenv("WATSONX_API_KEY", SECRET)
    monkeypatch.setenv("WATSONX_PROJECT_ID", "proj-xyz")
    yield
    wc._reset_for_tests()


class HTTPErr(Exception):
    def __init__(self, code, msg=""):
        super().__init__(msg or f"HTTP {code}")
        self.status_code = code


def _raise(exc):
    def call():
        raise exc
    return call


@pytest.mark.parametrize("exc, expected", [
    (HTTPErr(401, f"Unauthorized for key {SECRET}"), wc.KEY_INVALID),
    (HTTPErr(403), wc.KEY_INVALID),
    (Exception("Provided API key could not be found"), wc.KEY_INVALID),
    (HTTPErr(404, "project does not exist"), wc.NOT_FOUND),
    (Exception("model_not_supported in this region"), wc.NOT_FOUND),
    (HTTPErr(429, "Too Many Requests"), wc.QUOTA),
    (Exception("Monthly token quota exceeded"), wc.QUOTA),
    (TimeoutError("read timed out"), wc.UNREACHABLE),
    (Exception("Max retries exceeded: Name resolution failed"), wc.UNREACHABLE),
    (ValueError("something odd"), wc.ERROR),
])
def test_each_failure_is_classified(exc, expected, capsys):
    state = wc.run_check(call=_raise(exc))
    assert state["outcome"] == expected
    lbl = wc.label()
    assert lbl.startswith("watsonx FAILED, " + expected)
    out = capsys.readouterr().out
    for text in (lbl, out, str(state)):
        assert SECRET not in text and "proj-xyz" not in text


def test_ok(capsys):
    state = wc.run_check(call=lambda: None)
    assert state["outcome"] == wc.OK and state["checked_at"]
    assert wc.label() == f"watsonx OK, checked {state['checked_at']}"
    assert "[ReliefGuard] watsonx self-check: watsonx OK" in capsys.readouterr().out


def test_key_missing_makes_no_call(monkeypatch):
    monkeypatch.delenv("WATSONX_API_KEY")
    called = []
    assert wc.run_check(call=lambda: called.append(1))["outcome"] == wc.KEY_MISSING
    assert called == []


def test_other_backend_makes_no_call(monkeypatch):
    monkeypatch.setattr(gate2_model, "_get_backend", lambda: "ollama")
    called = []
    assert wc.run_check(call=lambda: called.append(1))["outcome"] == wc.NOT_USED
    assert called == []


def test_hanging_call_times_out():
    state = wc.run_check(call=lambda: time.sleep(2), timeout=0.2)
    assert state["outcome"] == wc.UNREACHABLE


def test_background_check_runs_once_and_is_cached():
    calls = []
    assert wc.start_background_check(call=lambda: calls.append(1)) is True
    assert wc.start_background_check(call=lambda: calls.append(1)) is False
    for _ in range(50):
        if wc.get_state()["outcome"]:
            break
        time.sleep(0.05)
    assert calls == [1]
    assert wc.get_state()["outcome"] == wc.OK
    # reading the label (as a page load does) makes no new call
    wc.label(); wc.label()
    assert calls == [1]


def test_checking_label_before_result():
    wc._state["running"] = True
    assert wc.label() == "watsonx checking…"


def test_runtime_status_uses_self_check_label():
    from core import runtime_status
    wc.run_check(call=_raise(HTTPErr(401)))
    assert "Granite: watsonx FAILED, key invalid" in runtime_status.status_line()
