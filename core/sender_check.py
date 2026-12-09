from __future__ import annotations

NOT_IN_CONTACTS_SIGNAL = "(you) the sender is not in your contacts"

def apply_sender_context(result: dict, in_contacts: str | None) -> dict:
    """Return a copy of result adjusted for the user's answer about the sender.

    The answer is never stored.
    """
    result = dict(result); result["signals"] = list(result.get("signals") or []); checks = list(result.get("checks") or [])
    answer = (in_contacts or "Not sure").strip().lower()
    if answer == "no" and not result.get("unverified"):
        score = int(result.get("score", 0)); 
        if score > 30: result["score"] = max(31, score - 10)
        if NOT_IN_CONTACTS_SIGNAL not in result.get("signals", []):
            result["signals"].append(NOT_IN_CONTACTS_SIGNAL)
        checks.append({
            "name": "Sender",
            "status": "WARN",
            "detail": "Not in your contacts. Unknown senders are the most common source of disaster scams."
        })
        result["recommendation"] = (str(result.get("recommendation") or "").strip() + 
            " Do not reply to or call an unknown sender; contact the organisation through its official website."
        ).strip()
    elif answer == "yes":
        checks.append({
            "name": "Sender",
            "status": "INFO",
            "detail": "In your contacts. Contacts can be hacked or spoofed: if they ask for money or details, call them back on a number you already have."
        })
    else:
        checks.append({
            "name": "Sender",
            "status": "INFO",
            "detail": "Not sure who sent it? Treat it as unknown until you can confirm."
        })
    result["checks"] = checks
    from core.gate3_scorer import refresh_recommendation
    return refresh_recommendation(result)
