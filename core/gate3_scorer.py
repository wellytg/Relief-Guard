# core/gate3_scorer.py — Track C (Wave 1)
import json
import os
from pathlib import Path
from typing import List

from core.schema import ConfidenceVector, TrustResult

# Path for the audit log — relative to this file's package root
_AUDIT_LOG = Path(__file__).parent.parent / "data" / "audit_log.jsonl"

# Signal weights (sum = 100 when all signals are 0.0 and org_verified=True)
_WEIGHTS = {
    "urgency_pressure": 20,
    "impersonation": 25,
    "geo_implausible": 15,
    "template_match": 20,
}
_ORG_VERIFIED_WEIGHT = 20

# Any single signal above this threshold triggers the hard floor
_HARD_FLOOR_THRESHOLD = 0.85
_HARD_FLOOR_CAP = 30

# Signal labels for the human-readable signals list (triggers when signal > 0.3)
# A2: Granite-sourced signals are prefixed "(Granite) ..."
_SIGNAL_LABELS = {
    "urgency_pressure": "(Granite) urgency pressure language detected",
    "impersonation": "(Granite) impersonation of known organisation detected",
    "geo_implausible": "(Granite) geographically implausible request detected",
    "template_match": "(Granite) known scam template match detected",
}

_SIGNAL_THRESHOLD = 0.3


def _compute_score(cv: ConfidenceVector, org_verified: bool) -> int:
    """C1 — weighted scoring formula. Returns raw 0–100 int (before floor)."""
    raw = (
        (1 - cv["urgency_pressure"]) * _WEIGHTS["urgency_pressure"]
        + (1 - cv["impersonation"]) * _WEIGHTS["impersonation"]
        + (1 - cv["geo_implausible"]) * _WEIGHTS["geo_implausible"]
        + (1 - cv["template_match"]) * _WEIGHTS["template_match"]
        + (1 if org_verified else 0) * _ORG_VERIFIED_WEIGHT
    )
    return max(0, min(100, round(raw)))


def _apply_hard_floor(
    raw_score: int,
    cv: ConfidenceVector,
    red_flags: List[str] | None = None,
    org_verified: bool = False,
) -> tuple[int, bool]:
    """
    C2 — cap score at 30 if:
      - any Gate 1 red_flag is present, OR
      - urgency_pressure > threshold AND org is not verified, OR
      - impersonation, geo_implausible, or template_match > threshold (regardless of org).
    The urgency hard floor does not apply when org_verified is True.
    """
    if red_flags is None:
        red_flags = []

    # Red flags always cap (computed from code, not Granite)
    if red_flags:
        return min(raw_score, _HARD_FLOOR_CAP), True

    # urgency hard floor — skipped for verified orgs
    if not org_verified and cv["urgency_pressure"] > _HARD_FLOOR_THRESHOLD:
        return min(raw_score, _HARD_FLOOR_CAP), True

    # Other Granite signals apply regardless of org verification
    if any(
        cv[signal] > _HARD_FLOOR_THRESHOLD
        for signal in ("impersonation", "geo_implausible", "template_match")
    ):
        return min(raw_score, _HARD_FLOOR_CAP), True

    return raw_score, False


def _get_recommendation(score: int) -> str:
    """C4 — map score to plain-English action band."""
    if score <= 30:
        return (
            "Do not engage. This matches known scam patterns. "
            "Report to consumer protection agency."
        )
    if score <= 60:
        return (
            "Treat with caution. Verify organisation independently "
            "before donating or sharing."
        )
    return "Organisation appears legitimate. Proceed with normal caution."


def _write_audit_log(result: TrustResult) -> None:
    """C3 — append a JSON line to data/audit_log.jsonl (no PII)."""
    _AUDIT_LOG.parent.mkdir(parents=True, exist_ok=True)
    record = {
        "id": result["id"],
        "score": result["score"],
        "hard_floored": result["hard_floored"],
        "signals": result["signals"],
        "audit_ref": result["audit_ref"],
    }
    with open(_AUDIT_LOG, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(record) + "\n")


def score(
    cv: ConfidenceVector,
    org_verified: bool = False,
    red_flags: List[str] | None = None,
) -> TrustResult:
    """C5 — main entry point: ConfidenceVector → TrustResult."""
    if red_flags is None:
        red_flags = []

    # C1 — weighted score
    raw = _compute_score(cv, org_verified)

    # C2 — hard floor (red flags + Granite floor, skipped for verified orgs)
    final_score, hard_floored = _apply_hard_floor(raw, cv, red_flags, org_verified)

    # A2: Granite signals prefixed "(Granite) ..." (from _SIGNAL_LABELS)
    granite_signals = [
        label
        for signal, label in _SIGNAL_LABELS.items()
        if cv[signal] > _SIGNAL_THRESHOLD  # type: ignore[literal-required]
    ]
    # Verified org signal (code-level, not Granite)
    if org_verified:
        signals = red_flags + ["(code) verified organisation on its own domain"] + granite_signals
    else:
        signals = red_flags + granite_signals

    # C4 — recommendation
    recommendation = _get_recommendation(final_score)

    audit_ref = f"audit_{cv['id']}_{final_score}"

    result: TrustResult = {
        "id": cv["id"],
        "score": final_score,
        "hard_floored": hard_floored,
        "signals": signals,
        "recommendation": recommendation,
        "audit_ref": audit_ref,
        "unverified": cv["gate2_error"],
    }

    # C3 — audit log
    _write_audit_log(result)

    return result
