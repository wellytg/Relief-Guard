"""
core/gate1_extractor.py — Gate 1: structural signal extraction
No AI, no external secrets required.

Tasks implemented:
  A1 — PII stripper (presidio-anonymizer)
  A2 — Domain age (python-whois) + URL redirect tracer (requests)
  A3 — Org name lookup against verified_orgs.json
  A4 — Assemble: RawInput → SignalBundle, gate1_error on any exception
  RED FLAGS — computed on raw text before PII strip; any flag caps score at 30
"""

import json
import os
import re
import datetime
from typing import Optional
from urllib.parse import urlparse

import tldextract

from core.schema import RawInput, SignalBundle

# DEMO_OFFLINE=1 (default) — skip live whois/requests in demo mode
_DEMO_OFFLINE = os.environ.get("DEMO_OFFLINE", "1") == "1"

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------
_DATA_DIR = os.path.join(os.path.dirname(__file__), "..", "data")
_VERIFIED_ORGS_PATH = os.path.join(_DATA_DIR, "verified_orgs.json")

# ---------------------------------------------------------------------------
# A1 — PII Stripper
# ---------------------------------------------------------------------------

def _build_pii_analyzer():
    """Build the presidio AnalyzerEngine once and return it."""
    try:
        from presidio_analyzer import AnalyzerEngine
        return AnalyzerEngine()
    except Exception:
        return None


def _build_pii_anonymizer():
    try:
        from presidio_anonymizer import AnonymizerEngine
        return AnonymizerEngine()
    except Exception:
        return None


_analyzer = _build_pii_analyzer()
_anonymizer = _build_pii_anonymizer()


def strip_pii(text: str) -> str:
    """
    Return text with PII replaced by <ENTITY_TYPE> placeholders.
    Falls back to regex-based stripping if presidio is unavailable.
    """
    if _analyzer and _anonymizer:
        from presidio_analyzer import AnalyzerEngine
        from presidio_anonymizer import AnonymizerEngine

        results = _analyzer.analyze(text=text, language="en")
        anonymized = _anonymizer.anonymize(text=text, analyzer_results=results)
        return anonymized.text

    # Fallback: regex-based stripping of common PII patterns
    cleaned = text
    # Phone numbers
    cleaned = re.sub(r"\+?[\d\-\(\)\s]{7,15}\d", "<PHONE>", cleaned)
    # Email addresses
    cleaned = re.sub(r"[\w.\-]+@[\w.\-]+\.\w+", "<EMAIL>", cleaned)
    # SSN-like patterns
    cleaned = re.sub(r"\b\d{3}[-\s]\d{2}[-\s]\d{4}\b", "<SSN>", cleaned)
    return cleaned


def has_phone(text: str) -> bool:
    """Return True if text likely contains a phone number."""
    return bool(re.search(r"\+?[\d\-\(\)\s]{7,15}\d", text))


# ---------------------------------------------------------------------------
# A2 — Domain age + URL redirect tracer
# ---------------------------------------------------------------------------

def _get_domain_age_days(domain: str) -> Optional[int]:
    """
    Return domain age in days via python-whois.
    Returns None on lookup failure (network error, rate-limit, etc.).
    """
    try:
        import whois  # python-whois
        w = whois.whois(domain)
        creation = w.creation_date
        if isinstance(creation, list):
            creation = creation[0]
        if creation is None:
            return None
        if isinstance(creation, str):
            creation = datetime.datetime.fromisoformat(creation)
        age = (datetime.datetime.utcnow() - creation).days
        return max(age, 0)
    except Exception:
        return None


def _trace_url_redirect(url: str) -> Optional[str]:
    """
    Follow URL redirects and return the final destination URL.
    Returns None on network error or timeout. Skipped in DEMO_OFFLINE mode.
    """
    if _DEMO_OFFLINE:
        return None
    try:
        import requests as _req
        response = _req.get(
            url,
            allow_redirects=True,
            timeout=5,
            headers={"User-Agent": "ReliefGuard/1.0 (trust-verification)"},
        )
        return response.url
    except Exception:
        return None


def analyze_url(
    url: Optional[str],
    fixture_domain_age_days: Optional[int] = None,
    fixture_redirects_to: Optional[str] = None,
) -> tuple[Optional[int], Optional[str]]:
    """
    Return (domain_age_days, redirects_to) for a given URL.
    In DEMO_OFFLINE mode, returns fixture values if provided; skips live lookups.
    Both values can be None on failure.
    """
    if not url:
        return fixture_domain_age_days, fixture_redirects_to

    if _DEMO_OFFLINE:
        return fixture_domain_age_days, fixture_redirects_to

    parsed = urlparse(url)
    hostname = parsed.netloc or parsed.path
    # Strip www. and port
    hostname = hostname.split(":")[0]
    ext = tldextract.extract(hostname)
    domain = f"{ext.domain}.{ext.suffix}" if ext.suffix else ext.domain

    age_days = _get_domain_age_days(domain) if domain else None
    final_url = _trace_url_redirect(url)

    return age_days, final_url


# ---------------------------------------------------------------------------
# Red flag detection — computed on RAW text before PII strip
# Any flag caps the final trust score at 30 (Gate 3 policy)
# ---------------------------------------------------------------------------

# Patterns for untraceable / personal payment methods
_PERSONAL_PAYMENT_RE = re.compile(
    r"\b(zelle|cashapp|cash\s*app|venmo|paypal\.me|gift\s*card|crypto|bitcoin|wire\s*transfer|send\s*cash|western\s*union|moneygram)\b"
    r"|gmail\.com|yahoo\.com|hotmail\.com|outlook\.com",
    re.IGNORECASE,
)
# +1-900 / 1900 premium-rate numbers
_PREMIUM_RATE_RE = re.compile(r"\+?1[\s\-]?900[\s\-]?\d", re.IGNORECASE)
# Credential harvesting: asks for bank/identity details to claim aid
_CREDENTIAL_HARVEST_RE = re.compile(
    r"\b(bank\s*details?|account\s*number|routing\s*number|confirm\s*identity|"
    r"social\s*security|ssn|verify\s*your\s*identity|identity\s*to\s*claim|"
    r"bank\s*account\s*to\s*receive|provide\s*your\s*bank)\b",
    re.IGNORECASE,
)

# URL extraction & shortener / domain validation helpers
_URL_IN_TEXT_RE = re.compile(
    r"(?<![@\w])("
    r"https?://[^\s<>\"']+|"
    r"www\.[^\s<>\"']+|"
    r"(?:[a-z0-9-]+\.)+(?:org|com|net|info|gov|edu|io|co|ly|me|us|biz|xyz|cc|gg)(?:/[^\s<>\"']*)?"
    r")",
    re.IGNORECASE,
)

_SHORTENER_DOMAINS = {
    "bit.ly", "tinyurl.com", "t.co", "goo.gl", "ow.ly", "is.gd",
    "buff.ly", "cutt.ly", "rb.gy", "shorturl.at", "tiny.cc",
    "rebrand.ly", "byt.li", "bytli",
}


def _extract_url_from_text(text: str) -> Optional[str]:
    """Extract the first explicit URL or domain link from raw text."""
    match = _URL_IN_TEXT_RE.search(text)
    if not match:
        return None
    candidate = match.group(1).rstrip(".,);!?\"'")
    if not candidate.lower().startswith(("http://", "https://")):
        candidate = "https://" + candidate
    return candidate


def _extract_hostname(url: Optional[str]) -> Optional[str]:
    """Return normalized lowercase hostname (without www. or port) from a URL."""
    if not url:
        return None
    target = url.strip()
    if not target.lower().startswith(("http://", "https://")):
        target = "https://" + target
    parsed = urlparse(target)
    hostname = (parsed.netloc or parsed.path.split("/")[0]).split(":")[0].lower()
    if hostname.startswith("www."):
        hostname = hostname[4:]
    return hostname or None


def _domain_matches(hostname: str, verified_domain: str) -> bool:
    """Return True if hostname exactly matches or is a subdomain of verified_domain."""
    vd = verified_domain.lower().lstrip("www.")
    return hostname == vd or hostname.endswith("." + vd)


def compute_red_flags(
    raw_text: str,
    domain_age_days: Optional[int],
    org_name: Optional[str],
    org_verified: bool,
    url: Optional[str],
) -> list[str]:
    """
    Return a list of red-flag labels (empty = no flags).
    Computed on the raw (pre-PII-strip) text.
    Any non-empty list causes Gate 3 to cap the score at 30.
    """
    flags: list[str] = []

    # 1. Personal / untraceable payment method
    if _PERSONAL_PAYMENT_RE.search(raw_text):
        flags.append("(code) personal/untraceable payment method")

    # 2. Premium-rate phone number (+1-900-)
    if _PREMIUM_RATE_RE.search(raw_text):
        flags.append("(code) premium-rate phone number (+1-900)")

    # 3. Credential harvesting
    if _CREDENTIAL_HARVEST_RE.search(raw_text):
        flags.append("(code) asks for bank details or identity to claim aid")

    # 4. New domain (< 30 days)
    if domain_age_days is not None and domain_age_days < 30:
        flags.append(f"(code) new domain ({domain_age_days} days old)")

    hostname = _extract_hostname(url)

    # 5. Shortened / obfuscated or malformed URL domain
    if hostname:
        if hostname in _SHORTENER_DOMAINS or any(hostname.endswith("." + s) for s in _SHORTENER_DOMAINS):
            flags.append(f"(code) shortened or obfuscated URL ({hostname})")
        elif "." not in hostname:
            flags.append(f"(code) invalid or malformed URL domain ({hostname})")

    # 6. Known org name mentioned with an unverified / mismatched domain
    if org_name and hostname:
        verified_domain = _get_verified_domain(org_name)
        if verified_domain and not _domain_matches(hostname, verified_domain):
            flags.append(f"(code) {org_name} name used with unverified domain ({hostname})")

    return flags


def _get_verified_domain(org_name: str) -> Optional[str]:
    """Return the verified domain for a known org, or None."""
    for org in _VERIFIED_ORGS:
        candidates = [org["name"]] + org.get("aliases", [])
        if any(c.lower() == org_name.lower() for c in candidates):
            return org.get("domain")
    return None


def _has_verified_token(text: str, org_name: str) -> bool:
    """Return True if text explicitly includes the registered verified_token for org_name."""
    for org in _VERIFIED_ORGS:
        if org["name"].lower() == org_name.lower():
            token = org.get("verified_token")
            return bool(token and token.lower() in text.lower())
    return False


# ---------------------------------------------------------------------------
# A3 — Org name lookup
# ---------------------------------------------------------------------------

def _load_verified_orgs():
    try:
        with open(_VERIFIED_ORGS_PATH, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return []


_VERIFIED_ORGS = _load_verified_orgs()


def lookup_org(text: str) -> tuple[Optional[str], bool]:
    """
    Scan text for any known org name or alias.
    Returns (matched_org_name, is_verified).
    """
    text_lower = text.lower()
    for org in _VERIFIED_ORGS:
        candidates = [org["name"]] + org.get("aliases", [])
        for candidate in candidates:
            if candidate.lower() in text_lower:
                return org["name"], True
    return None, False


# ---------------------------------------------------------------------------
# A4 — Assembler: RawInput → SignalBundle
# ---------------------------------------------------------------------------

def extract(raw: RawInput) -> SignalBundle:
    """
    Gate 1 entry point.
    Converts a RawInput into a SignalBundle.
    On any unhandled exception sets gate1_error=True and returns a safe bundle.
    PII is never forwarded — only clean_text leaves Gate 1.

    Optional fixture fields in raw (used in DEMO_OFFLINE mode):
      domain_age_days: int   — skip live whois lookup
      redirects_to: str      — skip live URL trace
    """
    try:
        raw_text = raw["text"]
        clean_text = strip_pii(raw_text)
        phone_present = has_phone(raw_text)

        url = (raw.get("url") or "").strip() or _extract_url_from_text(raw_text)
        # Accept fixture overrides for offline / demo mode
        fixture_age = raw.get("domain_age_days")  # type: ignore[misc]
        fixture_redir = raw.get("redirects_to")    # type: ignore[misc]
        domain_age_days, redirects_to = analyze_url(url, fixture_age, fixture_redir)
        if url and not redirects_to:
            redirects_to = _extract_hostname(url) or url

        org_name, org_matched = lookup_org(raw_text)
        org_verified = False
        if org_matched and org_name:
            verified_domain = _get_verified_domain(org_name)
            check_url = redirects_to or url
            hostname = _extract_hostname(check_url)
            if verified_domain and hostname and _domain_matches(hostname, verified_domain):
                org_verified = True
            elif _has_verified_token(raw_text, org_name):
                org_verified = True

        # QR destination: heuristic — look for a URL after "qr" keyword
        qr_destination: Optional[str] = None
        if re.search(r"\bqr\b", raw_text, re.IGNORECASE):
            qr_destination = redirects_to or url

        # Red flags — computed on raw text BEFORE PII strip
        red_flags = compute_red_flags(raw_text, domain_age_days, org_name, org_verified, url)

        return SignalBundle(
            id=raw["id"],
            clean_text=clean_text,
            domain_age_days=domain_age_days,
            redirects_to=redirects_to,
            org_name=org_name,
            org_verified=org_verified,
            phone_present=phone_present,
            qr_destination=qr_destination,
            gate1_error=False,
            red_flags=red_flags,
        )

    except Exception as exc:  # noqa: BLE001
        # Fail-closed: return a safe error bundle — no PII forwarded
        return SignalBundle(
            id=raw.get("id", "unknown"),
            clean_text="",
            domain_age_days=None,
            redirects_to=None,
            org_name=None,
            org_verified=False,
            phone_present=False,
            qr_destination=None,
            gate1_error=True,
            red_flags=[],
        )
