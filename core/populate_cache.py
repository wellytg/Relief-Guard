"""
core/populate_cache.py — B3: Populate gate2_cache.json for all 10 demo items.

Steps:
  1. Load .env (WATSONX_API_KEY, WATSONX_PROJECT_ID)
  2. For each demo item: run Gate 1 (extract) → build_prompt → call Granite
  3. Parse response; fall back to 0.5 defaults + gate2_error=True on failure
  4. Write all results to data/cache/gate2_cache.json

Run from reliefguard/ root:
    python core/populate_cache.py
"""

import json
import os
import re
import sys

# Ensure the project root is on the path when run directly
_HERE = os.path.dirname(__file__)
_ROOT = os.path.abspath(os.path.join(_HERE, ".."))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

# Load .env before anything else
from dotenv import load_dotenv
load_dotenv(os.path.join(_ROOT, ".env"))

from core.gate1_extractor import extract
from core.gate2_model import build_prompt, write_to_cache
from core.schema import RawInput, ConfidenceVector

_DEMO_PATH = os.path.join(_ROOT, "data", "demo_inputs.json")


def _call_granite(prompt: str) -> dict:
    """Call IBM Granite via chat API and return parsed JSON dict, or {} on failure."""
    from ibm_watsonx_ai import APIClient, Credentials
    from ibm_watsonx_ai.foundation_models import ModelInference

    api_key = os.environ.get("WATSONX_API_KEY", "")
    project_id = os.environ.get("WATSONX_PROJECT_ID", "")
    url = os.environ.get("WATSONX_URL", "https://us-south.ml.cloud.ibm.com")

    if not api_key or not project_id:
        raise EnvironmentError("WATSONX_API_KEY or WATSONX_PROJECT_ID not set")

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
    response_text = response["choices"][0]["message"]["content"]

    # Try direct JSON parse first
    try:
        return json.loads(response_text)
    except json.JSONDecodeError:
        pass

    # Try extracting a JSON object from surrounding text
    match = re.search(r'\{[^{}]+\}', response_text, re.DOTALL)
    if match:
        try:
            return json.loads(match.group())
        except json.JSONDecodeError:
            pass

    return {}


def main():
    with open(_DEMO_PATH, "r", encoding="utf-8") as f:
        demo_items = json.load(f)

    for item in demo_items:
        item_id = item["id"]
        print(f"Processing {item_id} ...", end=" ")

        raw: RawInput = {"id": item_id, "text": item["text"], "url": item.get("url")}
        bundle = extract(raw)

        gate2_error = False
        try:
            prompt = build_prompt(bundle)
            parsed = _call_granite(prompt)
            urgency    = float(parsed.get("urgency_pressure", 0.5))
            imperf     = float(parsed.get("impersonation", 0.5))
            geo        = float(parsed.get("geo_implausible", 0.5))
            tmatch     = float(parsed.get("template_match", 0.5))
            if not parsed:
                gate2_error = True
        except Exception as exc:  # noqa: BLE001
            print(f"[ERROR: {exc}]", end=" ")
            urgency = imperf = geo = tmatch = 0.5
            gate2_error = True

        cv = ConfidenceVector(
            id=item_id,
            urgency_pressure=urgency,
            impersonation=imperf,
            geo_implausible=geo,
            template_match=tmatch,
            gate2_error=gate2_error,
            from_cache=False,   # will be flipped to True by write_to_cache
        )
        write_to_cache(cv)
        status = "gate2_error=True (defaults)" if gate2_error else "OK"
        print(status)

    print("\nDone — gate2_cache.json populated.")


if __name__ == "__main__":
    main()
