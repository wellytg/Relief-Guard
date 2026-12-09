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


# ---------------------------------------------------------------------------
# Test 5 — explanation parsing (present vs absent) and resilient JSON parsing
# ---------------------------------------------------------------------------

def test_parse_scores_explanation_present_and_resilient(tmp_path, monkeypatch):
    """explanation is parsed when present (including wrapped/extra text) and cached."""
    import core.gate2_model as gm

    raw_response = (
        "Analysis complete:\n"
        "```json\n"
        "{\n"
        '  "urgency_pressure": 0.9,\n'
        '  "impersonation": 0.85,\n'
        '  "geo_implausible": 0.1,\n'
        '  "template_match": 0.75,\n'
        '  "explanation": "Claims Red Cross affiliation but redirects to an unverified domain.",\n'
        "}\n"
        "```\n"
    )
    parsed = gm._parse_scores(raw_response)
    assert parsed["urgency_pressure"] == pytest.approx(0.9)
    assert parsed["impersonation"] == pytest.approx(0.85)
    assert parsed["geo_implausible"] == pytest.approx(0.1)
    assert parsed["template_match"] == pytest.approx(0.75)
    assert parsed["explanation"] == "Claims Red Cross affiliation but redirects to an unverified domain."

    fake_cache = str(tmp_path / "gate2_cache.json")
    monkeypatch.setattr(gm, "_CACHE_PATH", fake_cache)
    monkeypatch.setenv("RG_BACKEND", "ollama")
    monkeypatch.setattr(gm, "_call_ollama", lambda prompt: raw_response)

    bundle = {
        "id": "live_test_exp_1",
        "clean_text": "Urgent Red Cross aid transfer",
        "domain_age_days": 2,
        "redirects_to": "redcross-help-claim.xyz",
        "org_name": "Red Cross",
        "org_verified": False,
        "phone_present": False,
        "qr_destination": None,
        "gate1_error": False,
        "red_flags": [],
    }
    first = gm.score(bundle)
    assert first["gate2_error"] is False
    assert first["from_cache"] is False
    assert first.get("explanation") == "Claims Red Cross affiliation but redirects to an unverified domain."

    # Subsequent call hits cache and preserves explanation
    second = gm.score(bundle)
    assert second["from_cache"] is True
    assert second.get("explanation") == first.get("explanation")


@pytest.mark.parametrize(
    "raw_response",
    [
        '{"urgency_pressure": 0.2, "impersonation": 0.1, "geo_implausible": 0.0, "template_match": 0.1}',
        '{"urgency_pressure": 0.2, "impersonation": 0.1, "geo_implausible": 0.0, "template_match": 0.1, "explanation": ""}',
        '{"urgency_pressure": 0.2, "impersonation": 0.1, "geo_implausible": 0.0, "template_match": 0.1, "explanation": null}',
    ],
)
def test_parse_scores_explanation_omitted_when_absent(raw_response, tmp_path, monkeypatch):
    """When explanation is absent or empty, parsing and score() gracefully omit it."""
    import core.gate2_model as gm

    parsed = gm._parse_scores(raw_response)
    assert "explanation" not in parsed
    assert parsed["urgency_pressure"] == pytest.approx(0.2)

    fake_cache = str(tmp_path / "gate2_cache.json")
    monkeypatch.setattr(gm, "_CACHE_PATH", fake_cache)
    monkeypatch.setenv("RG_BACKEND", "ollama")
    monkeypatch.setattr(gm, "_call_ollama", lambda prompt: raw_response)

    bundle = {
        "id": "live_test_no_exp",
        "clean_text": "Official shelter open until 8pm",
        "domain_age_days": 3650,
        "redirects_to": "redcross.org",
        "org_name": "Red Cross",
        "org_verified": True,
        "phone_present": False,
        "qr_destination": None,
        "gate1_error": False,
        "red_flags": [],
    }
    cv = gm.score(bundle)
    assert cv["gate2_error"] is False
    assert "explanation" not in cv
    assert _REQUIRED_KEYS <= set(cv.keys())


# ---------------------------------------------------------------------------
# Test 6 — out-of-range floats clamped to [0.0, 1.0]
# ---------------------------------------------------------------------------

def test_parse_scores_clamps_out_of_range_floats():
    """Out-of-range and non-finite floats must be clamped to [0.0, 1.0]."""
    import core.gate2_model as gm

    raw_response = json.dumps({
        "urgency_pressure": 1.75,
        "impersonation": -0.35,
        "geo_implausible": "2.4",
        "template_match": "-0.01",
    })
    parsed = gm._parse_scores(raw_response)
    assert parsed["urgency_pressure"] == 1.0
    assert parsed["impersonation"] == 0.0
    assert parsed["geo_implausible"] == 1.0
    assert parsed["template_match"] == 0.0

    # NaN / invalid strings fall back safely to 0.5 within [0.0, 1.0]
    malformed = '{"urgency_pressure": "not-a-number", "impersonation": true, "geo_implausible": 0.4, "template_match": 99}'
    parsed_malformed = gm._parse_scores(malformed)
    assert parsed_malformed["urgency_pressure"] == 0.5
    assert parsed_malformed["impersonation"] == 0.5
    assert parsed_malformed["geo_implausible"] == 0.4
    assert parsed_malformed["template_match"] == 1.0


# ---------------------------------------------------------------------------
# Test 7 — prompt safety (no PII) and context inclusion
# ---------------------------------------------------------------------------

@pytest.mark.parametrize(
    "raw_text",
    [
        "John Smith at john.smith@example.com needs help, call 555-123-4567",
        "Maria Garcia, email maria@gmail.com, call +1-800-555-9876 for Fort Myers shelter",
    ],
)
def test_build_prompt_no_pii_and_includes_context(raw_text, monkeypatch):
    """Prompt strips PII (and never leaks site phone numbers) while including domain/org/site context."""
    import re
    from core.gate1_extractor import strip_pii
    import core.gate2_model as gm

    clean = strip_pii(raw_text)
    bundle = {
        "id": "live_ctx_test",
        "clean_text": clean,
        "domain_age_days": 3,
        "redirects_to": "fema-aid-now.com",
        "org_name": "FEMA",
        "org_verified": False,
        "phone_present": True,
        "qr_destination": None,
        "gate1_error": False,
        "red_flags": [],
        "location_hint": "Fort Myers, FL",
    }
    prompt = gm.build_prompt(bundle)

    email_re = re.compile(r"[\w.\-]+@[\w.\-]+\.\w+")
    phone_re = re.compile(r"\b\d{3}[-.\s]?\d{3}[-.\s]?\d{4}\b")
    assert not email_re.search(prompt), f"Email leaked into prompt: {prompt}"
    assert not phone_re.search(prompt), f"Phone leaked into prompt: {prompt}"
    assert "(239) 555-" not in prompt, "Site phone number leaked into prompt"

    # Required context fields present
    assert "FEMA" in prompt
    assert "Org domain verified: False" in prompt
    assert "fema-aid-now.com" in prompt
    assert "Location hint: Fort Myers, FL" in prompt
    assert "Eastbank Community Shelter" in prompt
    assert "26.634" in prompt
    assert '"explanation"' in prompt

    # Fallback when sites file is absent
    monkeypatch.setattr(gm, "_SITES_PATH", str(os.path.join(_ROOT, "data", "nonexistent_sites.json")))
    fallback_prompt = gm.build_prompt(bundle)
    assert "None available" in fallback_prompt
    assert "fema-aid-now.com" in fallback_prompt
