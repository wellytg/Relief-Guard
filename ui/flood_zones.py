"""
ui/flood_zones.py
-----------------
Loader for pre-downloaded FEMA-style flood zone GeoJSON files stored in
data/flood_zones/.  No network calls; files are committed to the repo.

Public API
----------
load_flood_zones(county_key=None) -> list[dict]
    Return GeoJSON Feature dicts for the requested county (or all counties).

list_available_zones() -> list[str]
    Return the list of supported county keys.
"""

from __future__ import annotations

import json
from pathlib import Path

# ---------------------------------------------------------------------------
# Internal mapping: county key → relative path from this file's directory
# ---------------------------------------------------------------------------
# This file lives at  reliefguard/ui/flood_zones.py
# GeoJSON files live at  reliefguard/data/flood_zones/<name>.geojson
# So we walk up one level from ui/ to reach the project root.

_UI_DIR = Path(__file__).parent          # reliefguard/ui/
_DATA_DIR = _UI_DIR.parent / "data" / "flood_zones"

_FILE_MAP: dict[str, Path] = {
    "harris_tx":   _DATA_DIR / "harris_co_tx_harvey.geojson",
    "lee_fl":      _DATA_DIR / "lee_co_fl_ian.geojson",
    "buncombe_nc": _DATA_DIR / "buncombe_co_nc_helene.geojson",
    "oklahoma_ok": _DATA_DIR / "oklahoma_co_ok_flood.geojson",
}


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def list_available_zones() -> list[str]:
    """Return list of available county keys."""
    return list(_FILE_MAP.keys())


def load_flood_zones(county_key: str | None = None) -> list[dict]:
    """
    Load flood zone GeoJSON features.

    Parameters
    ----------
    county_key : str or None
        One of "harris_tx", "lee_fl", "buncombe_nc", or None for all.

    Returns
    -------
    list[dict]
        A list of GeoJSON Feature dicts, each containing ``geometry`` and
        ``properties``.  Returns an empty list if the requested file is not
        found (graceful degradation).
    """
    if county_key is not None:
        keys = [county_key]
    else:
        keys = list(_FILE_MAP.keys())

    features: list[dict] = []
    for key in keys:
        path = _FILE_MAP.get(key)
        if path is None or not path.exists():
            # Unknown key or file not on disk — degrade gracefully
            continue
        try:
            collection = json.loads(path.read_text(encoding="utf-8"))
            features.extend(collection.get("features", []))
        except (OSError, json.JSONDecodeError):
            # Corrupt or unreadable file — skip silently
            continue

    return features
