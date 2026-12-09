# tests/test_gate3.py — Track C, task C6
import json
import os
from pathlib import Path

import pytest

from core.schema import ConfidenceVector
from core.gate3_scorer import (
    _compute_score,
    _apply_hard_floor,
    _get_recommendation,
    score,
    _AUDIT_LOG,
)


# ---------------------------------------------------------------------------
# Helpers — mocked ConfidenceVectors
# ---------------------------------------------------------------------------

def _cv(
    id: str = "test",
    urgency_pressure: float = 0.0,
    impersonation: float = 0.0,
    geo_implausible: float = 0.0,
    template_match: float = 0.0,
    gate2_error: bool = False,
    from_cache: bool = False,
) -> ConfidenceVector:
    return ConfidenceVector(
        id=id,
        urgency_pressure=urgency_pressure,
        impersonation=impersonation,
        geo_implausible=geo_implausible,
        template_match=template_match,
        gate2_error=gate2_error,
        from_cache=from_cache,
    )


# ---------------------------------------------------------------------------
# C1 — _compute_score
# ---------------------------------------------------------------------------

class TestComputeScore:
    def test_perfect_score(self):
        """All signals 0.0, org_verified=True → 100."""
        cv = _cv()
        assert _compute_score(cv, org_verified=True) == 100

    def test_zero_score_all_max_no_org(self):
        """All signals 1.0, org_verified=False → 0."""
        cv = _cv(urgency_pressure=1.0, impersonation=1.0, geo_implausible=1.0, template_match=1.0)
        assert _compute_score(cv, org_verified=False) == 0

    def test_org_verified_adds_20(self):
        """org_verified=True adds exactly 20 points vs False, signals fixed."""
        cv = _cv()
        without = _compute_score(cv, org_verified=False)
        with_ = _compute_score(cv, org_verified=True)
        assert with_ - without == 20

    def test_weights_sum_correctly(self):
        """Single signal at 1.0 reduces score by its weight."""
        # urgency_pressure weight = 20
        cv_urgency = _cv(urgency_pressure=1.0)
        # 100 - 20 = 80 (no org_verified)
        assert _compute_score(cv_urgency, org_verified=True) == 80

        # impersonation weight = 25
        cv_imp = _cv(impersonation=1.0)
        assert _compute_score(cv_imp, org_verified=True) == 75

        # geo_implausible weight = 15
        cv_geo = _cv(geo_implausible=1.0)
        assert _compute_score(cv_geo, org_verified=True) == 85

        # template_match weight = 20
        cv_tmpl = _cv(template_match=1.0)
        assert _compute_score(cv_tmpl, org_verified=True) == 80


# ---------------------------------------------------------------------------
# C2 — _apply_hard_floor
# ---------------------------------------------------------------------------

class TestApplyHardFloor:
    def test_no_floor_when_all_signals_low(self):
        cv = _cv(urgency_pressure=0.5, impersonation=0.5)
        new_score, floored = _apply_hard_floor(85, cv)
        assert new_score == 85
        assert floored is False

    def test_floor_triggered_urgency(self):
        cv = _cv(urgency_pressure=0.9)
        new_score, floored = _apply_hard_floor(70, cv)
        assert new_score == 30
        assert floored is True

    def test_floor_triggered_impersonation(self):
        cv = _cv(impersonation=0.86)
        new_score, floored = _apply_hard_floor(65, cv)
        assert new_score == 30
        assert floored is True

    def test_floor_triggered_geo(self):
        cv = _cv(geo_implausible=0.95)
        new_score, floored = _apply_hard_floor(60, cv)
        assert new_score == 30
        assert floored is True

    def test_floor_triggered_template(self):
        cv = _cv(template_match=0.86)
        new_score, floored = _apply_hard_floor(55, cv)
        assert new_score == 30
        assert floored is True

    def test_floor_does_not_raise_low_score(self):
        """If score is already below 30, floor keeps it there (does not raise)."""
        cv = _cv(urgency_pressure=0.9)
        new_score, floored = _apply_hard_floor(10, cv)
        assert new_score == 10
        assert floored is True

    def test_exact_threshold_not_triggered(self):
        """Signal == 0.85 exactly does NOT trigger (> not >=)."""
        cv = _cv(urgency_pressure=0.85)
        new_score, floored = _apply_hard_floor(70, cv)
        assert new_score == 70
        assert floored is False


# ---------------------------------------------------------------------------
# C4 — _get_recommendation
# ---------------------------------------------------------------------------

class TestGetRecommendation:
    def test_low_band(self):
        rec = _get_recommendation(0)
        assert "Do not engage" in rec

    def test_low_band_boundary(self):
        rec = _get_recommendation(30)
        assert "Do not engage" in rec

    def test_mid_band(self):
        rec = _get_recommendation(31)
        assert "caution" in rec.lower()

    def test_mid_band_boundary(self):
        rec = _get_recommendation(60)
        assert "caution" in rec.lower()

    def test_high_band(self):
        rec = _get_recommendation(61)
        assert "legitimate" in rec.lower()

    def test_high_band_max(self):
        rec = _get_recommendation(100)
        assert "legitimate" in rec.lower()


# ---------------------------------------------------------------------------
# C5 — score() integration
# ---------------------------------------------------------------------------

class TestScoreIntegration:
    def test_pure_scam_input(self):
        """High signals across the board → score <= 30, hard_floored=True."""
        cv = _cv(
            id="scam1",
            urgency_pressure=0.95,
            impersonation=0.90,
            geo_implausible=0.80,
            template_match=0.90,
        )
        result = score(cv, org_verified=False)
        assert result["score"] <= 30
        assert result["hard_floored"] is True
        assert "Do not engage" in result["recommendation"]

    def test_clean_input_perfect_score(self):
        """All signals 0.0, org_verified=True → score == 100."""
        cv = _cv(id="clean1")
        result = score(cv, org_verified=True)
        assert result["score"] == 100
        assert result["hard_floored"] is False
        assert "legitimate" in result["recommendation"].lower()

    def test_mid_range_input(self):
        """Moderate signals → 31–60 band."""
        cv = _cv(
            id="mid1",
            urgency_pressure=0.5,
            impersonation=0.5,
            geo_implausible=0.4,
            template_match=0.5,
        )
        result = score(cv, org_verified=False)
        assert 31 <= result["score"] <= 60
        assert "caution" in result["recommendation"].lower()

    def test_single_high_signal_triggers_floor(self):
        """Only impersonation > 0.85, rest low → hard_floored=True, score <= 30."""
        cv = _cv(id="floor1", impersonation=0.90)
        result = score(cv, org_verified=True)
        assert result["hard_floored"] is True
        assert result["score"] <= 30

    def test_gate2_error_propagates_to_unverified(self):
        """gate2_error=True → TrustResult.unverified=True."""
        cv = _cv(id="err1", gate2_error=True)
        result = score(cv, org_verified=False)
        assert result["unverified"] is True

    def test_no_gate2_error(self):
        """gate2_error=False → TrustResult.unverified=False."""
        cv = _cv(id="ok1", gate2_error=False)
        result = score(cv, org_verified=False)
        assert result["unverified"] is False

    def test_audit_ref_format(self):
        """audit_ref should be f'audit_{id}_{score}'."""
        cv = _cv(id="ref1")
        result = score(cv, org_verified=True)
        assert result["audit_ref"] == f"audit_ref1_{result['score']}"

    def test_signals_list_populated_for_high_signals(self):
        """Signals above 0.3 appear in the signals list."""
        cv = _cv(id="sig1", urgency_pressure=0.5, impersonation=0.4)
        result = score(cv, org_verified=False)
        assert any("urgency" in s for s in result["signals"])
        assert any("impersonation" in s for s in result["signals"])

    def test_signals_list_empty_for_zero_signals(self):
        """All signals 0.0, no org_verified → empty signals list."""
        cv = _cv(id="nosig1")
        result = score(cv, org_verified=False)
        assert result["signals"] == []

    def test_result_id_matches_input_id(self):
        """TrustResult.id matches the ConfidenceVector.id."""
        cv = _cv(id="myid")
        result = score(cv)
        assert result["id"] == "myid"


# ---------------------------------------------------------------------------
# C3 — Audit log file creation
# ---------------------------------------------------------------------------

class TestAuditLog:
    def test_audit_log_created_after_scoring(self, tmp_path, monkeypatch):
        """Audit log file is created after scoring."""
        fake_log = tmp_path / "audit_log.jsonl"
        import core.gate3_scorer as _mod
        monkeypatch.setattr(_mod, "_AUDIT_LOG", fake_log)

        cv = _cv(id="audit_test")
        score(cv, org_verified=False)

        assert fake_log.exists(), "audit_log.jsonl was not created"

    def test_audit_log_contains_valid_json(self, tmp_path, monkeypatch):
        """Each line in the audit log is valid JSON with expected keys."""
        fake_log = tmp_path / "audit_log.jsonl"
        import core.gate3_scorer as _mod
        monkeypatch.setattr(_mod, "_AUDIT_LOG", fake_log)

        cv = _cv(id="json_test")
        result = score(cv, org_verified=True)

        lines = fake_log.read_text(encoding="utf-8").strip().splitlines()
        assert len(lines) == 1
        record = json.loads(lines[0])
        assert record["id"] == "json_test"
        assert record["score"] == result["score"]
        assert record["hard_floored"] == result["hard_floored"]
        assert record["audit_ref"] == result["audit_ref"]
        assert "signals" in record

    def test_audit_log_appends_multiple_scores(self, tmp_path, monkeypatch):
        """Multiple calls append multiple lines."""
        fake_log = tmp_path / "audit_log.jsonl"
        import core.gate3_scorer as _mod
        monkeypatch.setattr(_mod, "_AUDIT_LOG", fake_log)

        score(_cv(id="line1"), org_verified=False)
        score(_cv(id="line2"), org_verified=True)

        lines = fake_log.read_text(encoding="utf-8").strip().splitlines()
        assert len(lines) == 2
        ids = [json.loads(l)["id"] for l in lines]
        assert ids == ["line1", "line2"]


class TestV2TrustResultInspection:
    def test_trust_result_includes_checks_explanation_breakdown_and_note(self, tmp_path, monkeypatch):
        import core.gate3_scorer as _mod
        monkeypatch.setattr(_mod, "_AUDIT_LOG", tmp_path / "audit_log.jsonl")

        gate1_checks = [
            {"name": "PII Redaction", "status": "PASS", "detail": "Sanitized"},
            {"name": "Verified Org Registry", "status": "PASS", "detail": "Matched GHCF"},
        ]
        cv = _cv(id="v2_legit", urgency_pressure=0.1, impersonation=0.0, geo_implausible=0.0, template_match=0.1)
        result = score(
            cv,
            org_verified=True,
            red_flags=[],
            checks=gate1_checks,
            live_lookup_note="WHOIS lookup unavailable (timed out or blocked); scored using domain & content rules.",
        )

        assert result["live_lookup_note"].startswith("WHOIS lookup unavailable")
        assert isinstance(result["explanation"], str) and len(result["explanation"]) > 0
        assert "score_breakdown" in result
        breakdown = result["score_breakdown"]
        assert breakdown["raw_score"] == result["score"]
        assert breakdown["final_score"] == result["score"]
        assert breakdown["hard_floored"] is False
        assert breakdown["components"]["org_verified"] == 20

        by_name = {row["name"]: row for row in result["checks"]}
        assert by_name["PII Redaction"]["status"] == "PASS"
        assert by_name["Verified Org Registry"]["status"] == "PASS"
        assert by_name["AI Risk Assessment"]["status"] == "PASS"
        assert by_name["Policy Floor"]["status"] == "PASS"
        # Input list must not be mutated
        assert len(gate1_checks) == 2

    def test_gate2_explanation_forwarded_when_present(self, tmp_path, monkeypatch):
        import core.gate3_scorer as _mod
        monkeypatch.setattr(_mod, "_AUDIT_LOG", tmp_path / "audit_log.jsonl")

        cv = _cv(id="v2_expl", urgency_pressure=0.5, impersonation=0.4)
        cv["explanation"] = "Custom Granite explanation: moderate urgency detected."
        result = score(cv, org_verified=False)

        assert result["explanation"] == "Custom Granite explanation: moderate urgency detected."
        by_name = {row["name"]: row for row in result["checks"]}
        assert by_name["AI Risk Assessment"]["status"] == "WARN"
        assert by_name["Policy Floor"]["status"] == "PASS"

    def test_hard_floor_sets_policy_floor_and_ai_fail_checks(self, tmp_path, monkeypatch):
        import core.gate3_scorer as _mod
        monkeypatch.setattr(_mod, "_AUDIT_LOG", tmp_path / "audit_log.jsonl")

        cv = _cv(id="v2_scam", urgency_pressure=0.95, impersonation=0.90)
        result = score(
            cv,
            org_verified=False,
            red_flags=["(code) personal/untraceable payment method"],
        )

        assert result["hard_floored"] is True
        assert result["score"] <= 30
        by_name = {row["name"]: row for row in result["checks"]}
        assert by_name["AI Risk Assessment"]["status"] == "FAIL"
        assert by_name["Policy Floor"]["status"] == "FAIL"
        assert "personal/untraceable payment method" in result["explanation"]
