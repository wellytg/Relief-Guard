"""
core/pipeline.py — Wave 2 I1
Chains Gate 1 → Gate 2 → Gate 3 with fail-closed error handling.
"""

from core.schema import RawInput, TrustResult
import core.gate1_extractor as gate1
import core.gate2_model as gate2
import core.gate3_scorer as gate3

# Sentinel TrustResult returned when any gate signals an error.
_UNVERIFIED: TrustResult = {
    "id": "unknown",
    "score": 0,
    "hard_floored": False,
    "signals": [],
    "recommendation": "Could not verify — treat with caution.",
    "audit_ref": "audit_error",
    "unverified": True,
    "checks": [],
    "explanation": "Could not verify — an internal pipeline error occurred.",
    "score_breakdown": {},
    "live_lookup_note": None,
}


def _unverified_result(item_id: str) -> TrustResult:
    """Return a fail-closed TrustResult for the given item id."""
    return {
        **_UNVERIFIED,
        "id": item_id,
        "audit_ref": f"audit_{item_id}_error",
        "checks": [],
        "score_breakdown": {},
    }


def run(raw: RawInput) -> TrustResult:
    """
    Run the full three-gate pipeline on a single RawInput.

    Fail-closed contract:
      - Gate 1 error  → return unverified immediately (no PII forwarded)
      - Gate 2 error  → gate3 still runs but TrustResult.unverified = True
      - Any unhandled exception → return unverified result

    Returns:
        TrustResult with score 0–100, signals, recommendation, and audit_ref.
    """
    item_id = raw.get("id", "live")

    try:
        # --- Gate 1 ---
        bundle = gate1.extract(raw)
        if bundle["gate1_error"]:
            return _unverified_result(item_id)

        # --- Gate 2 ---
        cv = gate2.score(bundle)
        # gate2_error is propagated through cv into gate3 → TrustResult.unverified

        # --- Gate 3 ---
        result = gate3.score(
            cv,
            org_verified=bundle["org_verified"],
            red_flags=bundle.get("red_flags") or [],
            checks=bundle.get("checks"),
            live_lookup_note=bundle.get("live_lookup_note"),
        )
        # Deterministic callback-number caution (raw text, before any PII stripping)
        from core.callback_check import apply_callback_caution
        result = apply_callback_caution(dict(result), raw.get("text") or "")  # type: ignore[assignment]
        from core.link_check import apply_link_caution
        result = apply_link_caution(result, raw.get("text") or "", raw.get("url"))  # type: ignore[assignment]
        from core.scam_archive import apply_archive_match
        result = apply_archive_match(result, raw.get("text") or "", raw.get("url"))  # type: ignore[assignment]
        result = gate3.refresh_recommendation(result)  # type: ignore[assignment]
        return result

    except Exception:  # noqa: BLE001
        return _unverified_result(item_id)


def run_batch(items: list[RawInput]) -> list[TrustResult]:
    """Run pipeline.run() over a list of RawInputs."""
    return [run(item) for item in items]
