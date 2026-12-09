"""Acceptance checks for stage 4: lookalike, raw-IP, punycode and risky-ending links."""
import pytest

from core.link_check import apply_link_caution, link_caution, link_red_flags
from core.pipeline import run


@pytest.mark.parametrize("host", [
    "redcr0ss-help.org", "redcross-relief.net", "redcrosshelp.org",
    "fema-grants.info", "femaa.gov", "secondharvest-fl.org",
])
def test_lookalikes_are_hard_flags(host):
    assert any("lookalike" in f for f in link_red_flags(host))


@pytest.mark.parametrize("host", [
    "redcross.org", "www.redcross.org", "fema.gov", "ghcf.org", "secondharvestfl.org",
    "femalehealth.com", "alreadyhome.com", "weatherford.com", "google.com", None, "",
])
def test_official_and_ordinary_sites_are_not_flagged(host):
    assert link_red_flags(host) == []


def test_raw_ip_and_punycode():
    assert "raw IP" in link_red_flags("203.0.113.9")[0]
    assert any("punycode" in f for f in link_red_flags("xn--fema-abc.com"))


def test_risky_ending_is_caution_not_red_flag():
    assert link_red_flags("helpfund.xyz") == []
    assert ".xyz" in link_caution("helpfund.xyz")
    r = apply_link_caution({"score": 80, "signals": [], "checks": []}, "donate at helpfund.xyz")
    assert r["score"] == 65 and r["checks"][-1]["status"] == "WARN"


def test_email_address_is_not_a_link():
    r = apply_link_caution({"score": 80, "signals": [], "checks": []}, "email me at help@fund.xyz")
    assert r["score"] == 80


def test_lookalike_in_message_text_caps_score_end_to_end():
    r = run({"id": "live_lk_e2e", "text": "Donate to families at www.redcross-relief.net today", "url": None})
    assert r["score"] <= 30 or r.get("unverified")
