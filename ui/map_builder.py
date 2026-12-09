"""
ui/map_builder.py
-----------------
Folium-based map builder for ReliefGuard.

Tiles: OpenStreetMap (default, no key required).

Public API
----------
build_site_map(sites, flood_zones) -> str
    Returns an HTML string: 6 circles coloured by freshness, flood zone, legend.
    Drawn on page load.

build_resident_map(lat, lon, label, trust_score, flood_zones, nearest_site=None) -> str
    Single-pin map for the resident tab. If nearest_site is provided, draws a
    dashed green line from (lat, lon) to the site.

build_coordinator_map(sites, claim_locations, flood_zones) -> str
    Multi-pin map: circles for sites + squares for scanned claims.

FRESHNESS rules (matches site_manager.py):
  fresh  < 120 min  → green
  ageing < 360 min  → amber
  stale  >= 360 min → grey
"""

from __future__ import annotations

from typing import Optional

import folium
from folium.plugins import FloatImage


_OSM_TILES = "OpenStreetMap"
_DEFAULT_CENTER = [26.625, -81.870]  # Fort Myers, FL
_DEFAULT_ZOOM = 12


# ---------------------------------------------------------------------------
# Freshness helpers
# ---------------------------------------------------------------------------

def _freshness(site: dict) -> str:
    minutes = site.get("checkin_minutes_ago")
    if minutes is None:
        return "stale"
    if minutes < 120:
        return "fresh"
    if minutes < 360:
        return "ageing"
    return "stale"


def _freshness_color(site: dict) -> str:
    return {"fresh": "#27ae60", "ageing": "#e67e22", "stale": "#7f8c8d"}[_freshness(site)]


def _freshness_label(site: dict) -> str:
    f = _freshness(site)
    return {"fresh": "Fresh", "ageing": "Ageing", "stale": "Stale — call before going"}[f]


# ---------------------------------------------------------------------------
# Score colour
# ---------------------------------------------------------------------------

def _score_to_color(trust_score: int) -> str:
    if trust_score <= 30:
        return "#c0392b"
    if trust_score <= 60:
        return "#e67e22"
    return "#27ae60"


# ---------------------------------------------------------------------------
# Shared legend HTML
# ---------------------------------------------------------------------------

def _legend_html() -> str:
    return """
<div style="
  position:fixed; bottom:30px; left:30px; z-index:9999;
  background:rgba(255,255,255,0.95); border:1px solid #ccc;
  border-radius:8px; padding:12px 16px; font-size:13px;
  box-shadow:2px 2px 6px rgba(0,0,0,0.15); min-width:200px;
">
  <div style="font-weight:700; margin-bottom:8px;">Aid Site Freshness</div>
  <div><span style="color:#27ae60; font-weight:700;">&#9679;</span> Fresh (&lt;2 h)</div>
  <div><span style="color:#e67e22; font-weight:700;">&#9679;</span> Ageing (2–6 h)</div>
  <div><span style="color:#7f8c8d; font-weight:700;">&#9679;</span> Stale (&gt;6 h) — call first</div>
  <div style="margin-top:8px; font-weight:700;">Claim Verdict</div>
  <div><span style="color:#c0392b; font-weight:700;">&#9632;</span> FLAGGED</div>
  <div><span style="color:#e67e22; font-weight:700;">&#9632;</span> SUSPICIOUS</div>
  <div><span style="color:#27ae60; font-weight:700;">&#9632;</span> PASS</div>
  <div style="margin-top:8px; font-size:11px; color:#666;">
    Illustrative flood zone (not FEMA data)
  </div>
</div>
"""


# ---------------------------------------------------------------------------
# Site circle builder
# ---------------------------------------------------------------------------

def _add_site_circle(fmap: folium.Map, site: dict) -> None:
    color = _freshness_color(site)
    f = _freshness(site)
    stale = f == "stale"
    minutes = site.get("checkin_minutes_ago", "?")
    confirmations = site.get("confirmations", 0)
    capacity = site.get("capacity", "?")
    status = site.get("status", "open")
    stale_note = "<br><b>⚠️ Call before going</b>" if stale else ""

    popup_html = (
        f"<b>{site['name']}</b><br>"
        f"Type: {site.get('type', '?')}<br>"
        f"Capacity: {capacity}<br>"
        f"Last check-in: {minutes} min ago<br>"
        f"Confirmed by: {confirmations} people<br>"
        f"Status: {status}<br>"
        f"Freshness: {_freshness_label(site)}"
        f"{stale_note}"
    )

    dash = "10 5" if stale else None
    folium.CircleMarker(
        location=[site["lat"], site["lon"]],
        radius=14,
        color=color,
        fill=True,
        fill_color=color,
        fill_opacity=0.75 if not stale else 0.3,
        weight=3,
        dash_array=dash,
        popup=folium.Popup(popup_html, max_width=250),
        tooltip=f"{site['name']} [{_freshness_label(site)}]",
    ).add_to(fmap)


# ---------------------------------------------------------------------------
# Flood zone layer
# ---------------------------------------------------------------------------

def _add_flood_zones(fmap: folium.Map, flood_zones: list[dict]) -> None:
    for feature in flood_zones:
        try:
            folium.GeoJson(
                feature,
                style_function=lambda _f: {
                    "fillColor": "#1a73e8",
                    "color": "#0d47a1",
                    "weight": 1.5,
                    "fillOpacity": 0.20,
                },
                tooltip="Illustrative flood zone (not FEMA data)",
            ).add_to(fmap)
        except Exception:
            continue


# ---------------------------------------------------------------------------
# build_site_map — on-load, 6 sites + flood zone + legend
# ---------------------------------------------------------------------------

def build_site_map(
    sites: list[dict],
    flood_zones: Optional[list[dict]] = None,
) -> str:
    """Build the always-on-load site map (resident and coordinator shared base)."""
    flood_zones = flood_zones or []

    fmap = folium.Map(
        location=_DEFAULT_CENTER,
        zoom_start=_DEFAULT_ZOOM,
        tiles=_OSM_TILES,
    )

    _add_flood_zones(fmap, flood_zones)

    for site in sites:
        _add_site_circle(fmap, site)

    # Legend
    fmap.get_root().html.add_child(folium.Element(_legend_html()))

    return fmap._repr_html_()  # type: ignore[attr-defined]


# ---------------------------------------------------------------------------
# build_resident_map — single claim pin + optional line to nearest site
# ---------------------------------------------------------------------------

def build_resident_map(
    lat: float,
    lon: float,
    label: str,
    trust_score: int,
    flood_zones: Optional[list[dict]] = None,
    sites: Optional[list[dict]] = None,
    nearest_site: Optional[dict] = None,
) -> str:
    """
    Single-pin map for the resident tab.
    Always draws the 6 sites and flood zone.
    If nearest_site is provided, draws a dashed green line from the claim pin.
    """
    flood_zones = flood_zones or []
    sites = sites or []

    fmap = folium.Map(
        location=[lat, lon],
        zoom_start=_DEFAULT_ZOOM,
        tiles=_OSM_TILES,
    )

    _add_flood_zones(fmap, flood_zones)

    for site in sites:
        _add_site_circle(fmap, site)

    # Claim pin
    color = _score_to_color(trust_score)
    popup_html = (
        f"<b>{label}</b><br>"
        f"Trust score: <span style='color:{color};font-weight:700'>{trust_score}</span>"
    )
    folium.CircleMarker(
        location=[lat, lon],
        radius=12,
        color=color,
        fill=True,
        fill_color=color,
        fill_opacity=0.9,
        weight=3,
        popup=folium.Popup(popup_html, max_width=220),
        tooltip=f"{label} (score: {trust_score})",
    ).add_to(fmap)

    # Dashed green line to nearest verified site
    if nearest_site:
        folium.PolyLine(
            locations=[[lat, lon], [nearest_site["lat"], nearest_site["lon"]]],
            color="#27ae60",
            weight=2,
            dash_array="8 4",
            tooltip=f"Verified help: {nearest_site['name']}",
        ).add_to(fmap)

    fmap.get_root().html.add_child(folium.Element(_legend_html()))

    return fmap._repr_html_()  # type: ignore[attr-defined]


# ---------------------------------------------------------------------------
# build_coordinator_map — sites + claim squares
# ---------------------------------------------------------------------------

def build_coordinator_map(
    sites: list[dict],
    claim_locations: Optional[list[dict]] = None,
    flood_zones: Optional[list[dict]] = None,
) -> str:
    """
    Coordinator map: circles for verified sites, squares for scanned claims.
    claim_locations: [{lat, lon, label, trust_score, signals}]
    """
    flood_zones = flood_zones or []
    claim_locations = claim_locations or []

    fmap = folium.Map(
        location=_DEFAULT_CENTER,
        zoom_start=_DEFAULT_ZOOM,
        tiles=_OSM_TILES,
    )

    _add_flood_zones(fmap, flood_zones)

    for site in sites:
        _add_site_circle(fmap, site)

    # Claim squares (use DivIcon for square shape)
    for loc in claim_locations:
        try:
            score = loc.get("trust_score", 50)
            color = _score_to_color(score)
            label = loc.get("label", "Claim")
            signals = loc.get("signals", [])
            signals_html = "".join(f"<li>{s}</li>" for s in signals[:5]) if signals else "<li>—</li>"
            popup_html = (
                f"<b>{label}</b><br>"
                f"Score: <span style='color:{color};font-weight:700'>{score}</span><br>"
                f"Signals:<ul style='margin:4px 0;padding-left:14px'>{signals_html}</ul>"
            )
            # Square marker via DivIcon
            icon = folium.DivIcon(
                html=(
                    f'<div style="width:16px;height:16px;background:{color};'
                    f'border:2px solid #fff;box-shadow:0 0 3px rgba(0,0,0,0.5);'
                    f'transform:rotate(0deg);"></div>'
                ),
                icon_size=(16, 16),
                icon_anchor=(8, 8),
            )
            folium.Marker(
                location=[loc["lat"], loc["lon"]],
                icon=icon,
                popup=folium.Popup(popup_html, max_width=250),
                tooltip=f"{label} (score: {score})",
            ).add_to(fmap)
        except Exception:
            continue

    fmap.get_root().html.add_child(folium.Element(_legend_html()))

    return fmap._repr_html_()  # type: ignore[attr-defined]


# ---------------------------------------------------------------------------
# Legacy wrappers kept for backward compatibility
# ---------------------------------------------------------------------------

def build_map(
    locations: list[dict],
    org_list=None,
    flood_zones=None,
) -> str:
    """Legacy: build a simple map with CircleMarkers from locations."""
    flood_zones = flood_zones or []
    fmap = folium.Map(
        location=_DEFAULT_CENTER if not locations else [locations[0]["lat"], locations[0]["lon"]],
        zoom_start=_DEFAULT_ZOOM,
        tiles=_OSM_TILES,
    )
    _add_flood_zones(fmap, flood_zones)
    for loc in locations:
        color = _score_to_color(loc.get("trust_score", 50))
        folium.CircleMarker(
            location=[loc["lat"], loc["lon"]],
            radius=12,
            color=color,
            fill=True,
            fill_color=color,
            fill_opacity=0.85,
            weight=3,
            popup=folium.Popup(f"{loc.get('label','?')} (score: {loc.get('trust_score','?')})", max_width=220),
            tooltip=f"{loc.get('label','?')} (score: {loc.get('trust_score','?')})",
        ).add_to(fmap)
    return fmap._repr_html_()  # type: ignore[attr-defined]
