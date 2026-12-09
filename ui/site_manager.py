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
import math
from pathlib import Path
from typing import Optional

_DATA_PATH = Path(__file__).parent.parent / "data" / "sites.json"
_REPORT_CLUSTERS_PATH = Path(__file__).parent.parent / "data" / "report_clusters.json"

_logger = logging.getLogger(__name__)

# In-process mutable store (reset on import)
_site_store: list[dict] = []
_live_reports: list[dict] = []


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
    _live_reports.clear()


# ---------------------------------------------------------------------------
# Community report clusters & live scan reports
# ---------------------------------------------------------------------------

def load_report_clusters(include_live: bool = True) -> list[dict]:
    """Load report clusters from data/report_clusters.json (plus optional live scans)."""
    try:
        clusters = json.loads(_REPORT_CLUSTERS_PATH.read_text(encoding="utf-8"))
        if not isinstance(clusters, list):
            clusters = []
    except Exception:
        clusters = []

    result = [dict(c) for c in clusters]
    if include_live and _live_reports:
        result.extend(dict(r) for r in _live_reports)
    return result


def record_live_report(
    lat: float,
    lon: float,
    score: int,
    label: str = "Live Resident Scan",
) -> dict:
    """Record a live resident scan into the in-session report feed/heatmap."""
    trust_score = int(score)
    if trust_score <= 30:
        kind = "live_flagged_scan"
    elif trust_score <= 60:
        kind = "live_suspicious_scan"
    else:
        kind = "live_verified_scan"

    entry = {
        "area": label or "Live Resident Scan",
        "label": label or "Live Resident Scan",
        "lat": float(lat),
        "lon": float(lon),
        "reports": 1,
        "scam_reports": 1 if trust_score <= 60 else 0,
        "trust_score": trust_score,
        "kind": kind,
        "live": True,
    }
    _live_reports.append(entry)
    return dict(entry)


def clear_live_reports() -> None:
    """Clear in-session live resident scan reports."""
    _live_reports.clear()


# ---------------------------------------------------------------------------
# Proximity ranking
# ---------------------------------------------------------------------------

def _haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Great-circle distance in kilometers between two WGS84 coordinates."""
    earth_radius_km = 6371.0
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lam = math.radians(lon2 - lon1)
    a = (
        math.sin(d_phi / 2.0) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(d_lam / 2.0) ** 2
    )
    return 2.0 * earth_radius_km * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))


def rank_sites_by_proximity(
    lat: float,
    lon: float,
    sites: list[dict],
    site_type: str = "all",
    fresh_only: bool = False,
) -> list[dict]:
    """
    Filter and rank sites by distance ascending from (lat, lon).

    Annotates returned site copies with `distance_mi`, `distance_km`, and `freshness`.
    """
    normalized_type = (site_type or "all").strip().lower()
    ranked: list[tuple[float, dict]] = []

    for site in sites:
        if site.get("lat") is None or site.get("lon") is None:
            continue

        if normalized_type not in ("", "all"):
            if (site.get("type") or "").strip().lower() != normalized_type:
                continue

        site_freshness = freshness(site)
        if fresh_only and site_freshness != "fresh":
            continue

        dist_km = _haversine_km(float(lat), float(lon), float(site["lat"]), float(site["lon"]))
        dist_mi = dist_km * 0.621371
        annotated = dict(site)
        annotated["freshness"] = site_freshness
        annotated["distance_km"] = round(dist_km, 2)
        annotated["distance_mi"] = round(dist_mi, 2)
        ranked.append((dist_mi, annotated))

    ranked.sort(key=lambda item: item[0])
    return [item[1] for item in ranked]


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

STALE_TRAVEL_WARNING = "Stale: do not travel here until you re-verify by phone."

def format_checkin(site: dict) -> str:
    """
    Return "Last check-in: <relative> (<clock>)" where
    - relative is "just now" for 0 minutes, "<m>m ago" under 60 minutes, "<h>h <m>m ago" for 60 minutes or more (e.g. 540 -> "9h 0m ago");
    - clock is the local wall-clock time of the check-in (datetime.now() minus the minutes) formatted with strftime("%I:%M %p").lstrip("0").
    If checkin_minutes_ago is missing or None, return "Last check-in: unknown".
    """
    from datetime import datetime, timedelta

    checkin_minutes_ago = site.get("checkin_minutes_ago")
    if checkin_minutes_ago is None:
        return "Last check-in: unknown"

    checkin_time = datetime.now() - timedelta(minutes=checkin_minutes_ago)
    relative = ""
    if checkin_minutes_ago == 0:
        relative = "just now"
    elif checkin_minutes_ago < 60:
        relative = f"{checkin_minutes_ago}m ago"
    else:
        hours = checkin_minutes_ago // 60
        minutes = checkin_minutes_ago % 60
        relative = f"{hours}h {minutes}m ago"

    clock = checkin_time.strftime("%I:%M %p").lstrip("0")
    return f"Last check-in: {relative} ({clock})"
