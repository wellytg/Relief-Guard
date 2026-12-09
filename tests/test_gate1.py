"""
tests/test_gate1.py — Track A, task A5
Tests gate1_extractor.py against demo_inputs.json fixture.

Networking calls (whois, requests) are mocked so the suite runs offline.
"""

import json
import os
import sys
from unittest.mock import MagicMock, patch

import pytest

# Ensure the project root is on the path when running from the tests/ directory
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from core.gate1_extractor import (
    analyze_url,
    extract,
    has_phone,
    lookup_org,
    strip_pii,
)
from core.schema import RawInput, SignalBundle

# ---------------------------------------------------------------------------
# Fixture helpers
# ---------------------------------------------------------------------------

_FIXTURE_PATH = os.path.join(os.path.dirname(__file__), "..", "data", "demo_inputs.json")


def _load_fixtures():
    with open(_FIXTURE_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


FIXTURES = _load_fixtures()
FIXTURE_BY_ID = {item["id"]: item for item in FIXTURES}


# ---------------------------------------------------------------------------
# A1 — strip_pii
# ---------------------------------------------------------------------------

class TestStripPii:
    def test_removes_email(self):
        text = "Donate to us at help@scam.org today"
        result = strip_pii(text)
        assert "@" not in result or "scam.org" not in result

    def test_removes_phone(self):
        text = "Call +1-900-555-0199 for wire transfer"
        result = strip_pii(text)
        # Either the phone is stripped by presidio or our regex fallback
        assert "+1-900-555-0199" not in result

    def test_clean_text_no_mutation(self):
        text = "Second Harvest Food Bank is distributing food boxes."
        result = strip_pii(text)
        # No PII — text should still be non-empty
        assert len(result) > 0

    def test_returns_string(self):
        result = strip_pii("Any input text")
        assert isinstance(result, str)


class TestHasPhone:
    def test_detects_us_phone(self):
        assert has_phone("+1-900-555-0199") is True

    def test_detects_local_phone(self):
        assert has_phone("contact pastor Mike at 555-0142") is True

    def test_no_phone_in_clean_text(self):
        assert has_phone("No phone in this text at all") is False


# ---------------------------------------------------------------------------
# A2 — analyze_url (mocked network)
# ---------------------------------------------------------------------------

class TestAnalyzeUrl:
    def test_none_url_returns_none_pair(self):
        age, final = analyze_url(None)
        assert age is None
        assert final is None

    @patch("core.gate1_extractor._DEMO_OFFLINE", False)
    @patch("core.gate1_extractor._trace_url_redirect", return_value="http://final.example.com/page")
    @patch("core.gate1_extractor._get_domain_age_days", return_value=5)
    def test_returns_mocked_age_and_redirect(self, mock_age, mock_redirect):
        age, final = analyze_url("http://flood-relief-donate.info/give")
        assert age == 5
        assert final == "http://final.example.com/page"

    @patch("core.gate1_extractor._DEMO_OFFLINE", False)
    @patch("core.gate1_extractor._trace_url_redirect", return_value=None)
    @patch("core.gate1_extractor._get_domain_age_days", return_value=None)
    def test_handles_whois_failure_gracefully(self, mock_age, mock_redirect):
        age, final = analyze_url("http://nonexistent-tld.invalid/")
        assert age is None
        assert final is None


# ---------------------------------------------------------------------------
# A3 — lookup_org
# ---------------------------------------------------------------------------

class TestLookupOrg:
    def test_known_org_matched(self):
        text = "Second Harvest Food Bank is distributing emergency food boxes"
        name, verified = lookup_org(text)
        assert verified is True
        assert name is not None
        assert "Second Harvest" in name

    def test_known_alias_matched(self):
        text = "Red Cross emergency flood fund"
        name, verified = lookup_org(text)
        assert verified is True

    def test_unknown_org_not_matched(self):
        text = "Some unknown small local church group helping out"
        name, verified = lookup_org(text)
        assert verified is False
        assert name is None

    def test_ghcf_matched(self):
        text = "Greater Houston Community Foundation Flood Relief Fund is accepting donations"
        name, verified = lookup_org(text)
        assert verified is True
        assert name == "Greater Houston Community Foundation"


# ---------------------------------------------------------------------------
# A4 — extract() — full SignalBundle assembly
# ---------------------------------------------------------------------------

class TestExtract:
    @patch("core.gate1_extractor._trace_url_redirect", return_value=None)
    @patch("core.gate1_extractor._get_domain_age_days", return_value=5)
    def test_returns_signal_bundle(self, mock_age, mock_redirect):
        raw: RawInput = {
            "id": "scam_001",
            "text": FIXTURE_BY_ID["scam_001"]["text"],
            "url": FIXTURE_BY_ID["scam_001"]["url"],
        }
        bundle = extract(raw)
        assert bundle["id"] == "scam_001"
        assert isinstance(bundle["clean_text"], str)
        assert bundle["gate1_error"] is False
        assert isinstance(bundle["org_verified"], bool)
        assert isinstance(bundle["phone_present"], bool)

    @patch("core.gate1_extractor._trace_url_redirect", return_value=None)
    @patch("core.gate1_extractor._get_domain_age_days", return_value=3650)
    def test_legit_org_verified(self, mock_age, mock_redirect):
        raw: RawInput = {
            "id": "legit_001",
            "text": FIXTURE_BY_ID["legit_001"]["text"],
            "url": FIXTURE_BY_ID["legit_001"]["url"],
        }
        bundle = extract(raw)
        assert bundle["org_verified"] is True
        assert bundle["gate1_error"] is False

    @patch("core.gate1_extractor._trace_url_redirect", return_value=None)
    @patch("core.gate1_extractor._get_domain_age_days", return_value=None)
    def test_no_url_item(self, mock_age, mock_redirect):
        raw: RawInput = {
            "id": "scam_002",
            "text": FIXTURE_BY_ID["scam_002"]["text"],
            "url": None,
        }
        bundle = extract(raw)
        assert bundle["id"] == "scam_002"
        assert bundle["domain_age_days"] is None
        assert bundle["redirects_to"] is None
        assert bundle["gate1_error"] is False

    def test_gate1_error_on_bad_input(self):
        """Passing a dict missing required keys triggers fail-closed."""
        raw = {}  # Missing id and text — will raise
        bundle = extract(raw)  # type: ignore[arg-type]
        assert bundle["gate1_error"] is True
        assert bundle["clean_text"] == ""
        assert bundle["org_verified"] is False

    @patch("core.gate1_extractor._trace_url_redirect", return_value=None)
    @patch("core.gate1_extractor._get_domain_age_days", return_value=None)
    def test_pii_not_in_clean_text(self, mock_age, mock_redirect):
        """Email in scam_001 text must not appear in clean_text."""
        raw: RawInput = {
            "id": "scam_001",
            "text": FIXTURE_BY_ID["scam_001"]["text"],
            "url": FIXTURE_BY_ID["scam_001"]["url"],
        }
        bundle = extract(raw)
        assert "floodrelief2024@gmail.com" not in bundle["clean_text"]


# ---------------------------------------------------------------------------
# A5 — Integration: run all 10 fixture items through Gate 1
# ---------------------------------------------------------------------------

class TestAllFixtures:
    @patch("core.gate1_extractor._trace_url_redirect", return_value=None)
    @patch("core.gate1_extractor._get_domain_age_days", return_value=None)
    def test_all_fixtures_produce_valid_signal_bundles(self, mock_age, mock_redirect):
        """Every demo item must produce a SignalBundle without gate1_error."""
        for item in FIXTURES:
            raw: RawInput = {
                "id": item["id"],
                "text": item["text"],
                "url": item.get("url"),
            }
            bundle = extract(raw)
            assert bundle["id"] == item["id"], f"id mismatch for {item['id']}"
            assert isinstance(bundle["clean_text"], str), f"clean_text not str for {item['id']}"
            assert bundle["gate1_error"] is False, (
                f"gate1_error=True for {item['id']} — unexpected failure"
            )

    @patch("core.gate1_extractor._trace_url_redirect", return_value=None)
    @patch("core.gate1_extractor._get_domain_age_days", return_value=None)
    def test_legit_items_have_org_verified(self, mock_age, mock_redirect):
        """legit_001, legit_002, legit_003 should match a verified org."""
        for item_id in ("legit_001", "legit_002", "legit_003"):
            item = FIXTURE_BY_ID[item_id]
            raw: RawInput = {"id": item_id, "text": item["text"], "url": item.get("url")}
            bundle = extract(raw)
            assert bundle["org_verified"] is True, (
                f"{item_id} expected org_verified=True but got False"
            )

    @patch("core.gate1_extractor._trace_url_redirect", return_value=None)
    @patch("core.gate1_extractor._get_domain_age_days", return_value=None)
    def test_scam_items_have_unverified_org(self, mock_age, mock_redirect):
        """scam_001..004 should NOT match a verified org (they impersonate or are unknown)."""
        for item_id in ("scam_001", "scam_003", "scam_004"):
            item = FIXTURE_BY_ID[item_id]
            raw: RawInput = {"id": item_id, "text": item["text"], "url": item.get("url")}
            bundle = extract(raw)
            # scam_001/003/004 do not name verified orgs
            assert bundle["org_verified"] is False, (
                f"{item_id} should not be org_verified"
            )

    @patch("core.gate1_extractor._trace_url_redirect", return_value=None)
    @patch("core.gate1_extractor._get_domain_age_days", return_value=None)
    def test_coord_001_phone_present(self, mock_age, mock_redirect):
        """coord_001 contains a phone number — phone_present should be True."""
        item = FIXTURE_BY_ID["coord_001"]
        raw: RawInput = {"id": "coord_001", "text": item["text"], "url": item.get("url")}
        bundle = extract(raw)
        assert bundle["phone_present"] is True


class TestOrgImpersonationAndEmbeddedUrl:
    def test_embedded_short_url_with_org_name_is_not_verified(self):
        raw: RawInput = {
            "id": "live_impostor_1",
            "text": "Urgent second harvest requires supplies of 500 paper plates, donate with link below\nhttps://bytli/lo",
            "url": None,
        }
        bundle = extract(raw)
        assert bundle["org_verified"] is False
        assert bundle["redirects_to"] == "bytli"
        assert any("unverified domain" in f for f in bundle["red_flags"])
        assert any("malformed URL domain" in f or "shortened" in f for f in bundle["red_flags"])

    def test_org_mention_without_url_or_token_not_verified(self):
        raw: RawInput = {
            "id": "live_impostor_2",
            "text": "Urgent second harvest needs donations today!",
            "url": None,
        }
        bundle = extract(raw)
        assert bundle["org_verified"] is False

    def test_lookalike_subdomain_spoof_rejected(self):
        raw: RawInput = {
            "id": "live_impostor_3",
            "text": "Second Harvest emergency relief fund",
            "url": "https://secondharvestfl.org.evil.com/donate",
        }
        bundle = extract(raw)
        assert bundle["org_verified"] is False
        assert any("unverified domain" in f for f in bundle["red_flags"])

    def test_embedded_official_url_verifies_org(self):
        raw: RawInput = {
            "id": "live_legit_embedded",
            "text": "Second Harvest Food Bank distributing meals at https://www.secondharvestfl.org/disaster-relief",
            "url": None,
        }
        bundle = extract(raw)
        assert bundle["org_verified"] is True
        assert bundle["red_flags"] == []
