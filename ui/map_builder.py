"""
ui/map_builder.py — D7
----------------------
Folium-based map builder for ReliefGuard.

Builds a dark CartoDB-tiled map with:
  - Claimed location pin  (red pulsing CircleMarker)
  - Verified org pins     (green Markers)
  - Flood zone polygons   (blue semi-transparent overlays)

Public API
----------
build_map(
    locations: list[dict],      # [{lat, lon, label, trust_score}, ...]
    org_list:  list[dict],      # [{name, lat, lon}, ...]  (optional)
    flood_zones: list[dict],    # GeoJSON Feature dicts     (optional)
) -> str
    Returns a self-contained HTML string suitable for gr.HTML.

build_resident_map(lat, lon, label, trust_score, flood_zones) -> str
    Convenience wrapper for the single-pin resident view.

build_coordinator_map(locations, flood_zones) -> str
    Convenience wrapper for the batch coordinator view.
"""

from __future__ import annotations

from typing import Optional

import folium


# ---------------------------------------------------------------------------
# Colour helpers
# ---------------------------------------------------------------------------

_CARTO_TILES = (
    "https://{s}.basemaps.cartocdn.com/dark_all/{z}/{x}/{y}{r}.png"
)
_CARTO_ATTR = (
    '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> '
    'contributors &copy; <a href="https://carto.com/attributions">CARTO</a>'
)

_DEFAULT_CENTER = [29.76, -95.37]  # Houston as default fallback
_DEFAULT_ZOOM = 10


def _score_to_color(trust_score: int) -> str:
    """Map a 0–100 trust score to a hex colour."""
    if trust_score <= 30:
        return "#c0392b"   # red
    if trust_score <= 60:
        return "#e67e22"   # amber
    return "#27ae60"       # green


# ---------------------------------------------------------------------------
# Core builder
# ---------------------------------------------------------------------------

def build_map(
    locations: list[dict],
    org_list: Optional[list[dict]] = None,
    flood_zones: Optional[list[dict]] = None,
) -> str:
    """
    Build a Folium dark map and return it as an HTML string.

    Parameters
    ----------
    locations : list of dicts with keys: lat, lon, label, trust_score
    org_list  : list of dicts with keys: name, lat, lon
    flood_zones : list of GeoJSON Feature dicts (geometry + properties)
    """
    org_list = org_list or []
    flood_zones = flood_zones or []

    # Determine map centre
    if locations:
        center = [locations[0]["lat"], locations[0]["lon"]]
    elif org_list:
        center = [org_list[0]["lat"], org_list[0]["lon"]]
    else:
        center = _DEFAULT_CENTER

    fmap = folium.Map(
        location=center,
        zoom_start=_DEFAULT_ZOOM,
        tiles=_CARTO_TILES,
        attr=_CARTO_ATTR,
    )

    # --- flood zone polygons (blue, semi-transparent) ---
    for feature in flood_zones:
        try:
            props = feature.get("properties", {})
            zone_label = props.get("zone", "Flood Zone")
            event_label = props.get("event", "")
            tooltip = f"{zone_label} — {event_label}" if event_label else zone_label
            folium.GeoJson(
                feature,
                style_function=lambda _f: {
                    "fillColor": "#1a73e8",
                    "color": "#0d47a1",
                    "weight": 1.5,
                    "fillOpacity": 0.25,
                },
                tooltip=tooltip,
            ).add_to(fmap)
        except Exception:
            continue

    # --- verified org pins (green markers) ---
    for org in org_list:
        try:
            folium.Marker(
                location=[org["lat"], org["lon"]],
                popup=folium.Popup(org.get("name", "Verified Org"), max_width=200),
                tooltip=org.get("name", "Verified Org"),
                icon=folium.Icon(color="green", icon="info-sign"),
            ).add_to(fmap)
        except Exception:
            continue

    # --- claimed location pins (colour-coded by trust score) ---
    for loc in locations:
        try:
            color = _score_to_color(loc.get("trust_score", 50))
            label = loc.get("label", "Claimed location")
            score = loc.get("trust_score", "?")
            popup_html = (
                f"<b>{label}</b><br>"
                f"Trust score: <span style='color:{color};font-weight:700'>{score}</span>"
            )
            # Pulsing effect via radius + fill
            folium.CircleMarker(
                location=[loc["lat"], loc["lon"]],
                radius=12,
                color=color,
                fill=True,
                fill_color=color,
                fill_opacity=0.85,
                weight=3,
                popup=folium.Popup(popup_html, max_width=220),
                tooltip=f"{label} (score: {score})",
            ).add_to(fmap)
        except Exception:
            continue

    return fmap._repr_html_()  # type: ignore[attr-defined]


# ---------------------------------------------------------------------------
# Convenience wrappers
# ---------------------------------------------------------------------------

def build_resident_map(
    lat: float,
    lon: float,
    label: str,
    trust_score: int,
    flood_zones: Optional[list[dict]] = None,
) -> str:
    """Single-pin map for the resident tab."""
    return build_map(
        locations=[{"lat": lat, "lon": lon, "label": label, "trust_score": trust_score}],
        flood_zones=flood_zones,
    )


def build_coordinator_map(
    locations: list[dict],
    flood_zones: Optional[list[dict]] = None,
) -> str:
    """Multi-pin map for the coordinator tab (pins colour-coded by trust score)."""
    return build_map(locations=locations, flood_zones=flood_zones)
