"""
tests/test_gate2.py — B5: Gate 2 pytest suite

Tests:
  1. Loading from a populated cache returns from_cache=True
  2. Schema compliance — all required ConfidenceVector keys present for each item
  3. gate2_error state for all 10 cached demo items (expects False when API key
     is available; skips gracefully with a note when running without credentials)
  4. Missing cache file → score() returns gate2_error=True
"""

import json
import os
import sys
import shutil
import pytest

# Ensure repo root is importable when running from tests/ directory
_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from core.gate2_model import load_from_cache, write_to_cache, score
from core.schema import ConfidenceVector

_CACHE_PATH = os.path.join(_ROOT, "data", "cache", "gate2_cache.json")
_REQUIRED_KEYS = {"id", "urgency_pressure", "impersonation", "geo_implausible",
                  "template_match", "gate2_error", "from_cache"}
_ALL_IDS = [
    "scam_001", "scam_002", "scam_003", "scam_004",
    "legit_001", "legit_002", "legit_003",
    "coord_001", "coord_002", "coord_003",
]


# ---------------------------------------------------------------------------
# Test 1 — cache hit returns from_cache=True
# ---------------------------------------------------------------------------

def test_load_from_cache_returns_from_cache_true():
    """A cached entry must have from_cache=True."""
    # Write a known entry
    cv = ConfidenceVector(
        id="_test_item",
        urgency_pressure=0.8,
        impersonation=0.3,
        geo_implausible=0.1,
        template_match=0.9,
        gate2_error=False,
        from_cache=False,
    )
    write_to_cache(cv)

    result = load_from_cache("_test_item")
    assert result is not None, "Expected cache hit, got None"
    assert result["from_cache"] is True, "Expected from_cache=True on cache read-back"

    # Cleanup test entry
    cache_file = _CACHE_PATH
    if os.path.exists(cache_file):
        with open(cache_file, "r", encoding="utf-8") as f:
            data = json.load(f)
        data.pop("_test_item", None)
        with open(cache_file, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)


# ---------------------------------------------------------------------------
# Test 2 — schema compliance for all 10 demo items
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("item_id", _ALL_IDS)
def test_schema_compliance(item_id):
    """Every cached entry must contain all required ConfidenceVector keys."""
    cv = load_from_cache(item_id)
    assert cv is not None, f"No cache entry for {item_id}"
    missing = _REQUIRED_KEYS - set(cv.keys())
    assert not missing, f"{item_id} missing keys: {missing}"
    # Float fields must be in [0.0, 1.0]
    for field in ("urgency_pressure", "impersonation", "geo_implausible", "template_match"):
        val = cv[field]
        assert isinstance(val, float), f"{item_id}.{field} is not a float: {val!r}"
        assert 0.0 <= val <= 1.0, f"{item_id}.{field}={val} out of [0,1] range"


# ---------------------------------------------------------------------------
# Test 3 — gate2_error state for all 10 cached demo items
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("item_id", _ALL_IDS)
def test_gate2_error_state(item_id):
    """
    When WATSONX credentials are present, gate2_error should be False for
    all cached items.  When credentials are absent (CI / no .env), the cache
    will contain gate2_error=True as the correct fallback; we assert the flag
    is a bool and skip the False-only assertion with an informative message.
    """
    cv = load_from_cache(item_id)
    assert cv is not None, f"No cache entry for {item_id}"
    assert isinstance(cv["gate2_error"], bool), "gate2_error must be bool"

    # Determine whether credentials were available during cache population
    has_creds = bool(
        os.environ.get("WATSONX_API_KEY") and os.environ.get("WATSONX_PROJECT_ID")
    )
    if not has_creds:
        pytest.skip(
            f"{item_id}: WATSONX credentials absent — cache populated with defaults "
            f"(gate2_error=True). Re-run after setting WATSONX_API_KEY + WATSONX_PROJECT_ID."
        )

    assert cv["gate2_error"] is False, (
        f"{item_id}: gate2_error=True despite credentials being present. "
        "Re-run core/populate_cache.py to refresh the cache."
    )


# ---------------------------------------------------------------------------
# Test 4 — absent cache file causes score() to return gate2_error=True
# ---------------------------------------------------------------------------

def test_score_returns_error_when_cache_absent(tmp_path, monkeypatch):
    """
    If the cache file does not exist and no live backend is reachable,
    score() must return a ConfidenceVector with gate2_error=True.
    """
    import core.gate2_model as gm

    # Point the module's cache path at a non-existent file
    fake_cache = str(tmp_path / "nonexistent_cache.json")
    monkeypatch.setattr(gm, "_CACHE_PATH", fake_cache)

    # Patch both backends to fail so the fail-closed path is exercised
    def _fail_ollama(prompt):
        raise ConnectionError("Ollama unavailable in test")

    def _fail_watsonx(prompt):
        raise ConnectionError("watsonx unavailable in test")

    monkeypatch.setattr(gm, "_call_ollama", lambda prompt: _fail_ollama(prompt))
    monkeypatch.setattr(gm, "_call_watsonx", lambda prompt: _fail_watsonx(prompt))

    # Also disable watsonx credentials in case backend falls through
    import dotenv
    monkeypatch.setattr(dotenv, "load_dotenv", lambda *a, **kw: False)
    monkeypatch.delenv("WATSONX_API_KEY", raising=False)
    monkeypatch.delenv("WATSONX_PROJECT_ID", raising=False)

    bundle = {
        "id": "missing_item",
        "clean_text": "Test message",
        "domain_age_days": None,
        "redirects_to": None,
        "org_name": None,
        "org_verified": False,
        "phone_present": False,
        "qr_destination": None,
        "gate1_error": False,
    }

    result = gm.score(bundle)
    assert result["gate2_error"] is True, (
        "Expected gate2_error=True when cache is absent and no API credentials"
    )
    assert result["from_cache"] is False
    assert result["id"] == "missing_item"
