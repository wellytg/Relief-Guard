from __future__ import annotations
import json, re
from pathlib import Path

_DATA = Path(__file__).resolve().parent.parent / "data" / "scam_archive.json"

ARCHIVE_SIGNAL_PREFIX = "(code) matches a reported scam in the demo archive (simulated data)"


def load_archive() -> list[dict]:
    """Return the archive entries; [] on any error."""
    try:
        with open(_DATA, encoding="utf-8") as f:
            data = json.load(f)
        return data.get("entries", [])
    except Exception:
        return []


def find_matches(raw_text: str, url: str | None = None) -> list[dict]:
    """Return archive entries found in the message or link, in archive order."""
    text = f"{url or ''} {raw_text or ''}".lower()
    digits_only_numbers = set(
        m.group(1) + m.group(2) + m.group(3)
        for m in re.finditer(r"\+?1?[\s.-]?\(?(\d{3})\)?[\s.-]?(\d{3})[\s.-]?(\d{4})", text)
    )
    handles = set(re.findall(r"[$@]?([a-z0-9_.-]{4,})", text))
    matches = []
    seen_ids = set()
    for entry in load_archive():
        v = str(entry.get("value", "")).lower()
        kind = entry.get("kind", "").lower()
        if kind == "phone" and v in digits_only_numbers:
            if entry["id"] not in seen_ids:
                matches.append(entry)
                seen_ids.add(entry["id"])
        elif kind == "domain":
            if re.search(r"(?<![a-z0-9-])" + re.escape(v) + r"(?![a-z0-9-])", text):
                if entry["id"] not in seen_ids:
                    matches.append(entry)
                    seen_ids.add(entry["id"])
        elif kind == "handle":
            if v in handles or re.search(r"(?<![a-z0-9_])" + re.escape(v) + r"(?![a-z0-9_])", text):
                if entry["id"] not in seen_ids:
                    matches.append(entry)
                    seen_ids.add(entry["id"])
    return matches


def apply_archive_match(result: dict, raw_text: str, url: str | None = None) -> dict:
    """Return a copy of result with archive matches applied (hard red flag, score capped at 30)."""
    result = dict(result)
    result["signals"] = list(result.get("signals") or [])
    result["checks"] = list(result.get("checks") or [])
    matches = find_matches(raw_text, url)
    if matches:
        result["score"] = min(int(result.get("score", 0)), 30)
        ids = ", ".join(m["id"] for m in matches)
        sig = f"{ARCHIVE_SIGNAL_PREFIX}: {ids}"
        if sig not in result["signals"]:
            result["signals"].insert(0, sig)
        for m in matches:
            result["checks"].append(
                {"name": "Scam Archive", "status": "FAIL", "detail": f'{m["id"]}: {m["summary"]}'}
            )
        result["archive_matches"] = [m["id"] for m in matches]
    else:
        result["checks"].append(
            {"name": "Scam Archive", "status": "PASS", "detail": "No match in the demo archive of reported scams (simulated data)."}
        )
    return result
