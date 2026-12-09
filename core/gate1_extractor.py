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

import concurrent.futures
import json
import os
import re
import datetime
from typing import List, Optional
from urllib.parse import urlparse

import tldextract

from core.schema import RawInput, SignalBundle

# Offline PSL extractor so tldextract never hangs or hits the network/filelock in offline/sandbox mode
_TLD_EXTRACTOR = tldextract.TLDExtract(suffix_list_urls=(), cache_dir=None)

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
    """Build the Presidio analyzer once. Model: RG_SPACY_MODEL if set; otherwise en_core_web_lg if installed (local),
    else en_core_web_sm (the container image). Returns None if no model is installed, so strip_pii uses its
    regex fallback; never downloads a model."""
    try:
        import spacy
        from presidio_analyzer import AnalyzerEngine
        from presidio_analyzer.nlp_engine import NlpEngineProvider

        model_name = os.environ.get("RG_SPACY_MODEL", "").strip()
        if model_name:
            if not spacy.util.is_package(model_name):
                return None
        else:
            if spacy.util.is_package("en_core_web_lg"):
                model_name = "en_core_web_lg"
            elif spacy.util.is_package("en_core_web_sm"):
                model_name = "en_core_web_sm"
            else:
                return None

        provider = NlpEngineProvider(
            nlp_configuration={
                "nlp_engine_name": "spacy",
                "models": [{"lang_code": "en", "model_name": model_name}],
            }
        )
        return AnalyzerEngine(nlp_engine=provider.create_engine(), supported_languages=["en"])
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

_LIVE_LOOKUP_TIMEOUT_SEC = 4.5


def _whois_lookup(domain: str) -> Optional[int]:
    """Perform python-whois lookup and return domain age in days, or None."""
    import whois  # python-whois

    w = whois.whois(domain)
    creation = w.creation_date
    if isinstance(creation, list):
        creation = creation[0]
    if creation is None:
        return None
    if isinstance(creation, str):
        creation = datetime.datetime.fromisoformat(creation)
    if getattr(creation, "tzinfo", None) is not None:
        creation = creation.replace(tzinfo=None)
    age = (datetime.datetime.utcnow() - creation).days
    return max(age, 0)


def _get_domain_age_days(domain: str) -> Optional[int]:
    """
    Return domain age in days via python-whois with a safe timeout.
    Returns None on lookup failure (timeout, network error, rate-limit, etc.).
    """
    executor = concurrent.futures.ThreadPoolExecutor(max_workers=1)
    try:
        future = executor.submit(_whois_lookup, domain)
        return future.result(timeout=_LIVE_LOOKUP_TIMEOUT_SEC)
    except Exception:
        return None
    finally:
        executor.shutdown(wait=False)


import socket
import ipaddress
from urllib.parse import urlparse, urljoin
from typing import Optional

def _trace_url_redirect(url: str, force_live: bool = False) -> Optional[str]:
    """
    Follow URL redirects and return the final destination URL.
    Returns None on network error, timeout, or if the URL is not a public HTTP URL.
    Skipped in DEMO_OFFLINE mode unless force_live=True.
    """
    if _DEMO_OFFLINE and not force_live:
        return None

    def _is_public_http(u: str) -> bool:
        try:
            parsed = urlparse(u)
            if parsed.scheme not in ("http", "https"):
                return False
            if not parsed.hostname:
                return False
            for res in socket.getaddrinfo(parsed.hostname, None):
                addr = ipaddress.ip_address(res[-1][0])
                if (addr.is_private or addr.is_loopback or addr.is_link_local or
                        addr.is_multicast or addr.is_reserved or addr.is_unspecified):
                    return False
            return True
        except Exception:
            return False

    try:
        import requests as _req
        session = _req.Session()
        session.trust_env = False
        current = url
        for _ in range(5):
            if not _is_public_http(current):
                return None
            response = session.get(
                current,
                allow_redirects=False,
                timeout=4,
                headers={"User-Agent": "ReliefGuard/1.0 (trust-verification)"},
                stream=True,
            )
            if response.status_code in (301, 302, 303, 307, 308) and 'Location' in response.headers:
                current = urljoin(current, response.headers['Location'])
                response.close()
            else:
                response.close()
                return current
        return current
    except Exception:
        return None


def analyze_url(
    url: Optional[str],
    fixture_domain_age_days: Optional[int] = None,
    fixture_redirects_to: Optional[str] = None,
    live_lookup: Optional[bool] = None,
) -> tuple[Optional[int], Optional[str]]:
    """
    Return (domain_age_days, redirects_to) for a given URL.
    In DEMO_OFFLINE mode (unless live_lookup=True), returns fixture values if provided;
    skips live lookups. Both values can be None on failure.
    """
    if not url:
        return fixture_domain_age_days, fixture_redirects_to

    if fixture_domain_age_days is not None or fixture_redirects_to is not None:
        return fixture_domain_age_days, fixture_redirects_to

    if live_lookup is False or (live_lookup is None and _DEMO_OFFLINE):
        return fixture_domain_age_days, fixture_redirects_to

    parsed = urlparse(url)
    hostname = parsed.netloc or parsed.path
    # Strip www. and port
    hostname = hostname.split(":")[0]
    ext = _TLD_EXTRACTOR(hostname)
    domain = f"{ext.domain}.{ext.suffix}" if ext.suffix else ext.domain

    age_days = _get_domain_age_days(domain) if domain else None
    if live_lookup and _DEMO_OFFLINE:
        final_url = _trace_url_redirect(url, force_live=True)
    else:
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
    r"bank\s*account\s*to\s*receive|provide\s*your\s*bank|"
    r"inspection\s*fee|policy\s*verification\s*link)\b",
    re.IGNORECASE,
)
# Storm-contractor / debris-removal upfront deposit fraud
_CONTRACTOR_DEPOSIT_RE = re.compile(
    r"\b(roof\s*repair\s*deposit|tree\s*removal\s*deposit|debris\s*cleanup\s*upfront|"
    r"upfront\s*deposit\s*for\s*(?:roof|debris|tree|storm)|storm\s*chaser\s*contractor)\b",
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

    # 3. Credential harvesting / fake adjuster fees
    if _CREDENTIAL_HARVEST_RE.search(raw_text):
        flags.append("(code) asks for bank details, adjuster fee, or identity to claim aid")

    # 3b. Storm contractor upfront deposit scam
    if _CONTRACTOR_DEPOSIT_RE.search(raw_text):
        flags.append("(code) demands upfront deposit for storm repair or debris cleanup")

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

    # 7. Lookalike, raw-IP or punycode link (core/link_check.py)
    from core.link_check import link_red_flags
    for extra in link_red_flags(hostname):
        if extra not in flags:
            flags.append(extra)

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

def _extract_location_hint(raw_text: str, user_zip: Optional[str]) -> Optional[str]:
    """Return the first 5-digit US ZIP code in raw_text, or user_zip fallback."""
    match = re.search(r"\b(\d{5})\b", raw_text)
    if match:
        return match.group(1)
    cleaned_zip = (user_zip or "").strip()
    return cleaned_zip or None


def _build_live_lookup_note(
    url: Optional[str],
    live_attempted: bool,
    has_fixture: bool,
    domain_age_days: Optional[int],
    live_redirect: Optional[str],
) -> Optional[str]:
    """Return a concise note when live WHOIS/redirect lookup was skipped or failed."""
    if not url or has_fixture:
        return None
    if not live_attempted:
        if domain_age_days is None:
            return "Live WHOIS/URL lookup skipped (offline mode); scored using domain & content rules."
        return None
    if domain_age_days is None and live_redirect is None:
        return "WHOIS and URL redirect lookup unavailable (timed out or blocked); scored using domain & content rules."
    if domain_age_days is None:
        return "WHOIS lookup unavailable (timed out or blocked); scored using domain & content rules."
    if live_redirect is None:
        return "URL redirect trace unavailable (timed out or blocked); domain age verified via WHOIS."
    return None


def _is_shortener(hostname: Optional[str]) -> bool:
    if not hostname:
        return False
    return hostname in _SHORTENER_DOMAINS or any(
        hostname.endswith("." + s) for s in _SHORTENER_DOMAINS
    )


def _build_gate1_checks(
    raw_text: str,
    clean_text: str,
    url: Optional[str],
    hostname: Optional[str],
    redirects_to: Optional[str],
    domain_age_days: Optional[int],
    org_name: Optional[str],
    org_matched: bool,
    org_verified: bool,
    live_lookup_note: Optional[str],
) -> List[dict]:
    """Build VirusTotal/urlscan-style structured check rows for Gate 1."""
    checks: List[dict] = []

    # 1. PII Redaction
    pii_detail = (
        "Personal emails, phone numbers, and names stripped before AI analysis"
        if clean_text != raw_text
        else "Text screened and sanitized before AI analysis"
    )
    checks.append({"name": "PII Redaction", "status": "PASS", "detail": pii_detail})

    # 2. Verified Org Registry
    verified_domain = _get_verified_domain(org_name) if org_name else None
    if org_matched and org_name:
        if org_verified:
            org_detail = f"Matched {org_name} on verified domain ({verified_domain or 'registry token'})"
            checks.append({"name": "Verified Org Registry", "status": "PASS", "detail": org_detail})
        else:
            host_info = f"domain '{hostname}'" if hostname else "no official URL"
            checks.append({
                "name": "Verified Org Registry",
                "status": "FAIL",
                "detail": f"Known organisation '{org_name}' referenced with {host_info} (expected {verified_domain})",
            })
    else:
        checks.append({
            "name": "Verified Org Registry",
            "status": "INFO",
            "detail": "Unlisted or grassroots organisation (not in verified registry)",
        })

    # 3. URL & Domain Integrity
    if not url:
        checks.append({
            "name": "URL & Domain Integrity",
            "status": "INFO",
            "detail": "No URL provided or detected in message",
        })
    elif _is_shortener(hostname):
        checks.append({
            "name": "URL & Domain Integrity",
            "status": "FAIL",
            "detail": f"Shortened or obfuscated URL detected ({hostname})",
        })
    elif not hostname or "." not in hostname:
        checks.append({
            "name": "URL & Domain Integrity",
            "status": "FAIL",
            "detail": f"Invalid or malformed URL domain ({hostname or url})",
        })
    elif domain_age_days is not None and domain_age_days < 30:
        checks.append({
            "name": "URL & Domain Integrity",
            "status": "FAIL",
            "detail": f"Newly registered domain '{hostname}' ({domain_age_days} days old, < 30 days)",
        })
    elif org_name and verified_domain and not _domain_matches(hostname, verified_domain):
        checks.append({
            "name": "URL & Domain Integrity",
            "status": "FAIL",
            "detail": f"Domain '{hostname}' does not match official domain '{verified_domain}' for {org_name}",
        })
    elif org_verified and verified_domain and _domain_matches(hostname, verified_domain):
        checks.append({
            "name": "URL & Domain Integrity",
            "status": "PASS",
            "detail": f"Official domain verified ({hostname})",
        })
    else:
        checks.append({
            "name": "URL & Domain Integrity",
            "status": "WARN",
            "detail": f"Domain '{hostname}' is not in the verified organisation registry",
        })

    # 4. Payment & Credential Safety
    payment_issues: List[str] = []
    if _PERSONAL_PAYMENT_RE.search(raw_text):
        payment_issues.append("personal/untraceable payment method")
    if _PREMIUM_RATE_RE.search(raw_text):
        payment_issues.append("premium-rate phone number (+1-900)")
    if _CREDENTIAL_HARVEST_RE.search(raw_text):
        payment_issues.append("bank/identity credential request")
    if payment_issues:
        checks.append({
            "name": "Payment & Credential Safety",
            "status": "FAIL",
            "detail": f"Detected {', '.join(payment_issues)}",
        })
    else:
        checks.append({
            "name": "Payment & Credential Safety",
            "status": "PASS",
            "detail": "No personal payment apps, premium-rate numbers, or credential harvesting detected",
        })

    # 5. Domain Age & Redirect
    if not url:
        checks.append({
            "name": "Domain Age & Redirect",
            "status": "INFO",
            "detail": "No URL to inspect for domain age or redirects",
        })
    elif domain_age_days is not None:
        redir_suffix = f"; resolves to {redirects_to}" if redirects_to else ""
        if domain_age_days >= 180:
            checks.append({
                "name": "Domain Age & Redirect",
                "status": "PASS",
                "detail": f"Established domain ({domain_age_days} days old, >= 180 days){redir_suffix}",
            })
        elif domain_age_days >= 30:
            checks.append({
                "name": "Domain Age & Redirect",
                "status": "WARN",
                "detail": f"Moderately new domain ({domain_age_days} days old, 30-179 days){redir_suffix}",
            })
        else:
            checks.append({
                "name": "Domain Age & Redirect",
                "status": "FAIL",
                "detail": f"Newly registered domain ({domain_age_days} days old, < 30 days){redir_suffix}",
            })
    else:
        checks.append({
            "name": "Domain Age & Redirect",
            "status": "INFO",
            "detail": live_lookup_note or "Domain age unavailable; scored using domain & content rules.",
        })

    return checks


def extract(raw: RawInput) -> SignalBundle:
    """
    Gate 1 entry point.
    Converts a RawInput into a SignalBundle.
    On any unhandled exception sets gate1_error=True and returns a safe bundle.
    PII is never forwarded — only clean_text leaves Gate 1.

    Optional fixture fields in raw (used in DEMO_OFFLINE mode):
      domain_age_days: int   — skip live whois lookup
      redirects_to: str      — skip live URL trace
      live_lookup: bool      — opt in to live WHOIS + URL redirect check
      user_zip: str          — fallback location ZIP hint
    """
    try:
        raw_text = raw["text"]
        clean_text = strip_pii(raw_text)
        phone_present = has_phone(raw_text)

        url = (raw.get("url") or "").strip() or _extract_url_from_text(raw_text)
        url = url or None
        url_hostname = _extract_hostname(url)

        # Accept fixture overrides for offline / demo mode
        fixture_age = raw.get("domain_age_days")  # type: ignore[misc]
        fixture_redir = raw.get("redirects_to")    # type: ignore[misc]
        raw_live = raw.get("live_lookup")
        has_fixture = fixture_age is not None or fixture_redir is not None
        live_attempted = bool(url) and not has_fixture and (
            raw_live is True or (raw_live is None and not _DEMO_OFFLINE)
        )

        domain_age_days, live_redirect = analyze_url(
            url,
            fixture_age,
            fixture_redir,
            live_lookup=raw_live,
        )
        redirects_to = live_redirect
        if url and not redirects_to:
            redirects_to = url_hostname or url

        live_lookup_note = _build_live_lookup_note(
            url=url,
            live_attempted=live_attempted,
            has_fixture=has_fixture,
            domain_age_days=domain_age_days,
            live_redirect=live_redirect,
        )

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
        location_hint = _extract_location_hint(raw_text, raw.get("user_zip"))
        checks = _build_gate1_checks(
            raw_text=raw_text,
            clean_text=clean_text,
            url=url,
            hostname=url_hostname,
            redirects_to=redirects_to,
            domain_age_days=domain_age_days,
            org_name=org_name,
            org_matched=org_matched,
            org_verified=org_verified,
            live_lookup_note=live_lookup_note,
        )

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
            extracted_url=url,
            url_hostname=url_hostname,
            checks=checks,
            location_hint=location_hint,
            live_lookup_note=live_lookup_note,
        )

    except Exception:  # noqa: BLE001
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
            extracted_url=None,
            url_hostname=None,
            checks=[],
            location_hint=None,
            live_lookup_note=None,
        )
