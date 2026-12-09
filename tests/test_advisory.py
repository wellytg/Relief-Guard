"""Stage 6: 'What do I do now?' advisory."""
from urllib.parse import urlparse

import pytest

import core.advisory as adv
from core.link_check import trusted_domains

DATA = adv.load_advisory()


def test_every_hazard_has_steps_and_ready_gov_source():
    assert len(DATA["hazards"]) == 8
    for key, h in DATA["hazards"].items():
        assert len(h["now"]) >= 5 and len(h["after"]) >= 3, key
        assert h["source"].startswith("https://www.ready.gov/"), key


def test_every_link_is_official():
    trusted = trusted_domains()
    urls = [l["url"] for l in DATA["general_links"]] + [h["source"] for h in DATA["hazards"].values()]
    for u in urls:
        host = urlparse(u).hostname.removeprefix("www.")
        reg = ".".join(host.split(".")[-2:])
        assert host.endswith(".gov") or reg in trusted or host in trusted, u


def test_no_phone_numbers_in_fixed_steps_except_911():
    import re
    text = str(DATA)
    assert not re.search(r"\d{3}[\s.-]\d{3}[\s.-]\d{4}", text)


def test_filter_removes_fake_link_and_number_keeps_official():
    out = adv.filter_answer("Go to https://www.ready.gov/floods or fema-help.xyz/pay, "
                            "call 405-555-0199 or 911. <PERSON> stay safe.")
    assert "ready.gov/floods" in out and "fema-help.xyz" not in out
    assert "405-555-0199" not in out and "911" in out and "<PERSON>" not in out


def test_unavailable_model_returns_fixed_steps(monkeypatch):
    from core import gate2_model

    def boom(_prompt):
        raise ConnectionError("down")
    monkeypatch.setattr(gate2_model, "_call_ollama", boom)
    monkeypatch.setattr(gate2_model, "_call_watsonx", boom)
    r = adv.ask("flood", "Water is in my house")
    assert r["ai_answer"] is None and r["error"]
    html = adv.render_advisory_html("flood", r["ai_answer"], r["error"])
    assert "not available right now" in html and "Right now" in html


def test_question_is_stripped_before_reaching_model(monkeypatch):
    from core import gate2_model
    seen = {}

    def fake(prompt):
        seen["p"] = prompt
        return '{"answer": "Go to higher ground. Visit evil.xyz"}'
    monkeypatch.setattr(gate2_model, "_call_ollama", fake)
    monkeypatch.setattr(gate2_model, "_call_watsonx", fake)
    r = adv.ask("flood", "My name is John Smith, call me at 405-555-0199. Water is rising.")
    assert "John Smith" not in seen["p"] and "405-555-0199" not in seen["p"]
    assert "evil.xyz" not in r["ai_answer"] and r["ai_answer"].endswith(adv.SAFETY_LINE)


def test_empty_question_does_not_call_model():
    assert adv.ask("flood", "  ") == {"ai_answer": None, "error": None}


def test_ai_answer_is_escaped_in_html():
    assert "<script>" not in adv.render_advisory_html("flood", "<script>alert(1)</script>")


@pytest.mark.parametrize("key", list(DATA["hazards"]))
def test_renders_each_hazard(key):
    assert "Official guidance" in adv.render_advisory_html(key)
