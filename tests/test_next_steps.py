"""Stage 7: 'What to do next' checklist per scam type."""
from core.scam_types import CATEGORIES, NEXT_STEPS, REPORT_LINKS, classify, next_steps
from ui.resident_view import render_scam_types_html


def test_every_category_has_a_next_step():
    assert set(CATEGORIES) == set(NEXT_STEPS)


def test_next_steps_follow_order_and_dedupe():
    types = [{"key": "link"}, {"key": "payment"}, {"key": "link"}, {"key": "unknown"}]
    assert next_steps(types) == [NEXT_STEPS["link"], NEXT_STEPS["payment"]]


def test_report_links_are_official():
    assert [u for _, u in REPORT_LINKS] == ["https://reportfraud.ftc.gov/", "https://www.justice.gov/disaster-fraud"]


def test_card_shows_checklist_only_when_scam_types_found():
    found = classify("Send $200 by Zelle now to claim your FEMA grant", "", [], 30)
    html = render_scam_types_html(found)
    assert "What to do next" in html and "reportfraud.ftc.gov" in html
    assert "What to do next" not in render_scam_types_html([])
