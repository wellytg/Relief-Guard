"""
core/gate2_model.py — Gate 2: IBM Granite LLM trust signal scorer
Implements:
  B1 — build_prompt(bundle) -> str
  B2 — load_from_cache / write_to_cache
  B4 — score(bundle) -> ConfidenceVector (cache-first, live fallback)
"""

import json
import os
from typing import Optional

from core.schema import SignalBundle, ConfidenceVector

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------
_CACHE_PATH = os.path.join(os.path.dirname(__file__), "..", "data", "cache", "gate2_cache.json")

# ---------------------------------------------------------------------------
# B1 — Granite prompt template
# ---------------------------------------------------------------------------

def build_prompt(bundle: SignalBundle) -> str:
    """Return the Granite prompt string for a given SignalBundle."""
    clean_text = bundle.get("clean_text") or ""
    org_name = bundle.get("org_name") or "None"
    redirects_to = bundle.get("redirects_to") or "None"

    return (
        "You are a trust signal analyser for disaster relief content.\n"
        "Given a cleaned message (no PII), score the following signals from 0.0 (absent) to 1.0 (strongly present).\n"
        "Return JSON only. No explanation.\n"
        "\n"
        f"Message: {clean_text}\n"
        f"Org name mentioned: {org_name}\n"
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
# B4 — score(): cache-first, live Granite fallback
# ---------------------------------------------------------------------------

def score(bundle: SignalBundle) -> ConfidenceVector:
    """
    Gate 2 entry point: RawInput → ConfidenceVector.
    1. Try cache (load_from_cache).
    2. On miss: call Granite, write to cache, return result.
    3. On any exception: return error ConfidenceVector (all 0.5, gate2_error=True).
    """
    item_id = bundle["id"]

    # 1. Cache hit
    cached = load_from_cache(item_id)
    if cached is not None:
        return cached

    # 2. Live Granite call
    try:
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

        prompt = build_prompt(bundle)
        response = model.chat(
            messages=[{"role": "user", "content": prompt}],
            params={"max_tokens": 150},
        )
        response_text = response["choices"][0]["message"]["content"]

        # Parse JSON from response
        try:
            parsed = json.loads(response_text)
        except json.JSONDecodeError:
            # Try extracting JSON block from surrounding text
            import re
            match = re.search(r'\{[^{}]+\}', response_text, re.DOTALL)
            parsed = json.loads(match.group()) if match else {}

        cv = ConfidenceVector(
            id=item_id,
            urgency_pressure=float(parsed.get("urgency_pressure", 0.5)),
            impersonation=float(parsed.get("impersonation", 0.5)),
            geo_implausible=float(parsed.get("geo_implausible", 0.5)),
            template_match=float(parsed.get("template_match", 0.5)),
            gate2_error=False,
            from_cache=False,
        )
        write_to_cache(cv)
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
