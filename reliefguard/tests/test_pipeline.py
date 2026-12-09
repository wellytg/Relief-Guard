"""
tests/test_pipeline.py — Wave 2 integration tests (I4 + I5)

I4: Smoke test — all 10 demo items produce a valid TrustResult.
I5: Fail-closed test — gate1_error=True forces unverified=True, score=0.
"""

import json
import pathlib
import pytest

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

_DEMO_PATH = pathlib.Path(__file__).parent.parent / "data" / "demo_inputs.json"


def _load_demo() -> list:
    with open(_DEMO_PATH, encoding="utf-8") as fh:
        return json.load(fh)


# ---------------------------------------------------------------------------
# I4 — Full smoke test: all 10 demo items
# ---------------------------------------------------------------------------

class TestSmokeAllDemoItems:
    """
    Run pipeline.run() on every demo item.
    Checks:
      1. Result is a valid TrustResult (all required keys present, correct types)
      2. Score is an int in 0–100
      3. recommendation is a non-empty string
      4. audit_ref is a non-empty string
      5. Score falls within expected_score_range IF the cache has real Granite scores
         (the range check is SKIPPED when unverified=True — cache has 0.5 defaults
         due to missing API key in CI; we still verify structural correctness)
    """

    @pytest.fixture(scope="class")
    def demo_items(self):
        return _load_demo()

    @pytest.fixture(scope="class")
    def results(self, demo_items):
        from core.pipeline import run
        from core.schema import RawInput
        return {
            item["id"]: run(RawInput(id=item["id"], text=item["text"], url=item.get("url")))
            for item in demo_items
        }

    def test_all_items_return_trust_result(self, demo_items, results):
        required_keys = {"id", "score", "hard_floored", "signals", "recommendation", "audit_ref", "unverified"}
        for item in demo_items:
            result = results[item["id"]]
            assert required_keys.issubset(result.keys()), (
                f"{item['id']}: missing keys {required_keys - set(result.keys())}"
            )

    def test_score_is_int_in_range(self, demo_items, results):
        for item in demo_items:
            score = results[item["id"]]["score"]
            assert isinstance(score, int), f"{item['id']}: score is not int"
            assert 0 <= score <= 100, f"{item['id']}: score {score} out of 0-100"

    def test_recommendation_is_nonempty(self, demo_items, results):
        for item in demo_items:
            rec = results[item["id"]]["recommendation"]
            assert isinstance(rec, str) and len(rec) > 0, f"{item['id']}: bad recommendation"

    def test_audit_ref_is_nonempty(self, demo_items, results):
        for item in demo_items:
            ref = results[item["id"]]["audit_ref"]
            assert isinstance(ref, str) and len(ref) > 0, f"{item['id']}: bad audit_ref"

    def test_id_preserved(self, demo_items, results):
        for item in demo_items:
            assert results[item["id"]]["id"] == item["id"]

    def test_signals_is_list(self, demo_items, results):
        for item in demo_items:
            signals = results[item["id"]]["signals"]
            assert isinstance(signals, list), f"{item['id']}: signals is not a list"

    @pytest.mark.parametrize("item", _load_demo())
    def test_score_in_expected_range_when_verified(self, item, results):
        """
        Score range check only runs when the result is not unverified.
        When no WATSONX creds are available the cache holds 0.5 defaults which
        produce mid-range scores; we skip the range assertion in that case to
        avoid false failures in CI.
        """
        result = results[item["id"]]
        if result["unverified"]:
            pytest.skip(f"{item['id']}: unverified result — Granite scores unavailable")
        lo, hi = item["expected_score_range"]
        score = result["score"]
        assert lo <= score <= hi, (
            f"{item['id']}: score {score} outside expected range [{lo}, {hi}]"
        )


# ---------------------------------------------------------------------------
# I5 — Fail-closed test: gate1_error propagates correctly
# ---------------------------------------------------------------------------

class TestFailClosed:
    """
    Force gate1_error=True by patching gate1.extract and verify pipeline
    returns an unverified TrustResult with score=0 and the standard
    fail-closed recommendation.
    """

    def test_gate1_error_returns_unverified(self, monkeypatch):
        from core import pipeline, gate1_extractor as gate1
        from core.schema import SignalBundle

        def _broken_extract(raw):
            # Return a SignalBundle with gate1_error=True
            return SignalBundle(
                id=raw.get("id", "test"),
                clean_text="",
                domain_age_days=None,
                redirects_to=None,
                org_name=None,
                org_verified=False,
                phone_present=False,
                qr_destination=None,
                gate1_error=True,
            )

        monkeypatch.setattr(gate1, "extract", _broken_extract)

        from core.schema import RawInput
        raw = RawInput(id="test_fail", text="some message", url=None)
        result = pipeline.run(raw)

        assert result["unverified"] is True, "Expected unverified=True on gate1_error"
        assert result["score"] == 0, f"Expected score=0, got {result['score']}"
        assert "caution" in result["recommendation"].lower(), (
            "Expected fail-closed recommendation to mention caution"
        )

    def test_gate1_exception_returns_unverified(self, monkeypatch):
        from core import pipeline, gate1_extractor as gate1

        def _exploding_extract(raw):
            raise RuntimeError("Simulated Gate 1 failure")

        monkeypatch.setattr(gate1, "extract", _exploding_extract)

        from core.schema import RawInput
        raw = RawInput(id="test_explode", text="some message", url=None)
        result = pipeline.run(raw)

        assert result["unverified"] is True
        assert result["score"] == 0

    def test_gate2_error_propagates_unverified(self, monkeypatch):
        """gate2_error=True should not block scoring but set unverified=True."""
        from core import pipeline, gate2_model as gate2
        from core.schema import ConfidenceVector

        def _error_score(bundle):
            return ConfidenceVector(
                id=bundle["id"],
                urgency_pressure=0.5,
                impersonation=0.5,
                geo_implausible=0.5,
                template_match=0.5,
                gate2_error=True,
                from_cache=False,
            )

        monkeypatch.setattr(gate2, "score", _error_score)

        from core.schema import RawInput
        raw = RawInput(id="test_gate2err", text="Flood victims need food and shelter.", url=None)
        result = pipeline.run(raw)

        assert result["unverified"] is True, "Expected unverified=True when gate2_error=True"
        # Score should still be computed (not forced to 0 by gate2 alone)
        assert isinstance(result["score"], int)
        assert 0 <= result["score"] <= 100
