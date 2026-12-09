# core/gate3_scorer.py — Track C (Wave 1)
import json
import os
from pathlib import Path
from typing import List, Optional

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


def _build_score_breakdown(
    cv: ConfidenceVector,
    org_verified: bool,
    raw_score: int,
    final_score: int,
    hard_floored: bool,
    red_flags: List[str],
) -> dict:
    """Return transparent component-by-component breakdown of the trust score."""
    components = {
        "urgency_pressure": round((1 - cv["urgency_pressure"]) * _WEIGHTS["urgency_pressure"], 2),
        "impersonation": round((1 - cv["impersonation"]) * _WEIGHTS["impersonation"], 2),
        "geo_implausible": round((1 - cv["geo_implausible"]) * _WEIGHTS["geo_implausible"], 2),
        "template_match": round((1 - cv["template_match"]) * _WEIGHTS["template_match"], 2),
        "org_verified": _ORG_VERIFIED_WEIGHT if org_verified else 0,
    }
    return {
        "raw_score": raw_score,
        "final_score": final_score,
        "hard_floored": hard_floored,
        "hard_floor_cap": _HARD_FLOOR_CAP if hard_floored else None,
        "red_flag_count": len(red_flags),
        "components": components,
        "weights": {**_WEIGHTS, "org_verified": _ORG_VERIFIED_WEIGHT},
        "signals": {
            "urgency_pressure": cv["urgency_pressure"],
            "impersonation": cv["impersonation"],
            "geo_implausible": cv["geo_implausible"],
            "template_match": cv["template_match"],
            "org_verified": org_verified,
        },
    }


def _build_gate2_gate3_checks(
    cv: ConfidenceVector,
    org_verified: bool,
    red_flags: List[str],
    hard_floored: bool,
) -> List[dict]:
    """Build structured check rows for Gate 2 AI assessment and Gate 3 policy floor."""
    rows: List[dict] = []

    if cv["gate2_error"]:
        rows.append({
            "name": "AI Risk Assessment",
            "status": "WARN",
            "detail": "AI model unavailable; conservative fail-closed defaults (0.5) applied",
        })
    else:
        elevated = [
            f"{name} ({cv[name]:.2f})"  # type: ignore[literal-required]
            for name in ("urgency_pressure", "impersonation", "geo_implausible", "template_match")
            if cv[name] > _SIGNAL_THRESHOLD  # type: ignore[literal-required]
        ]
        severe_ai = (
            any(
                cv[s] > _HARD_FLOOR_THRESHOLD  # type: ignore[literal-required]
                for s in ("impersonation", "geo_implausible", "template_match")
            )
            or (not org_verified and cv["urgency_pressure"] > _HARD_FLOOR_THRESHOLD)
        )
        if severe_ai:
            rows.append({
                "name": "AI Risk Assessment",
                "status": "FAIL",
                "detail": f"High AI risk threshold exceeded: {', '.join(elevated)}",
            })
        elif elevated:
            rows.append({
                "name": "AI Risk Assessment",
                "status": "WARN",
                "detail": f"Moderate AI risk signals: {', '.join(elevated)}",
            })
        else:
            rows.append({
                "name": "AI Risk Assessment",
                "status": "PASS",
                "detail": "All AI risk signals within safe thresholds",
            })

    if hard_floored:
        reasons: List[str] = []
        if red_flags:
            reasons.append(f"{len(red_flags)} code red flag(s)")
        if not org_verified and cv["urgency_pressure"] > _HARD_FLOOR_THRESHOLD:
            reasons.append("high urgency on unverified org")
        for sig in ("impersonation", "geo_implausible", "template_match"):
            if cv[sig] > _HARD_FLOOR_THRESHOLD:  # type: ignore[literal-required]
                reasons.append(f"{sig} > {_HARD_FLOOR_THRESHOLD}")
        rows.append({
            "name": "Policy Floor",
            "status": "FAIL",
            "detail": f"Score capped at {_HARD_FLOOR_CAP} due to {', '.join(reasons) or 'policy rule'}",
        })
    else:
        rows.append({
            "name": "Policy Floor",
            "status": "PASS",
            "detail": "No hard-floor policy cap triggered",
        })

    return rows


def _build_fallback_explanation(
    cv: ConfidenceVector,
    org_verified: bool,
    red_flags: List[str],
    granite_signals: List[str],
    final_score: int,
    hard_floored: bool,
) -> str:
    """Build a concise plain-English explanation when Gate 2 did not supply one."""
    if hard_floored or final_score <= 30:
        verdict = f"Flagged as high risk / likely scam (score {final_score}/100"
        verdict += f", capped at {_HARD_FLOOR_CAP})." if hard_floored else ")."
    elif final_score <= 60:
        verdict = f"Marked as suspicious (score {final_score}/100) — verify independently."
    else:
        verdict = f"Likely legitimate (score {final_score}/100)."

    parts = [verdict]
    if red_flags:
        cleaned_flags = [f.replace("(code) ", "") for f in red_flags[:3]]
        parts.append(f"Code checks flagged: {'; '.join(cleaned_flags)}.")
    elif org_verified:
        parts.append("Verified organisation matched on its official domain.")
    else:
        parts.append("Organisation is not in the verified registry.")

    if granite_signals:
        cleaned_ai = [s.replace("(Granite) ", "") for s in granite_signals[:3]]
        parts.append(f"AI signals noted: {'; '.join(cleaned_ai)}.")
    elif not cv["gate2_error"]:
        parts.append("No elevated AI risk signals detected.")

    if cv["gate2_error"]:
        parts.append("AI model was unavailable, so conservative fallback defaults were used.")

    return " ".join(parts)


def score(
    cv: ConfidenceVector,
    org_verified: bool = False,
    red_flags: List[str] | None = None,
    checks: List[dict] | None = None,
    live_lookup_note: Optional[str] = None,
) -> TrustResult:
    """C5 — main entry point: ConfidenceVector → TrustResult."""
    if red_flags is None:
        red_flags = []

    # C1 — weighted score
    raw = _compute_score(cv, org_verified)

    # C2 — hard floor (red flags + Granite floor, skipped for verified orgs)
    final_score, hard_floored = _apply_hard_floor(raw, cv, red_flags, org_verified)

    # A2: Granite signals prefixed "(Granite) ..." (from _SIGNAL_LABELS)
    # If gate2_error is true, Granite never ran, so show no signals
    granite_signals = (
        [] if cv["gate2_error"] else [
            label
            for signal, label in _SIGNAL_LABELS.items()
            if cv[signal] > _SIGNAL_THRESHOLD  # type: ignore[literal-required]
        ]
    )
    # Verified org signal (code-level, not Granite)
    if org_verified:
        signals = red_flags + ["(code) verified organisation on its own domain"] + granite_signals
    else:
        signals = red_flags + granite_signals

    # C4 — recommendation
    recommendation = _get_recommendation(final_score)

    audit_ref = f"audit_{cv['id']}_{final_score}"

    merged_checks = list(checks) if checks else []
    merged_checks.extend(_build_gate2_gate3_checks(cv, org_verified, red_flags, hard_floored))

    gate2_explanation = (cv.get("explanation") or "").strip()
    explanation = gate2_explanation or _build_fallback_explanation(
        cv=cv,
        org_verified=org_verified,
        red_flags=red_flags,
        granite_signals=granite_signals,
        final_score=final_score,
        hard_floored=hard_floored,
    )

    score_breakdown = _build_score_breakdown(
        cv=cv,
        org_verified=org_verified,
        raw_score=raw,
        final_score=final_score,
        hard_floored=hard_floored,
        red_flags=red_flags,
    )

    result: TrustResult = {
        "id": cv["id"],
        "score": final_score,
        "hard_floored": hard_floored,
        "signals": signals,
        "recommendation": recommendation,
        "audit_ref": audit_ref,
        "unverified": cv["gate2_error"],
        "checks": merged_checks,
        "explanation": explanation,
        "score_breakdown": score_breakdown,
        "live_lookup_note": live_lookup_note,
    }

    # C3 — audit log
    _write_audit_log(result)

    return result

def refresh_recommendation(result: dict) -> dict:
    """Return a copy of result whose leading band sentence matches its final score (later checks may have changed the score)."""
    result = dict(result)
    rec = str(result.get("recommendation") or "")
    bands = [_get_recommendation(s) for s in (0, 50, 100)]
    new_band = _get_recommendation(int(result.get("score", 0)))
    for band in bands:
        if rec.startswith(band):
            result["recommendation"] = new_band + rec[len(band):]
            break
    return result
