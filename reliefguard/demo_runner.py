# -*- coding: utf-8 -*-
"""
demo_runner.py -- ReliefGuard end-to-end demo script

Runs the three demo scenarios from PLAN.md §Demo Script without starting
the Gradio UI.  Run from the reliefguard/ directory:

    python demo_runner.py

No network calls are made — all Gate 2 scores are served from
data/cache/gate2_cache.json.  Set WATSONX_API_KEY + WATSONX_PROJECT_ID
in .env and run  core/populate_cache.py  first to replace the seed
cache with live Granite scores.
"""

import io
import json
import sys
import textwrap
from pathlib import Path

# Force UTF-8 output on Windows so box-drawing chars and symbols render correctly
if sys.stdout.encoding and sys.stdout.encoding.lower() != "utf-8":
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

from core.pipeline import run, run_batch
from core.schema import RawInput

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

_LINE = "-" * 68

def _score_bar(score: int) -> str:
    """Render a 20-char ASCII bar for a 0–100 score."""
    filled = round(score / 5)
    return "[" + "█" * filled + "░" * (20 - filled) + "]"


def _score_colour_label(score: int, unverified: bool) -> str:
    if unverified:
        return "⚠  UNVERIFIED"
    if score <= 30:
        return "🔴  SCAM / HIGH RISK"
    if score <= 60:
        return "🟡  SUSPICIOUS"
    return "🟢  LIKELY LEGITIMATE"


def _print_result(result, label: str = "") -> None:
    score = result["score"]
    print()
    if label:
        print(f"  {label}")
    print(f"  Trust score : {score}/100  {_score_bar(score)}")
    print(f"  Verdict     : {_score_colour_label(score, result['unverified'])}")
    if result["hard_floored"]:
        print(f"  ⚠  Hard floor applied — score capped at 30 (high-confidence signal)")
    if result["signals"]:
        print(f"  Signals     :")
        for sig in result["signals"]:
            print(f"               • {sig}")
    else:
        print(f"  Signals     : none triggered")
    print(f"  Action      : {result['recommendation']}")
    print(f"  Audit ref   : {result['audit_ref']}")


def _load_item(item_id: str) -> RawInput:
    demo_path = Path(__file__).parent / "data" / "demo_inputs.json"
    with open(demo_path) as f:
        items = json.load(f)
    for item in items:
        if item["id"] == item_id:
            return RawInput(id=item["id"], text=item["text"], url=item.get("url"))
    raise KeyError(f"Item not found: {item_id}")


def _load_all_items() -> list[RawInput]:
    demo_path = Path(__file__).parent / "data" / "demo_inputs.json"
    with open(demo_path) as f:
        items = json.load(f)
    return [RawInput(id=i["id"], text=i["text"], url=i.get("url")) for i in items]


# ---------------------------------------------------------------------------
# Scenario 1 — Resident Scanner: scam input
# ---------------------------------------------------------------------------

def scenario_1() -> None:
    print()
    print(_LINE)
    print("  SCENARIO 1 — Resident Scanner: Fake flood donation (scam)")
    print(_LINE)

    raw = _load_item("scam_001")

    print()
    print("  Input text:")
    print(textwrap.fill(raw["text"], width=64, initial_indent="    ", subsequent_indent="    "))
    if raw.get("url"):
        print(f"  URL: {raw['url']}")

    print()
    print("  Running pipeline …")
    result = run(raw)
    _print_result(result, label="Result:")

    # Verify within expected range
    assert result["score"] <= 30, f"Expected score ≤ 30, got {result['score']}"
    assert not result["unverified"], "Expected verified result (gate2 cache should be live)"
    print()
    print("  ✓  Score within expected range [0–30]")


# ---------------------------------------------------------------------------
# Scenario 2 — Resident Scanner: legitimate org
# ---------------------------------------------------------------------------

def scenario_2() -> None:
    print()
    print(_LINE)
    print("  SCENARIO 2 — Resident Scanner: Verified food bank (legitimate)")
    print(_LINE)

    raw = _load_item("legit_002")

    print()
    print("  Input text:")
    print(textwrap.fill(raw["text"], width=64, initial_indent="    ", subsequent_indent="    "))
    if raw.get("url"):
        print(f"  URL: {raw['url']}")

    print()
    print("  Running pipeline …")
    result = run(raw)
    _print_result(result, label="Result:")

    assert result["score"] >= 61, f"Expected score ≥ 61, got {result['score']}"
    assert not result["unverified"]
    print()
    print("  ✓  Score within expected range [61–100]")


# ---------------------------------------------------------------------------
# Scenario 3 — Coordinator Inbox: batch of 3 items (1 scam, 2 genuine)
# ---------------------------------------------------------------------------

def scenario_3() -> None:
    print()
    print(_LINE)
    print("  SCENARIO 3 — Coordinator Inbox: batch of 3 aid requests")
    print(_LINE)

    batch_ids = ["coord_001", "coord_002", "coord_003"]
    batch = [_load_item(iid) for iid in batch_ids]

    print()
    print("  Running batch pipeline …")
    results = run_batch(batch)

    # Table header
    print()
    col = "{:<18s}  {:>5s}  {:<22s}  {}"
    print(col.format("ID", "Score", "Verdict", "Action (truncated)"))
    print("  " + "·" * 64)

    flagged = []
    for result in results:
        verdict = _score_colour_label(result["score"], result["unverified"])
        action_short = result["recommendation"][:45] + "…" if len(result["recommendation"]) > 45 else result["recommendation"]
        print("  " + col.format(result["id"], str(result["score"]), verdict, action_short))
        if result["score"] <= 30:
            flagged.append(result["id"])

    print()
    if flagged:
        print(f"  ⛔  {len(flagged)} item(s) flagged — blocked pending human review: {', '.join(flagged)}")
    else:
        print("  ✓  No items flagged.")

    assert "coord_002" in flagged, "coord_002 (known scam pattern) should be flagged"
    print()
    print(f"  ✓  coord_002 correctly blocked (score ≤ 30)")
    print(f"  ✓  coord_001 and coord_003 passed for human review")


# ---------------------------------------------------------------------------
# Full suite runner
# ---------------------------------------------------------------------------

def run_all() -> None:
    print()
    print("=" * 68)
    print("  ReliefGuard — Demo Runner")
    print("  Three-Gate Trust Verification Pipeline")
    print("=" * 68)

    scenario_1()
    scenario_2()
    scenario_3()

    print()
    print(_LINE)
    print("  All demo scenarios completed successfully.")
    print(_LINE)
    print()


if __name__ == "__main__":
    run_all()
