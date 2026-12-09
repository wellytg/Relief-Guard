from __future__ import annotations
import ipaddress
import json
from pathlib import Path
import tldextract

_EXTRACT = tldextract.TLDExtract(suffix_list_urls=(), cache_dir=None)

_DATA = Path(__file__).resolve().parent.parent / "data"

OFFICIAL_DOMAINS: tuple[str, ...] = (
    "fema.gov",
    "disasterassistance.gov",
    "ready.gov",
    "weather.gov",
    "noaa.gov",
    "redcross.org",
    "211.org",
    "salvationarmyusa.org",
    "usa.gov",
    "ftc.gov",
    "consumer.ftc.gov",
    "irs.gov",
)

RISKY_SUFFIXES: tuple[str, ...] = (
    "xyz",
    "top",
    "click",
    "live",
    "site",
    "online",
    "buzz",
    "icu",
    "shop",
    "rest",
    "monster",
    "cfd",
    "sbs",
    "lol",
)


def trusted_domains() -> set[str]:
    """Return OFFICIAL_DOMAINS plus every "domain" value (lowercased) in data/verified_orgs.json (encoding utf-8; ignore errors -> just OFFICIAL_DOMAINS)."""
    try:
        with open(_DATA / "verified_orgs.json", encoding="utf-8") as f:
            verified = json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return set(OFFICIAL_DOMAINS)
    if not isinstance(verified, list):
        return set(OFFICIAL_DOMAINS)
    return set(OFFICIAL_DOMAINS) | {str(o["domain"]).lower() for o in verified if isinstance(o, dict) and o.get("domain")}


def _edit_distance(a: str, b: str) -> int:
    """Classic Levenshtein distance with a two-row dynamic programming table."""
    if len(a) < len(b):
        return _edit_distance(b, a)
    if not b:
        return len(a)
    prev_row = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur_row = [i]
        for j, cb in enumerate(b, 1):
            cur_row.append(
                min(
                    prev_row[j] + 1,
                    cur_row[j - 1] + 1,
                    prev_row[j - 1] + (ca != cb),
                )
            )
        prev_row = cur_row
    return prev_row[-1]


def _brand(domain: str) -> str:
    """The registrable label without the suffix, e.g. "redcross" for "redcross.org", using _EXTRACT(domain).domain.lower()"""
    ext = _EXTRACT(domain)
    return ext.domain.lower()


def link_red_flags(hostname: str | None) -> list[str]:
    """Return hard red-flag strings (prefix "(code) ") for one hostname; [] for None/empty.

    1. If h parses as an IP address (ipaddress.ip_address) -> ["(code) link is a raw IP address, not a named website"] and return.
    2. If any label of h starts with "xn--" -> add "(code) disguised characters in link (punycode)".
    3. ext = _EXTRACT(h); registered = f"{ext.domain}.{ext.suffix}".lower() if ext.suffix else ext.domain.lower()
       trusted = trusted_domains(); if registered in trusted: return the flags so far (exact official or verified domain is fine).
       For each t in trusted: b = _brand(t); label = ext.domain.lower()
         lookalike if (label != b and len(b) >= 4 and (
             _edit_distance(label, b) <= 2
             or b in tokens
             or (len(b) >= 6 and (norm.startswith(b) or norm.endswith(b)))
         ))
         If lookalike: add f"(code) lookalike of official site {t} ({registered})" and stop checking further trusted domains.
    """
    if not hostname:
        return []
    h = hostname.lower().strip().rstrip(".")
    if h.startswith("www."):
        h = h[4:]
    flags = []
    try:
        ipaddress.ip_address(h)
        flags.append("(code) link is a raw IP address, not a named website")
        return flags
    except ValueError:
        pass
    if any(label.startswith("xn--") for label in h.split(".")):
        flags.append("(code) disguised characters in link (punycode)")
    ext = _EXTRACT(h)
    registered = f"{ext.domain}.{ext.suffix}".lower() if ext.suffix else ext.domain.lower()
    trusted = trusted_domains()
    if registered in trusted:
        return flags
    generic_brands = ("weather", "ready", "usa", "consumer", "noaa")
    for t in trusted:
        b = _brand(t)
        if b in generic_brands:
            continue
        label = ext.domain.lower()
        norm = label.replace("0", "o").replace("1", "l")
        tokens = norm.split("-")
        lookalike = label != b and len(b) >= 4 and (
            _edit_distance(label, b) <= 2
            or b in tokens
            or (len(b) >= 6 and (norm.startswith(b) or norm.endswith(b)))
        )
        if lookalike:
            flags.append(f"(code) lookalike of official site {t} ({registered})")
            break
    return flags


def link_caution(hostname: str | None) -> str | None:
    """If the hostname's suffix (via _EXTRACT, lowercased; for multi-part suffixes use the last part) is in RISKY_SUFFIXES return f"(code) uncommon domain ending .{suffix} often used by short-lived scam sites"; else None."""
    if not hostname:
        return None
    ext = _EXTRACT(hostname)
    suffix = ext.suffix.lower()
    if suffix in RISKY_SUFFIXES:
        return f"(code) uncommon domain ending .{suffix} often used by short-lived scam sites"
    return None

import re

_HOST_RE = re.compile(r"(?:https?://)?(?:www\.)?((?:[a-z0-9-]+\.)+[a-z]{2,})", re.IGNORECASE)


def apply_link_caution(result: dict, raw_text: str, url: str | None = None) -> dict:
    """Return a copy of result with a caution for links on uncommon domain endings (-15, never below 31)."""
    result = dict(result); result["signals"] = list(result.get("signals") or []); checks = list(result.get("checks") or [])
    text = re.sub(r"\S+@\S+", " ", raw_text or "")  # ignore email addresses
    hosts = [m.group(1).lower() for m in _HOST_RE.finditer(f"{url or ''} {text}")]
    caution_added = False
    for h in dict.fromkeys(hosts):
        note = link_caution(h)
        if note and note not in result["signals"]:
            result["signals"].append(note)
            checks.append({"name": "Link Domain", "status": "WARN", "detail": f"{h}: {note.replace('(code) ', '')}"})
            caution_added = True
    if caution_added and not result.get("unverified"):
        score = int(result.get("score", 0))
        if score > 30:
            result["score"] = max(31, score - 15)
    result["checks"] = checks
    return result
