"""Stage 11: add-on JSON API and recommendation refresh."""
import json

from core.gate3_scorer import refresh_recommendation
from core.public_api import check_message


def test_api_returns_json_safe_scam_verdict():
    r = check_message("FEMA disaster help line: your flood claim is on hold. "
                      "Call 405-555-0142 today to confirm your payment details.", "", "No")
    json.dumps(r)
    assert r["assessed"] and r["verdict"] == "SCAM" and r["score"] <= 30
    assert r["next_steps"] and "reportfraud.ftc.gov" in r["report_links"][0]
    assert r["recommendation"].startswith("Do not engage")


def test_api_refuses_gibberish():
    r = check_message("asdf qwer zxcv", "", "Not sure")
    assert r["assessed"] is False and r["reason"]


def test_api_verdict_matches_web_thresholds():
    r = check_message("Red Cross shelter open at Fort Myers High School for flood evacuees. "
                      "Shelter locations and updates at redcross.org.",
                      "https://www.redcross.org/get-help.html")
    if not r["unverified"]:
        assert r["verdict"] == "LIKELY LEGITIMATE"


def test_refresh_recommendation_follows_final_score():
    base = {"score": 30, "recommendation": "Organisation appears legitimate. Proceed with normal caution. Extra advice."}
    out = refresh_recommendation(base)
    assert out["recommendation"].startswith("Do not engage") and out["recommendation"].endswith("Extra advice.")
    assert base["recommendation"].startswith("Organisation")


def test_refresh_leaves_unknown_text_alone():
    assert refresh_recommendation({"score": 30, "recommendation": "custom"})["recommendation"] == "custom"
