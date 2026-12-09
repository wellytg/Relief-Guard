"""
ui/site_manager.py — Manages verified aid sites from data/sites.json.

Freshness rules (same everywhere):
  fresh  = checkin_minutes_ago < 120   → green
  ageing = checkin_minutes_ago < 360   → amber
  stale  = checkin_minutes_ago >= 360  → grey/dashed, "Call before going"

Public API
----------
load_sites() -> list[dict]
    Load sites from data/sites.json and annotate with freshness.

freshness(site: dict) -> str
    Return "fresh" | "ageing" | "stale".

freshness_color(site: dict) -> str
    Return hex colour for the site's freshness.

apply_status_change(role, actor_id, site_id, new_status, sites=None) -> dict
    The ONLY function that writes site status.
    Returns {"allowed": bool, "message": str, "site": dict|None}.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Optional

_DATA_PATH = Path(__file__).parent.parent / "data" / "sites.json"

_logger = logging.getLogger(__name__)

# In-process mutable store (reset on import)
_site_store: list[dict] = []


def _load_from_disk() -> list[dict]:
    try:
        return json.loads(_DATA_PATH.read_text(encoding="utf-8"))
    except Exception:
        return []


def load_sites() -> list[dict]:
    """Load and return sites with freshness annotation."""
    sites = _load_from_disk()
    for s in sites:
        s["freshness"] = freshness(s)
    return sites


def freshness(site: dict) -> str:
    """Return 'fresh', 'ageing', or 'stale' based on checkin_minutes_ago."""
    minutes = site.get("checkin_minutes_ago")
    if minutes is None:
        return "stale"
    if minutes < 120:
        return "fresh"
    if minutes < 360:
        return "ageing"
    return "stale"


def freshness_color(site: dict) -> str:
    """Return hex colour for freshness."""
    f = freshness(site)
    return {"fresh": "#27ae60", "ageing": "#e67e22", "stale": "#7f8c8d"}[f]


def get_live_sites() -> list[dict]:
    """Return the in-process site list (populated by load_sites_into_store)."""
    global _site_store
    if not _site_store:
        _site_store = load_sites()
    return _site_store


def reset_store() -> None:
    """Reset the in-process store (used in tests)."""
    global _site_store
    _site_store = load_sites()


# ---------------------------------------------------------------------------
# Permission gate
# ---------------------------------------------------------------------------

def apply_status_change(
    role: str,
    actor_id: str,
    site_id: str,
    new_status: str,
    sites: Optional[list[dict]] = None,
) -> dict:
    """
    The ONLY function that writes site status.

    Rules:
      - Only a "manager" role may change status.
      - Only the site's own manager_id may change that site's status.

    Returns dict: {"allowed": bool, "message": str, "site": dict | None}
    """
    global _site_store

    if sites is None:
        if not _site_store:
            _site_store = load_sites()
        sites = _site_store

    site = next((s for s in sites if s["id"] == site_id), None)
    if site is None:
        return {
            "allowed": False,
            "message": f"Site '{site_id}' not found.",
            "site": None,
        }

    # Rule 1: Only managers can change status
    if role != "manager":
        msg = (
            f"BLOCKED: role='{role}' cannot change site status. "
            "Only a site manager may do this. Logged as warning."
        )
        _logger.warning("Permission denied: role=%s actor=%s site=%s status=%s",
                        role, actor_id, site_id, new_status)
        return {"allowed": False, "message": msg, "site": None}

    # Rule 2: Only the site's own manager
    if site.get("manager_id") != actor_id:
        msg = (
            f"BLOCKED: manager '{actor_id}' does not own site '{site_id}' "
            f"(owned by '{site.get('manager_id')}'). Logged as warning."
        )
        _logger.warning("Permission denied: actor=%s is not manager of site=%s",
                        actor_id, site_id)
        return {"allowed": False, "message": msg, "site": None}

    # Allowed: apply the change
    site["status"] = new_status
    site["checkin_minutes_ago"] = 0
    site["freshness"] = freshness(site)

    msg = (
        f"ALLOWED: '{site_id}' status set to '{new_status}' by manager '{actor_id}'. "
        f"Check-in reset to 0 min."
    )
    return {"allowed": True, "message": msg, "site": site}
