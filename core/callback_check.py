from __future__ import annotations
import json
import re
from pathlib import Path

_DATA = Path(__file__).resolve().parent.parent / "data"
_PHONE_RE = re.compile(r"\+?1?[\s.-]?\(?(\d{3})\)?[\s.-]?(\d{3})[\s.-]?(\d{4})")

def find_phone_numbers(text: str) -> list[str]:
    """Return unique 10-digit strings (area+exchange+line joined) in order of appearance,
    skipping any whose area code is "900"."""
    matches = _PHONE_RE.findall(text)
    numbers = {f"{a}{e}{l}" for a, e, l in matches if a != "900"}
    return list(numbers)

def official_numbers() -> dict[str, str]:
    """Map 10-digit number -> name, built from data/sites.json (each site's "phone" and "name")
    and data/verified_orgs.json (optional "phone" or "phones" fields and "name"). Normalise by
    keeping digits only and taking the last 10 digits; skip entries with fewer than 10 digits.
    Read files with encoding="utf-8"; on any error for a file, skip that file."""
    official = {}
    for file_path in (_DATA / "sites.json", _DATA / "verified_orgs.json"):
        try:
            with file_path.open(encoding="utf-8") as f:
                data = json.load(f)
        except Exception:
            continue
        for entry in data:
            name = entry.get("name")
            if not name:
                continue
            phone = entry.get("phone") or entry.get("phones")
            if not phone:
                continue
            digits = re.sub(r"\D", "", str(phone))[-10:]
            if len(digits) == 10:
                official[digits] = name
    return official

CAUTION_SIGNAL = "(code) asks you to call or text a number that is not on a verified list"
CAUTION_ADVICE = ("Before calling, check whether the sender is in your contacts, and look the number up on the "
                  "organisation's official website instead of using the one in the message.")

def apply_callback_caution(result: dict, raw_text: str) -> dict:
    """Return a copy of result with a callback-number caution applied when the message has an unverified phone number."""
    result = dict(result)
    result["signals"] = list(result.get("signals") or [])
    numbers = find_phone_numbers(raw_text or "")
    if not numbers:
        return result
    official = official_numbers()
    unknown = [n for n in numbers if n not in official]
    known = [official[n] for n in numbers if n in official]
    checks = list(result.get("checks", []))
    if known:
        checks.append({
            "name": "Callback Number",
            "status": "PASS",
            "detail": f"Matches the official number of: {', '.join(known)}"
        })
    if unknown and not result.get("unverified"):
        score = int(result.get("score", 0))
        if score > 30:
            result["score"] = max(31, score - 15)
        if CAUTION_SIGNAL not in result["signals"]:
            result["signals"].append(CAUTION_SIGNAL)
        checks.append({
            "name": "Callback Number",
            "status": "WARN",
            "detail": f"{len(unknown)} number(s) in the message are not on a verified list. Do not call numbers from unsolicited messages."
        })
        recommendation = str(result.get("recommendation", "")).strip()
        result["recommendation"] = (recommendation + " " + CAUTION_ADVICE).strip()
        result["callback_caution"] = True
    result["checks"] = checks
    return result
