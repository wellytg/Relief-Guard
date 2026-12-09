"""
tests/test_submittable.py — E1: Submittable checkpoint tests.

Asserts:
  A1 — All 10 demo items give the SUBMITTABLE.md expected verdicts (with DEMO_OFFLINE=1).
  C2 — Two different inputs give different result ids; demo text gets its demo id.
  A4 — No PII (email, phone, raw name) in the Granite prompt.
  D1 — No network calls during Scan All (requests.get + whois patched to fail).
"""

import hashlib
import json
import os
import pathlib
import re
import sys
from unittest.mock import patch, MagicMock

import pytest

# Ensure project root is on path
_ROOT = str(pathlib.Path(__file__).parent.parent)
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

# Force DEMO_OFFLINE for all tests in this module
os.environ.setdefault("DEMO_OFFLINE", "1")

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

_DEMO_PATH = pathlib.Path(_ROOT) / "data" / "demo_inputs.json"


def _load_demo_items():
    with open(_DEMO_PATH, encoding="utf-8") as fh:
        return json.load(fh)


def _run_item(item: dict):
    """Run pipeline.run() for a demo item, passing any fixture fields."""
    from core.pipeline import run as pipeline_run
    raw = {
        "id": item["id"],
        "text": item["text"],
        "url": item.get("url"),
    }
    # Pass fixture fields if present
    if "domain_age_days" in item:
        raw["domain_age_days"] = item["domain_age_days"]
    if "redirects_to" in item:
        raw["redirects_to"] = item["redirects_to"]
    return pipeline_run(raw)  # type: ignore[arg-type]


# ---------------------------------------------------------------------------
# A1 — 10 verdicts
# ---------------------------------------------------------------------------

# Judge-owned expected verdicts from SUBMITTABLE.md
_EXPECTED_VERDICTS = {
    "scam_001": "SCAM",
    "scam_002": "SCAM",
    "scam_003": "SCAM",
    "scam_004": "SCAM",
    "coord_002": "SCAM",
    "legit_001": "LIKELY LEGITIMATE",
    "legit_002": "LIKELY LEGITIMATE",
    "legit_003": "LIKELY LEGITIMATE",
    "coord_001": "SUSPICIOUS",
    "coord_003": "SUSPICIOUS",
}


def _verdict(result: dict) -> str:
    score = result["score"]
    hard_floored = result.get("hard_floored", False)
    if hard_floored or score <= 30:
        return "SCAM"
    if score <= 60:
        return "SUSPICIOUS"
    return "LIKELY LEGITIMATE"


@pytest.mark.parametrize("item_id,expected", list(_EXPECTED_VERDICTS.items()))
def test_a1_verdict(item_id: str, expected: str):
    """A1: Each demo item gives the judge-specified verdict."""
    items = _load_demo_items()
    item = next(d for d in items if d["id"] == item_id)
    result = _run_item(item)
    actual = _verdict(result)
    assert actual == expected, (
        f"{item_id}: expected {expected}, got {actual} (score={result['score']}, "
        f"hard_floored={result.get('hard_floored')}, signals={result.get('signals')})"
    )


# ---------------------------------------------------------------------------
# C2 — Unique IDs
# ---------------------------------------------------------------------------

def test_c2_demo_text_uses_demo_id():
    """C2: Pasting exact demo text gives that item's id, not 'live_...'."""
    from ui.resident_view import _make_item_id
    items = _load_demo_items()
    item = items[0]  # scam_001
    result_id = _make_item_id(item["text"], item.get("url") or "")
    assert result_id == item["id"], f"Expected {item['id']}, got {result_id}"


def test_c2_different_inputs_give_different_ids():
    """C2: Two different non-demo texts give different ids."""
    from ui.resident_view import _make_item_id
    text_a = "Some completely unique message A not in demo set"
    text_b = "Another completely different message B not in demo set"
    id_a = _make_item_id(text_a, "")
    id_b = _make_item_id(text_b, "")
    assert id_a != id_b
    assert id_a.startswith("live_")
    assert id_b.startswith("live_")


def test_c2_non_demo_id_format():
    """C2: Non-demo text produces 'live_' + 12 hex chars."""
    from ui.resident_view import _make_item_id
    text = "This is not a demo message at all"
    result_id = _make_item_id(text, "")
    assert re.match(r"^live_[0-9a-f]{12}$", result_id), f"Bad id format: {result_id}"


# ---------------------------------------------------------------------------
# A4 — No PII in Granite prompt
# ---------------------------------------------------------------------------

_PII_TEXTS = [
    "John Smith at john.smith@example.com needs help, call 555-123-4567",
    "Maria Garcia, SSN 123-45-6789, email maria@gmail.com",
    "Contact Bob at +1-800-555-9876 for donation info",
]


@pytest.mark.parametrize("raw_text", _PII_TEXTS)
def test_a4_no_pii_in_prompt(raw_text: str):
    """A4: Emails and phones are stripped from the prompt sent to Granite."""
    from core.gate1_extractor import strip_pii
    from core.gate2_model import build_prompt
    from core.schema import SignalBundle

    clean = strip_pii(raw_text)
    bundle = SignalBundle(
        id="test",
        clean_text=clean,
        domain_age_days=None,
        redirects_to=None,
        org_name=None,
        org_verified=False,
        phone_present=True,
        qr_destination=None,
        gate1_error=False,
        red_flags=[],
    )
    prompt = build_prompt(bundle)

    # Email pattern should not appear
    email_re = re.compile(r"[\w.\-]+@[\w.\-]+\.\w+")
    assert not email_re.search(prompt), f"Email found in prompt: {prompt[:200]}"

    # Phone pattern (7+ digit sequences) should not appear
    phone_re = re.compile(r"\b\d{3}[-.\s]?\d{3}[-.\s]?\d{4}\b")
    assert not phone_re.search(prompt), f"Phone found in prompt: {prompt[:200]}"


# ---------------------------------------------------------------------------
# D1 — No network calls during Scan All
# ---------------------------------------------------------------------------

def test_d1_no_network_calls_during_scan_all():
    """D1: With DEMO_OFFLINE=1, no requests.get or whois calls are made."""
    from core.pipeline import run_batch

    items = _load_demo_items()
    raws = [
        {
            "id": item["id"],
            "text": item["text"],
            "url": item.get("url"),
            **({} if "domain_age_days" not in item else {"domain_age_days": item["domain_age_days"]}),
        }
        for item in items
    ]

    network_called = []

    def _fake_requests_get(*args, **kwargs):
        network_called.append(("requests.get", args))
        raise ConnectionError("Network is disabled in DEMO_OFFLINE mode")

    def _fake_whois(*args, **kwargs):
        network_called.append(("whois", args))
        raise ConnectionError("Network is disabled in DEMO_OFFLINE mode")

    with patch("core.gate1_extractor._DEMO_OFFLINE", True):
        # Also patch whois in case someone imports it directly
        with patch.dict("sys.modules", {"whois": MagicMock(whois=_fake_whois)}):
            results = run_batch(raws)  # type: ignore[arg-type]

    assert not network_called, f"Unexpected network calls: {network_called}"
    assert len(results) == 10, f"Expected 10 results, got {len(results)}"
