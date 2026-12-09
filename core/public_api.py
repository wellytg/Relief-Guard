from __future__ import annotations

def check_message(text: str, url: str = "", in_contacts: str = "Not sure") -> dict:
    """Check one message and return a JSON-safe verdict.

    This function uses the same three-gate pipeline and deterministic checks as the web app.
    The text is not stored. Returns plain JSON-safe data.
    """
    from core.input_check import check_input
    from core.pipeline import run
    from core.sender_check import apply_sender_context
    from core.scam_types import classify, next_steps

    chk = check_input(text or "", url or "")
    if not chk["ok"]:
        return {"assessed": False, "reason": chk["reason"]}

    import hashlib
    item_id = "live_api_" + hashlib.sha256(f"{chk['text']}|{url}".encode("utf-8")).hexdigest()[:12]
    result = run({"id": item_id, "text": chk["text"], "url": (url or None)})
    result = apply_sender_context(dict(result), in_contacts)

    score = int(result.get("score", 0))
    hard_floored = bool(result.get("hard_floored"))
    verdict = "SCAM" if (hard_floored or score <= 30) else ("SUSPICIOUS" if score <= 60 else "LIKELY LEGITIMATE")
    types = classify(chk["text"], url or "", list(result.get("signals") or []), score)

    return {
        "assessed": True,
        "score": score,
        "verdict": verdict,
        "unverified": bool(result.get("unverified")),
        "scam_types": [t["label"] for t in types],
        "next_steps": next_steps(types),
        "signals": [str(s) for s in (result.get("signals") or [])],
        "recommendation": str(result.get("recommendation") or ""),
        "report_links": ["https://reportfraud.ftc.gov/", "https://www.justice.gov/disaster-fraud"],
    }
