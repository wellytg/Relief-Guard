"""
core/gate2_model.py — Gate 2: IBM Granite LLM trust signal scorer
Implements:
  B1 — build_prompt(bundle) -> str
  B2 — load_from_cache / write_to_cache  (cache key = sha256(backend+model+text))
  B4 — score(bundle) -> ConfidenceVector (cache-first, live fallback)

Backend selection via RG_BACKEND env var:
  ollama  (default) — POST http://127.0.0.1:11434/api/chat
  watsonx           — existing ibm/granite-4-h-small call
"""

import hashlib
import json
import math
import os
import re
from typing import Optional

from core.schema import SignalBundle, ConfidenceVector

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------
_CACHE_PATH = os.path.join(os.path.dirname(__file__), "..", "data", "cache", "gate2_cache.json")
_SITES_PATH = os.path.join(os.path.dirname(__file__), "..", "data", "sites.json")

_SCORE_FIELDS = (
    "urgency_pressure",
    "impersonation",
    "geo_implausible",
    "template_match",
)

# ---------------------------------------------------------------------------
# Backend config
# ---------------------------------------------------------------------------
_DEFAULT_BACKEND = "ollama"
_DEFAULT_MODEL = "granite4:tiny-h"
_OLLAMA_URL = "http://127.0.0.1:11434/api/chat"


def _get_backend() -> str:
    return os.environ.get("RG_BACKEND", _DEFAULT_BACKEND).lower()


def _get_model() -> str:
    return os.environ.get("RG_MODEL", _DEFAULT_MODEL)


# ---------------------------------------------------------------------------
# B1 — Granite prompt template & site context
# ---------------------------------------------------------------------------

def _load_sites(limit: int = 6) -> list[dict]:
    """Load up to `limit` nearby verified sites from data/sites.json safely."""
    try:
        with open(_SITES_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)
        if not isinstance(data, list):
            return []
        return [s for s in data[:limit] if isinstance(s, dict)]
    except (FileNotFoundError, json.JSONDecodeError, OSError, TypeError):
        return []


def _format_sites_summary(sites: Optional[list[dict]] = None) -> str:
    """Format verified shelter/food sites without PII/contact numbers."""
    site_list = _load_sites() if sites is None else [s for s in sites[:6] if isinstance(s, dict)]
    if not site_list:
        return "None available"

    lines: list[str] = []
    for site in site_list:
        name = site.get("name") or "Unknown site"
        site_type = site.get("type") or "site"
        lat = site.get("lat")
        lon = site.get("lon")
        if lat is not None and lon is not None:
            lines.append(f"- {name} ({site_type}, lat={lat}, lon={lon})")
        else:
            lines.append(f"- {name} ({site_type})")
    return "\n".join(lines)


def build_prompt(
    bundle: SignalBundle,
    sites: Optional[list[dict]] = None,
) -> str:
    """Return the Granite prompt string for a given SignalBundle."""
    clean_text = bundle.get("clean_text") or ""
    org_name = bundle.get("org_name") or "None"
    org_verified = bundle.get("org_verified", False)
    redirects_to = bundle.get("redirects_to") or "None"
    location_hint = bundle.get("location_hint")
    sites_summary = _format_sites_summary(sites)

    location_line = f"Location hint: {location_hint}\n" if location_hint else ""

    return (
        "You are a fraud & trust signal analyser for disaster relief content.\n"
        "Given a cleaned message (no PII), score four FRAUD RISK signals from 0.0 (no fraud risk) to 1.0 (strong fraud indicator):\n"
        "- urgency_pressure: 0.0-0.2 for calm/factual updates; >0.7 ONLY for manipulative urgency, artificial deadlines, or 'act now/send money immediately'.\n"
        "- impersonation: 0.0 when Org domain verified is True; >0.7 when claiming a known org/FEMA with an unverified, shortened, or mismatched domain.\n"
        "- geo_implausible: 0.0 when consistent with nearby verified sites or disaster area; >0.7 when location claims contradict each other.\n"
        "- template_match: 0.0-0.2 for normal informational announcements from verified orgs; >0.7 ONLY for scam solicitation templates (fake QR/Zelle/CashApp/gift-card/bank-claim).\n"
        "Return JSON only with the four float scores and an optional concise \"explanation\" string (1-2 sentences explaining why the message is trustworthy, suspicious, or a likely scam, referencing any domain match/mismatch or nearby verified site).\n"
        "\n"
        f"Message: {clean_text}\n"
        f"Org name mentioned: {org_name}\n"
        f"Org domain verified: {org_verified}\n"
        f"Domain: {redirects_to}\n"
        f"{location_line}"
        f"Nearby verified sites:\n{sites_summary}\n"
        "\n"
        "Output format:\n"
        "{\n"
        '  "urgency_pressure": <float 0.0-1.0>,\n'
        '  "impersonation": <float 0.0-1.0>,\n'
        '  "geo_implausible": <float 0.0-1.0>,\n'
        '  "template_match": <float 0.0-1.0>,\n'
        '  "explanation": "<optional 1-2 sentence explanation>"\n'
        "}"
    )


# ---------------------------------------------------------------------------
# B2 — Cache loader / writer
# ---------------------------------------------------------------------------

def _cache_key(bundle: SignalBundle) -> str:
    """sha256(v2 + backend + model + redacted_text + domain + org_verified [+ location_hint]) → hex string."""
    backend = _get_backend()
    model = _get_model()
    text = bundle.get("clean_text") or ""
    domain = bundle.get("redirects_to") or ""
    org_verified = str(bundle.get("org_verified", False))
    raw = f"v2\x00{backend}\x00{model}\x00{text}\x00{domain}\x00{org_verified}"
    location_hint = bundle.get("location_hint") or ""
    if location_hint:
        raw = f"{raw}\x00{location_hint}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:24]


def _clamp_score(value: object, default: float = 0.5) -> float:
    """Convert value to a finite float clamped to [0.0, 1.0]."""
    if isinstance(value, bool) or value is None:
        return default
    try:
        num = float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return default
    if math.isnan(num) or math.isinf(num):
        return default
    return max(0.0, min(1.0, num))


def _load_cache() -> dict:
    """Return the full cache dict, or {} if the file is absent/corrupt."""
    try:
        with open(_CACHE_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)
            return data if isinstance(data, dict) else {}
    except (FileNotFoundError, json.JSONDecodeError):
        return {}


def load_from_cache(item_id: str) -> Optional[ConfidenceVector]:
    """
    Look up item_id in gate2_cache.json.
    Returns a ConfidenceVector on hit, None on miss.
    """
    cache = _load_cache()
    entry = cache.get(item_id)
    if not isinstance(entry, dict):
        return None
    cv = ConfidenceVector(
        id=item_id,
        urgency_pressure=_clamp_score(entry.get("urgency_pressure", 0.5)),
        impersonation=_clamp_score(entry.get("impersonation", 0.5)),
        geo_implausible=_clamp_score(entry.get("geo_implausible", 0.5)),
        template_match=_clamp_score(entry.get("template_match", 0.5)),
        gate2_error=bool(entry.get("gate2_error", False)),
        from_cache=True,
    )
    explanation = entry.get("explanation")
    if isinstance(explanation, str) and explanation.strip():
        cv["explanation"] = explanation.strip()
    return cv


def write_to_cache(cv: ConfidenceVector) -> None:
    """
    Append or update a ConfidenceVector entry in gate2_cache.json.
    The from_cache flag is stored as True once written (read-back will
    always be from cache).
    """
    cache = _load_cache()
    entry = {
        "urgency_pressure": _clamp_score(cv.get("urgency_pressure", 0.5)),
        "impersonation": _clamp_score(cv.get("impersonation", 0.5)),
        "geo_implausible": _clamp_score(cv.get("geo_implausible", 0.5)),
        "template_match": _clamp_score(cv.get("template_match", 0.5)),
        "gate2_error": bool(cv.get("gate2_error", False)),
        "from_cache": True,
    }
    explanation = cv.get("explanation")
    if isinstance(explanation, str) and explanation.strip():
        entry["explanation"] = explanation.strip()
    cache[cv["id"]] = entry
    os.makedirs(os.path.dirname(_CACHE_PATH), exist_ok=True)
    with open(_CACHE_PATH, "w", encoding="utf-8") as f:
        json.dump(cache, f, indent=2)


# ---------------------------------------------------------------------------
# Live backend calls
# ---------------------------------------------------------------------------

def _strip_code_fences(text: str) -> str:
    """Remove optional markdown ```json ... ``` wrappers."""
    stripped = text.strip()
    fence_match = re.match(r"^```(?:json)?\s*(.*?)\s*```$", stripped, re.DOTALL | re.IGNORECASE)
    return fence_match.group(1).strip() if fence_match else stripped


def _extract_json_dict(text: str) -> dict:
    """Attempt resilient JSON object extraction from LLM output."""
    cleaned = _strip_code_fences(text)
    if not cleaned:
        return {}

    candidates = [cleaned, re.sub(r",\s*}", "}", cleaned)]
    decoder = json.JSONDecoder()
    for candidate in candidates:
        try:
            parsed = json.loads(candidate)
            if isinstance(parsed, dict):
                return parsed
        except json.JSONDecodeError:
            pass

        for idx, ch in enumerate(candidate):
            if ch != "{":
                continue
            try:
                parsed, _ = decoder.raw_decode(candidate, idx)
                if isinstance(parsed, dict):
                    return parsed
            except json.JSONDecodeError:
                continue

    # Regex fallback for slightly malformed key/value output
    fallback: dict = {}
    for field in _SCORE_FIELDS:
        m = re.search(rf'["\']?{field}["\']?\s*:\s*([-+]?\d*\.?\d+)', cleaned)
        if m:
            fallback[field] = m.group(1)
    exp_match = re.search(r'["\']?explanation["\']?\s*:\s*"((?:[^"\\]|\\.)*)"', cleaned)
    if exp_match:
        fallback["explanation"] = bytes(exp_match.group(1), "utf-8").decode("unicode_escape")
    return fallback


def _parse_scores(response_text: str) -> dict:
    """Parse and clamp four float scores (and optional explanation) from response text."""
    raw = _extract_json_dict(response_text or "")
    result: dict = {
        field: _clamp_score(raw.get(field, 0.5))
        for field in _SCORE_FIELDS
    }
    explanation = raw.get("explanation")
    if isinstance(explanation, str) and explanation.strip():
        result["explanation"] = explanation.strip()
    return result


def _call_ollama(prompt: str) -> str:
    """POST to Ollama and return raw response content string."""
    import requests as _req
    model = _get_model()
    payload = {
        "model": model,
        "messages": [{"role": "user", "content": prompt}],
        "format": "json",
        "stream": False,
        "options": {"temperature": 0},
    }
    session = _req.Session()
    session.trust_env = False  # Never route local 127.0.0.1 Ollama calls through HTTP proxy
    resp = session.post(_OLLAMA_URL, json=payload, timeout=30)
    resp.raise_for_status()
    data = resp.json()
    return data["message"]["content"]


def _call_watsonx(prompt: str) -> str:
    """Call watsonx.ai and return raw response content string."""
    from dotenv import load_dotenv
    load_dotenv()

    import os as _os
    from ibm_watsonx_ai import APIClient, Credentials
    from ibm_watsonx_ai.foundation_models import ModelInference

    api_key = _os.environ["WATSONX_API_KEY"]
    project_id = _os.environ["WATSONX_PROJECT_ID"]
    url = _os.environ.get("WATSONX_URL", "https://us-south.ml.cloud.ibm.com")

    creds = Credentials(url=url, api_key=api_key)
    client = APIClient(creds)
    model = ModelInference(
        model_id="ibm/granite-4-h-small",
        api_client=client,
        project_id=project_id,
        validate=False,
    )

    response = model.chat(
        messages=[{"role": "user", "content": prompt}],
        params={"max_tokens": 220},
    )
    return response["choices"][0]["message"]["content"]


# ---------------------------------------------------------------------------
# B4 — score(): cache-first, live fallback
# ---------------------------------------------------------------------------

def score(bundle: SignalBundle) -> ConfidenceVector:
    """
    Gate 2 entry point: SignalBundle → ConfidenceVector.
    1. Try cache (by item_id for fixtures, or full bundle hash for live_* inputs).
    2. On miss: call configured backend, write to cache, return result.
    3. On any exception: return error ConfidenceVector (all 0.5, gate2_error=True).
    """
    item_id = bundle["id"]
    cache_id = _cache_key(bundle) if item_id.startswith("live_") else item_id

    # 1. Cache hit
    cached = load_from_cache(cache_id)
    if cached is not None:
        cached["id"] = item_id
        return cached

    # 2. Live call
    try:
        prompt = build_prompt(bundle, sites=_nearest_sites(bundle.get("location_hint")))
        backend = _get_backend()

        if backend == "watsonx":
            response_text = _call_watsonx(prompt)
        else:  # default: ollama
            response_text = _call_ollama(prompt)

        parsed = _parse_scores(response_text)

        cv = ConfidenceVector(
            id=item_id,
            urgency_pressure=_clamp_score(parsed.get("urgency_pressure", 0.5)),
            impersonation=_clamp_score(parsed.get("impersonation", 0.5)),
            geo_implausible=_clamp_score(parsed.get("geo_implausible", 0.5)),
            template_match=_clamp_score(parsed.get("template_match", 0.5)),
            gate2_error=False,
            from_cache=False,
        )
        explanation = parsed.get("explanation")
        if isinstance(explanation, str) and explanation.strip():
            cv["explanation"] = explanation.strip()

        cache_entry = dict(cv)
        cache_entry["id"] = cache_id
        write_to_cache(cache_entry)  # type: ignore[arg-type]
        return cv

    except Exception:  # noqa: BLE001
        return ConfidenceVector(
            id=item_id,
            urgency_pressure=0.5,
            impersonation=0.5,
            geo_implausible=0.5,
            template_match=0.5,
            gate2_error=True,
            from_cache=False,
        )

def _nearest_sites(location_hint: Optional[str], limit: int = 6) -> Optional[list[dict]]:
    """Return the verified sites nearest to a 5-digit ZIP hint, or None to use the default list."""
    if not location_hint or not (location_hint := location_hint.strip()) or len(location_hint) != 5:
        return None
    try:
        from ui.geocoder import geocode
        from ui.site_manager import load_sites, rank_sites_by_proximity
        point = geocode(location_hint)
        if not point:
            return None
        ranked = rank_sites_by_proximity(float(point["lat"]), float(point["lon"]), load_sites())
        return ranked[:limit] or None
    except Exception:
        return None
