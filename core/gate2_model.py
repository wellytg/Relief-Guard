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
import os
import re
from typing import Optional

from core.schema import SignalBundle, ConfidenceVector

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------
_CACHE_PATH = os.path.join(os.path.dirname(__file__), "..", "data", "cache", "gate2_cache.json")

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
# B1 — Granite prompt template
# ---------------------------------------------------------------------------

def build_prompt(bundle: SignalBundle) -> str:
    """Return the Granite prompt string for a given SignalBundle."""
    clean_text = bundle.get("clean_text") or ""
    org_name = bundle.get("org_name") or "None"
    org_verified = bundle.get("org_verified", False)
    redirects_to = bundle.get("redirects_to") or "None"

    return (
        "You are a trust signal analyser for disaster relief content.\n"
        "Given a cleaned message (no PII), score the following signals from 0.0 (absent) to 1.0 (strongly present).\n"
        "If an organisation name is mentioned with an unverified, shortened, or mismatched domain, score impersonation high.\n"
        "Return JSON only. No explanation.\n"
        "\n"
        f"Message: {clean_text}\n"
        f"Org name mentioned: {org_name}\n"
        f"Org domain verified: {org_verified}\n"
        f"Domain: {redirects_to}\n"
        "\n"
        "Output format:\n"
        "{\n"
        '  "urgency_pressure": <float>,\n'
        '  "impersonation": <float>,\n'
        '  "geo_implausible": <float>,\n'
        '  "template_match": <float>\n'
        "}"
    )


# ---------------------------------------------------------------------------
# B2 — Cache loader / writer
# ---------------------------------------------------------------------------

def _cache_key(bundle: SignalBundle) -> str:
    """sha256(backend + model + redacted_text + domain + org_verified) → hex string used as cache key."""
    backend = _get_backend()
    model = _get_model()
    text = bundle.get("clean_text") or ""
    domain = bundle.get("redirects_to") or ""
    org_verified = str(bundle.get("org_verified", False))
    raw = f"{backend}\x00{model}\x00{text}\x00{domain}\x00{org_verified}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:24]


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
    if entry is None:
        return None
    return ConfidenceVector(
        id=item_id,
        urgency_pressure=float(entry.get("urgency_pressure", 0.5)),
        impersonation=float(entry.get("impersonation", 0.5)),
        geo_implausible=float(entry.get("geo_implausible", 0.5)),
        template_match=float(entry.get("template_match", 0.5)),
        gate2_error=bool(entry.get("gate2_error", False)),
        from_cache=True,
    )


def write_to_cache(cv: ConfidenceVector) -> None:
    """
    Append or update a ConfidenceVector entry in gate2_cache.json.
    The from_cache flag is stored as True once written (read-back will
    always be from cache).
    """
    cache = _load_cache()
    cache[cv["id"]] = {
        "urgency_pressure": cv["urgency_pressure"],
        "impersonation": cv["impersonation"],
        "geo_implausible": cv["geo_implausible"],
        "template_match": cv["template_match"],
        "gate2_error": cv["gate2_error"],
        "from_cache": True,
    }
    os.makedirs(os.path.dirname(_CACHE_PATH), exist_ok=True)
    with open(_CACHE_PATH, "w", encoding="utf-8") as f:
        json.dump(cache, f, indent=2)


# ---------------------------------------------------------------------------
# Live backend calls
# ---------------------------------------------------------------------------

def _parse_scores(response_text: str) -> dict:
    """Parse four float scores from a JSON response string."""
    try:
        parsed = json.loads(response_text)
    except json.JSONDecodeError:
        match = re.search(r'\{[^{}]+\}', response_text, re.DOTALL)
        parsed = json.loads(match.group()) if match else {}
    return parsed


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
        params={"max_tokens": 150},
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
        prompt = build_prompt(bundle)
        backend = _get_backend()

        if backend == "watsonx":
            response_text = _call_watsonx(prompt)
        else:  # default: ollama
            response_text = _call_ollama(prompt)

        parsed = _parse_scores(response_text)

        cv = ConfidenceVector(
            id=item_id,
            urgency_pressure=float(parsed.get("urgency_pressure", 0.5)),
            impersonation=float(parsed.get("impersonation", 0.5)),
            geo_implausible=float(parsed.get("geo_implausible", 0.5)),
            template_match=float(parsed.get("template_match", 0.5)),
            gate2_error=False,
            from_cache=False,
        )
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
