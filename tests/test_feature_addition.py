"""Acceptance checks for the feature-addition pass: input validation, safe link tracing, nearest sites for Granite."""
import json
from pathlib import Path
from unittest.mock import patch

import pytest

from core.gate1_extractor import _trace_url_redirect
from core.gate2_model import _nearest_sites
from core.input_check import check_input, normalize_text

_DEMO = json.loads((Path(__file__).parent.parent / "data" / "demo_inputs.json").read_text(encoding="utf-8"))


@pytest.mark.parametrize("text", [
    "hello",
    "asdkj qwe zzxp lorem 123 blah",
    "banana keyboard purple seven",
    "xkcdqw prtlsk mnbvcx zzzz qqqq",
    "Hi its me call me back when u can thanks",
    "   ",
])
def test_random_or_off_topic_text_is_not_assessed(text):
    assert check_input(text)["ok"] is False


@pytest.mark.parametrize("text", [
    "URGENT: Hurricane victims need help. Send $50 via Zelle to helpfund@gmail.com",
    "Pastor Mike: shelter full, Red Cross says send families to Westmoore gym",
    "check this www.fema-grants.info",
    "Call me back at 405-555-0199 tonight please",
])
def test_relief_messages_and_links_are_accepted(text):
    assert check_input(text)["ok"] is True


def test_too_long_is_refused():
    assert check_input("donate " * 600)["ok"] is False


def test_pasted_sms_text_is_cleaned():
    raw = "“Donate now” to flood relief​ fund\n\n pls"
    assert normalize_text(raw) == '"Donate now" to flood relief fund pls'
    assert check_input(raw)["ok"] is True


@pytest.mark.parametrize("item", _DEMO, ids=[d["id"] for d in _DEMO])
def test_every_demo_message_passes_unchanged(item):
    res = check_input(item["text"], item.get("url") or "")
    assert res["ok"] is True
    assert res["text"] == item["text"]


@pytest.mark.parametrize("url", [
    "http://127.0.0.1:7860/",
    "http://localhost/",
    "http://169.254.169.254/latest/meta-data/",
    "http://10.0.0.1/",
    "file:///etc/passwd",
    "ftp://example.com/",
])
def test_link_tracing_refuses_internal_and_non_web_addresses(url):
    with patch("requests.Session.get") as fake_get:
        assert _trace_url_redirect(url, force_live=True) is None
        fake_get.assert_not_called()


def test_granite_gets_nearest_sites_for_oklahoma_zip():
    names = [s["name"] for s in _nearest_sites("73102")]
    assert names and all("OK" in n or "Oklahoma" in n or "Moore" in n or "Tulsa" in n for n in names[:3])


def test_nearest_sites_falls_back_without_zip():
    assert _nearest_sites(None) is None
    assert _nearest_sites("abc") is None
