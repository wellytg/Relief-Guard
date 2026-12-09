"""P0-1 acceptance checks: contributor suggestions cannot hijack a verified listing."""
from unittest.mock import patch

import pytest

from ui.site_manager import freshness, get_live_sites, reset_store
from ui.suggestions import (
    approve_suggestion,
    block_suggestion,
    reset_suggestions,
    submit_suggestion,
)

_POINT = {"lat": 26.64, "lon": -81.86}


@pytest.fixture(autouse=True)
def _clean_state():
    reset_store()
    reset_suggestions()
    yield
    reset_store()
    reset_suggestions()


def _new_pantry():
    return submit_suggestion("Riverside Church Pantry", "food", "33901", "hot meals", 50, "555-0100")


def test_new_suggestion_is_pending_and_not_on_map():
    sug = _new_pantry()
    assert sug["status"] == "pending"
    assert sug["hijack_flag"] is False
    assert not any(s["name"] == "Riverside Church Pantry" for s in get_live_sites())


def test_approve_publishes_with_fresh_checkin():
    sug = _new_pantry()
    with patch("ui.suggestions.geocode", return_value=_POINT):
        res = approve_suggestion(sug["id"])
    assert res["allowed"] is True
    site = next(s for s in get_live_sites() if s["name"] == "Riverside Church Pantry")
    assert site["checkin_minutes_ago"] == 0
    assert freshness(site) == "fresh"
    assert site["phone"] == ""  # verification contact is never published


def test_hijack_attempt_is_flagged_not_applied():
    sug = submit_suggestion(
        "Eastbank Community Shelter", "shelter",
        "2400 Palm Beach Blvd, Fort Myers, FL 33901",
        "closed, go elsewhere", 0, "(239) 555-9999",
    )
    assert sug["hijack_flag"] is True
    assert sug["matched_site_id"] == "shelter_a"
    with patch("ui.suggestions.geocode", return_value=_POINT):
        res = approve_suggestion(sug["id"])
    assert res["allowed"] is False
    shelter = next(s for s in get_live_sites() if s["id"] == "shelter_a")
    assert shelter["phone"] == "(239) 555-0114"
    assert sum(1 for s in get_live_sites() if s["name"] == "Eastbank Community Shelter") == 1


def test_block_discards():
    sug = _new_pantry()
    assert block_suggestion(sug["id"])["allowed"] is True
    assert sug["status"] == "blocked"
    with patch("ui.suggestions.geocode", return_value=_POINT):
        assert approve_suggestion(sug["id"])["allowed"] is False
    assert not any(s["name"] == "Riverside Church Pantry" for s in get_live_sites())
