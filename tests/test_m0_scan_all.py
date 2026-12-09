"""
tests/test_m0_scan_all.py — M0 check
_real_scan_all() must produce 5 FLAGGED, 3 PASS, 2 SUSPICIOUS.
"""

import json
import pathlib
import sys
import os

# Ensure project root on path
_ROOT = str(pathlib.Path(__file__).parent.parent)
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

os.environ.setdefault("DEMO_OFFLINE", "1")

import pytest
from ui.coordinator_view import _real_scan_all


def _load_demo_items() -> list:
    path = pathlib.Path(_ROOT) / "data" / "demo_inputs.json"
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def _flag(row: list) -> str:
    """Return 'FLAGGED', 'PASS', or 'SUSPICIOUS' from a _real_scan_all row."""
    score = row[3]
    flag_cell = row[4]
    if "FLAGGED" in flag_cell:
        return "FLAGGED"
    if "PASS" in flag_cell:
        return "PASS"
    if "SUSPICIOUS" in flag_cell:
        return "SUSPICIOUS"
    if "UNVERIFIED" in flag_cell:
        # Count unverified as whatever score band they fall in
        if score <= 30:
            return "FLAGGED"
        if score <= 60:
            return "SUSPICIOUS"
        return "PASS"
    return "UNKNOWN"


def test_scan_all_verdict_distribution():
    """M0 check: 5 FLAGGED, 3 PASS, 2 SUSPICIOUS across 10 demo items."""
    demo_items = _load_demo_items()
    rows = _real_scan_all(demo_items)

    assert len(rows) == 10, f"Expected 10 rows, got {len(rows)}"

    flags = [_flag(r) for r in rows]
    flagged = flags.count("FLAGGED")
    passing = flags.count("PASS")
    suspicious = flags.count("SUSPICIOUS")

    details = [(rows[i][0], rows[i][3], flags[i]) for i in range(len(rows))]

    assert flagged == 5, (
        f"Expected 5 FLAGGED, got {flagged}. Details: {details}"
    )
    assert passing == 3, (
        f"Expected 3 PASS, got {passing}. Details: {details}"
    )
    assert suspicious == 2, (
        f"Expected 2 SUSPICIOUS, got {suspicious}. Details: {details}"
    )
