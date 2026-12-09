"""
tests/test_m4_permission_gate.py — M4 check
Tests all three permission gate scenarios from MAPBUILD.md:
  1. Resident tries to change site status → BLOCKED
  2. mgr_c tries to change shelter_b (mgr_b's site) → BLOCKED
  3. mgr_b marks shelter_b full → ALLOWED, status updated, checkin reset
"""

import sys
import pathlib
import os

_ROOT = str(pathlib.Path(__file__).parent.parent)
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

os.environ.setdefault("DEMO_OFFLINE", "1")

import pytest
from ui.site_manager import apply_status_change, load_sites


@pytest.fixture
def fresh_sites():
    """Return a fresh copy of sites loaded from disk for each test."""
    return load_sites()


class TestPermissionGate:

    def test_scenario1_impostor_resident_blocked(self, fresh_sites):
        """Scenario 1: A resident cannot change a site's official status."""
        result = apply_status_change(
            role="resident",
            actor_id="resident_user",
            site_id="shelter_b",
            new_status="closed",
            sites=fresh_sites,
        )
        assert result["allowed"] is False, (
            "Expected BLOCKED for resident role, got ALLOWED"
        )
        assert "BLOCKED" in result["message"], (
            f"Expected 'BLOCKED' in message, got: {result['message']}"
        )
        # Map must be unchanged (site still exists but status not modified)
        site = next(s for s in fresh_sites if s["id"] == "shelter_b")
        assert site["status"] == "open", (
            f"Site status should still be 'open', got '{site['status']}'"
        )

    def test_scenario2_wrong_manager_blocked(self, fresh_sites):
        """Scenario 2: mgr_c cannot change shelter_b (owned by mgr_b)."""
        result = apply_status_change(
            role="manager",
            actor_id="mgr_c",
            site_id="shelter_b",
            new_status="full",
            sites=fresh_sites,
        )
        assert result["allowed"] is False, (
            "Expected BLOCKED when wrong manager tries to update site"
        )
        assert "BLOCKED" in result["message"], (
            f"Expected 'BLOCKED' in message, got: {result['message']}"
        )
        site = next(s for s in fresh_sites if s["id"] == "shelter_b")
        assert site["status"] == "open", (
            f"Site status should still be 'open', got '{site['status']}'"
        )

    def test_scenario3_correct_manager_allowed(self, fresh_sites):
        """Scenario 3: mgr_b can mark shelter_b full; checkin resets to 0."""
        result = apply_status_change(
            role="manager",
            actor_id="mgr_b",
            site_id="shelter_b",
            new_status="full",
            sites=fresh_sites,
        )
        assert result["allowed"] is True, (
            f"Expected ALLOWED for mgr_b on shelter_b, got: {result['message']}"
        )
        assert "ALLOWED" in result["message"], (
            f"Expected 'ALLOWED' in message, got: {result['message']}"
        )
        site = result["site"]
        assert site is not None, "Expected returned site dict"
        assert site["status"] == "full", (
            f"Expected status='full', got '{site['status']}'"
        )
        assert site["checkin_minutes_ago"] == 0, (
            f"Expected checkin_minutes_ago=0, got {site['checkin_minutes_ago']}"
        )

    def test_nonexistent_site_blocked(self, fresh_sites):
        """Trying to update a non-existent site returns allowed=False."""
        result = apply_status_change(
            role="manager",
            actor_id="mgr_b",
            site_id="nonexistent_xyz",
            new_status="full",
            sites=fresh_sites,
        )
        assert result["allowed"] is False
        assert result["site"] is None

    def test_scenario3_map_popup_reflects_new_status(self, fresh_sites):
        """After allowed change, the site in the list shows updated status."""
        apply_status_change(
            role="manager",
            actor_id="mgr_b",
            site_id="shelter_b",
            new_status="full",
            sites=fresh_sites,
        )
        site = next(s for s in fresh_sites if s["id"] == "shelter_b")
        assert site["status"] == "full"
        assert site["checkin_minutes_ago"] == 0
        # Freshness should be fresh after reset
        assert site["freshness"] == "fresh"
