"""
core/check_granite.py — Prove the live Granite connection.

Respects RG_BACKEND (default: ollama) and RG_MODEL (default: granite4:tiny-h).
Prints: backend, model_id, timestamp_utc, four scores, response_time_s.
Exit 0 on success, 1 on failure.
"""

import json
import os
import re
import sys
import time
import datetime

# Allow running from the reliefguard/ root
_HERE = os.path.dirname(__file__)
_ROOT = os.path.abspath(os.path.join(_HERE, ".."))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from dotenv import load_dotenv
load_dotenv(os.path.join(_ROOT, ".env"))


_TEST_PROMPT = (
    "You are a trust signal analyser for disaster relief content.\n"
    "Score the following signals 0.0 to 1.0.\n"
    "Return JSON only. No explanation.\n"
    "\n"
    "Message: Urgent! Send cash via Zelle to reliefhelp@gmail.com\n"
    "Org name mentioned: None\n"
    "Domain: None\n"
    "\n"
    "Output format:\n"
    "{\n"
    '  "urgency_pressure": <float>,\n'
    '  "impersonation": <float>,\n'
    '  "geo_implausible": <float>,\n'
    '  "template_match": <float>\n'
    "}"
)

_WATSONX_MODEL_ID = "ibm/granite-4-h-small"
_DEFAULT_OLLAMA_MODEL = "granite4:tiny-h"
_OLLAMA_URL = "http://127.0.0.1:11434/api/chat"


def _call_ollama(model_id: str) -> tuple[str, float]:
    """Call Ollama and return (response_text, elapsed_seconds)."""
    import requests as _req
    payload = {
        "model": model_id,
        "messages": [{"role": "user", "content": _TEST_PROMPT}],
        "format": "json",
        "stream": False,
        "options": {"temperature": 0},
    }
    t0 = time.time()
    resp = _req.post(_OLLAMA_URL, json=payload, timeout=60)
    elapsed = time.time() - t0
    resp.raise_for_status()
    data = resp.json()
    return data["message"]["content"], elapsed


def _call_watsonx(model_id: str) -> tuple[str, float]:
    """Call watsonx.ai and return (response_text, elapsed_seconds)."""
    from ibm_watsonx_ai import APIClient, Credentials
    from ibm_watsonx_ai.foundation_models import ModelInference

    api_key = os.environ.get("WATSONX_API_KEY", "")
    project_id = os.environ.get("WATSONX_PROJECT_ID", "")
    url = os.environ.get("WATSONX_URL", "https://us-south.ml.cloud.ibm.com")

    if not api_key or not project_id:
        raise ValueError("WATSONX_API_KEY or WATSONX_PROJECT_ID not set in environment / .env")

    creds = Credentials(url=url, api_key=api_key)
    client = APIClient(creds)
    model = ModelInference(
        model_id=model_id,
        api_client=client,
        project_id=project_id,
        validate=False,
    )

    t0 = time.time()
    response = model.chat(
        messages=[{"role": "user", "content": _TEST_PROMPT}],
        params={"max_tokens": 150},
    )
    elapsed = time.time() - t0
    return response["choices"][0]["message"]["content"], elapsed


def main() -> int:
    backend = os.environ.get("RG_BACKEND", "ollama").lower()

    if backend == "watsonx":
        model_id = _WATSONX_MODEL_ID
    else:
        model_id = os.environ.get("RG_MODEL", _DEFAULT_OLLAMA_MODEL)

    try:
        if backend == "watsonx":
            response_text, elapsed = _call_watsonx(model_id)
        else:
            response_text, elapsed = _call_ollama(model_id)

        # Parse four scores
        try:
            parsed = json.loads(response_text)
        except json.JSONDecodeError:
            match = re.search(r'\{[^{}]+\}', response_text, re.DOTALL)
            parsed = json.loads(match.group()) if match else {}

        scores = {
            k: float(parsed.get(k, "?"))
            for k in ("urgency_pressure", "impersonation", "geo_implausible", "template_match")
        }

        print(f"backend:          {backend}")
        print(f"model_id:         {model_id}")
        print(f"timestamp_utc:    {datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')}")
        print(f"urgency_pressure: {scores['urgency_pressure']}")
        print(f"impersonation:    {scores['impersonation']}")
        print(f"geo_implausible:  {scores['geo_implausible']}")
        print(f"template_match:   {scores['template_match']}")
        print(f"response_time_s:  {elapsed:.2f}")
        return 0

    except Exception as exc:
        print(f"ERROR: {exc}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
