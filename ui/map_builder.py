"""
ui/map_builder.py
-----------------
Folium-based map builder for ReliefGuard.

Tiles: OpenStreetMap (default, no key required).

Public API
----------
build_site_map(sites, flood_zones) -> str
    Returns an HTML string: circles coloured by freshness, flood zone, legend.
    Drawn on page load.

build_resident_map(lat, lon, label, trust_score, flood_zones, nearest_site=None) -> str
    Single-pin map for the resident tab. If nearest_site is provided, draws a
    dashed green line from (lat, lon) to the site.

build_coordinator_map(sites, claim_locations, flood_zones) -> str
    Multi-pin map: circles for sites + squares for scanned claims.

build_aid_and_risk_map(sites, flood_zones=None, report_clusters=None, claim_pin=None,
                       nearest_site=None, claim_locations=None, center=None, zoom=12) -> str
    Map-first layered view with toggleable FeatureGroups and Community Report Heatmap.

FRESHNESS rules (matches site_manager.py):
  fresh  < 120 min  → green
  ageing < 360 min  → amber
  stale  >= 360 min → grey
"""

from __future__ import annotations

import html
from typing import Optional

import folium
from folium.plugins import FloatImage, Fullscreen, HeatMap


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

def _legend_html(show_claims: bool = True, show_multi_hazard: bool = True) -> str:
    claims_section = ""
    if show_claims:
        claims_section = """
  <div style="margin-top:8px; font-weight:700;">Claim Verdict</div>
  <div><span style="color:#c0392b; font-weight:700;">&#9632;</span> FLAGGED</div>
  <div><span style="color:#e67e22; font-weight:700;">&#9632;</span> SUSPICIOUS</div>
  <div><span style="color:#27ae60; font-weight:700;">&#9632;</span> PASS</div>"""

    hazard_section = ""
    if show_multi_hazard:
        hazard_section = """
  <div style="margin-top:8px; font-weight:700;">Hazard Overlays</div>
  <div><span style="color:#1a73e8; font-weight:700;">&#9644;</span> Flood Zone (Illustrative)</div>
  <div><span style="color:#8a3ffc; font-weight:700;">&#9644;</span> Hurricane Wind Swath</div>
  <div><span style="color:#da1e28; font-weight:700;">&#9644;</span> Tornado Track / Alert</div>"""

    return f"""
<div style="
  position:fixed; bottom:24px; left:24px; z-index:9999;
  background:rgba(22,22,22,0.92); color:#F4F4F4; border:1px solid #3d3d3d;
  border-radius:8px; padding:12px 16px; font-size:12px;
  box-shadow:0 4px 12px rgba(0,0,0,0.4); min-width:215px;
  font-family:IBM Plex Sans,Segoe UI,sans-serif;
">
  <div style="font-weight:700; margin-bottom:6px;">Aid Site Freshness</div>
  <div><span style="color:#27ae60; font-weight:700;">&#9679;</span> Fresh (&lt;2 h)</div>
  <div><span style="color:#e67e22; font-weight:700;">&#9679;</span> Ageing (2–6 h)</div>
  <div><span style="color:#7f8c8d; font-weight:700;">&#9679;</span> Stale (&gt;6 h) — call first</div>{hazard_section}{claims_section}
  <div style="margin-top:8px; font-size:11px; color:#a8a8a8;">
    Demo overlays are illustrative (live NWS alerts overlay separately)
  </div>
</div>
"""


# ---------------------------------------------------------------------------
# Layer & marker helpers
# ---------------------------------------------------------------------------

def _add_site_circle(target: folium.Map | folium.FeatureGroup, site: dict) -> None:
    from ui.site_manager import format_checkin, STALE_TRAVEL_WARNING
    color = _freshness_color(site)
    f = _freshness(site)
    stale = f == "stale"
    name = html.escape(str(site.get("name", "Verified Aid Site")))
    address = html.escape(str(site.get("address") or "—"))
    phone = html.escape(str(site.get("phone") or "—"))
    site_type = html.escape(str(site.get("type", "?")))
    capacity = html.escape(str(site.get("capacity", "?")))
    status = html.escape(str(site.get("status", "open")))
    minutes = html.escape(str(site.get("checkin_minutes_ago", "?")))
    confirmations = html.escape(str(site.get("confirmations", 0)))
    fresh_label = html.escape(_freshness_label(site))

    distance_line = ""
    if site.get("distance_mi") is not None:
        distance_line = f"Distance: {html.escape(str(site['distance_mi']))} mi<br>"
    elif site.get("distance_km") is not None:
        distance_line = f"Distance: {html.escape(str(round(float(site['distance_km']) * 0.621371, 2)))} mi<br>"

    directions_url = f"https://www.google.com/maps/dir/?api=1&destination={site['lat']},{site['lon']}"
    caps = site.get("capabilities") or []
    caps_txt = (
        f"Features: {html.escape(', '.join(str(c).replace('_', ' ') for c in caps))}<br>"
        if caps
        else ""
    )
    stale_note = "<br><b>&#9888;&#65039; " + html.escape(STALE_TRAVEL_WARNING) + "</b>" if stale else ""

    popup_html = (
        f"<b>{name}</b><br>"
        f"Address: {address}<br>"
        f"Phone: {phone}<br>"
        f"Type: {site_type}<br>"
        f"Capacity: {capacity}<br>"
        f"Status: {status}<br>"
        f"{caps_txt}"
        f"{distance_line}"
        f"{html.escape(format_checkin(site))} ({fresh_label})<br>"
        f"Confirmed by: {confirmations} people"
        f"{stale_note}"
        f"<br><a href='{directions_url}' target='_blank' rel='noopener noreferrer'><b>&#128205; Directions</b></a>"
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
        popup=folium.Popup(popup_html, max_width=280),
        tooltip=f"{site.get('name', 'Site')} [{_freshness_label(site)}]",
    ).add_to(target)


def _add_flood_zones(target: folium.Map | folium.FeatureGroup, flood_zones: list[dict]) -> None:
    for feature in flood_zones:
        try:
            props = feature.get("properties") or {}
            if props.get("hazard_type") in ("tornado_track", "hurricane_swath"):
                continue
            event = html.escape(str(props.get("event") or "Illustrative flood zone (not FEMA data)"))
            folium.GeoJson(
                feature,
                style_function=lambda _f: {
                    "fillColor": "#1a73e8",
                    "color": "#0d47a1",
                    "weight": 1.5,
                    "fillOpacity": 0.20,
                },
                tooltip=event,
            ).add_to(target)
        except Exception:
            continue


def _add_storm_swath_zones(target: folium.Map | folium.FeatureGroup, hazard_zones: list[dict]) -> int:
    """Draw illustrative hurricane wind-swath (purple) and tornado track (crimson) overlays."""
    added = 0
    for feature in hazard_zones:
        try:
            props = feature.get("properties") or {}
            htype = props.get("hazard_type")
            if htype not in ("tornado_track", "hurricane_swath"):
                continue
            event = html.escape(str(props.get("event") or htype.replace("_", " ").title()))
            is_tornado = htype == "tornado_track"
            fill = "#da1e28" if is_tornado else "#8a3ffc"
            stroke = "#a2191f" if is_tornado else "#6929c4"
            folium.GeoJson(
                feature,
                style_function=lambda _f, fc=fill, sc=stroke: {
                    "fillColor": fc,
                    "color": sc,
                    "weight": 2.0,
                    "dashArray": "5 4",
                    "fillOpacity": 0.18,
                },
                tooltip=event,
            ).add_to(target)
            added += 1
        except Exception:
            continue
    return added


def _add_claim_pin(
    target: folium.Map | folium.FeatureGroup,
    claim_pin: dict,
    nearest_site: Optional[dict] = None,
) -> None:
    lat = claim_pin["lat"]
    lon = claim_pin["lon"]
    label = claim_pin.get("label", "Scanned Claim")
    trust_score = int(claim_pin.get("trust_score", 50))
    color = _score_to_color(trust_score)
    safe_label = html.escape(str(label))

    popup_html = (
        f"<b>{safe_label}</b><br>"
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
    ).add_to(target)

    if nearest_site and nearest_site.get("lat") is not None and nearest_site.get("lon") is not None:
        folium.PolyLine(
            locations=[[lat, lon], [nearest_site["lat"], nearest_site["lon"]]],
            color="#27ae60",
            weight=2,
            dash_array="8 4",
            tooltip=f"Verified help: {nearest_site.get('name', 'Nearest Site')}",
        ).add_to(target)


def _add_claim_square(target: folium.Map | folium.FeatureGroup, loc: dict) -> None:
    score = int(loc.get("trust_score", 50))
    color = _score_to_color(score)
    label = loc.get("label", "Claim")
    signals = loc.get("signals", [])
    signals_html = (
        "".join(f"<li>{html.escape(str(s))}</li>" for s in signals[:5])
        if signals
        else "<li>—</li>"
    )
    popup_html = (
        f"<b>{html.escape(str(label))}</b><br>"
        f"Score: <span style='color:{color};font-weight:700'>{score}</span><br>"
        f"Signals:<ul style='margin:4px 0;padding-left:14px'>{signals_html}</ul>"
    )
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
    ).add_to(target)


# ---------------------------------------------------------------------------
# build_aid_and_risk_map — map-first layered view with HeatMap + LayerControl
# ---------------------------------------------------------------------------

def _alert_event_color(event_name: str, severity: str) -> str:
    ev = (event_name or "").lower()
    if "tornado" in ev:
        return "#da1e28"
    if any(k in ev for k in ("hurricane", "tropical", "typhoon", "storm surge")):
        return "#8a3ffc"
    if "flood" in ev or "flash" in ev:
        return "#0f62fe"
    if (severity or "").lower() in ("extreme", "severe"):
        return "#ff832b"
    return "#f1c21b"


def _add_alert_zones(target: folium.Map | folium.FeatureGroup, alert_geometries: list[dict]) -> None:
    for feature in alert_geometries:
        try:
            props = feature.get("properties") or {}
            raw_event = str(props.get("event") or "NWS Weather Alert")
            raw_severity = str(props.get("severity") or "")
            event = html.escape(raw_event)
            severity = html.escape(raw_severity)
            color = _alert_event_color(raw_event, raw_severity)
            folium.GeoJson(
                feature,
                style_function=lambda _f, c=color: {
                    "fillColor": c,
                    "color": c,
                    "weight": 2.5,
                    "dashArray": "6 4",
                    "fillOpacity": 0.18,
                },
                tooltip=f"NWS Alert: {event} ({severity})" if severity else f"NWS Alert: {event}",
            ).add_to(target)
        except Exception:
            continue


def _add_user_pin(target: folium.Map | folium.FeatureGroup, user_pin: dict) -> None:
    lat = user_pin["lat"]
    lon = user_pin["lon"]
    label = html.escape(str(user_pin.get("label") or "Your Location"))
    icon = folium.DivIcon(
        html=(
            '<div style="width:16px;height:16px;border-radius:50%;background:#0f62fe;'
            'border:3px solid #ffffff;box-shadow:0 0 6px rgba(15,98,254,0.8);"></div>'
        ),
        icon_size=(16, 16),
        icon_anchor=(8, 8),
    )
    folium.Marker(
        location=[lat, lon],
        icon=icon,
        popup=folium.Popup(f"<b>{label}</b>", max_width=200),
        tooltip=label,
    ).add_to(target)


import re

def _render_map_html(fmap: folium.Map, height_px: int = 580) -> str:
    """Render Folium HTML with explicit height and allowfullscreen iframe attribute."""
    raw_html = fmap._repr_html_()  # type: ignore[attr-defined]
    raw_html = re.sub(r'<span style="color:#565656">Make this Notebook Trusted to load map: File -> Trust Notebook</span>', '', raw_html)
    raw_html = raw_html.replace(
        "padding-bottom:60%;",
        f"height:{int(height_px)}px;min-height:420px;",
        1,
    )
    raw_html = raw_html.replace(
        "<iframe ",
        '<iframe allowfullscreen="true" webkitallowfullscreen="true" mozallowfullscreen="true" ',
        1,
    )
    return raw_html


def build_aid_and_risk_map(
    sites: list[dict],
    flood_zones: Optional[list[dict]] = None,
    report_clusters: Optional[list[dict]] = None,
    claim_pin: Optional[dict] = None,
    nearest_site: Optional[dict] = None,
    claim_locations: Optional[list[dict]] = None,
    center: Optional[list[float]] = None,
    zoom: int = _DEFAULT_ZOOM,
    alert_geometries: Optional[list[dict]] = None,
    user_pin: Optional[dict] = None,
    height_px: int = 580,
) -> str:
    """
    Build the unified map-first Folium HTML with toggleable layers:
      - Verified Shelters & Food
      - Flood Risk Zones
      - Active NWS Alert Zones (when alert_geometries is present)
      - Community Report Heatmap (folium.plugins.HeatMap)
      - Scanned Claims (when claim_pin or claim_locations is present)
    """
    flood_zones = flood_zones or []
    report_clusters = report_clusters or []
    claim_locations = claim_locations or []
    alert_geometries = alert_geometries or []

    if center and len(center) >= 2:
        map_center = [float(center[0]), float(center[1])]
    elif claim_pin and claim_pin.get("lat") is not None and claim_pin.get("lon") is not None:
        map_center = [float(claim_pin["lat"]), float(claim_pin["lon"])]
    elif user_pin and user_pin.get("lat") is not None and user_pin.get("lon") is not None:
        map_center = [float(user_pin["lat"]), float(user_pin["lon"])]
    else:
        map_center = list(_DEFAULT_CENTER)

    fmap = folium.Map(
        location=map_center,
        zoom_start=zoom,
        tiles=_OSM_TILES,
    )

    flood_group = folium.FeatureGroup(name="Flood Risk Zones", show=True)
    _add_flood_zones(flood_group, flood_zones)
    flood_group.add_to(fmap)

    swath_group = folium.FeatureGroup(name="Tornado & Wind Swath Zones", show=True)
    if _add_storm_swath_zones(swath_group, flood_zones) > 0:
        swath_group.add_to(fmap)

    if alert_geometries:
        alerts_group = folium.FeatureGroup(name="Active NWS Alert Zones", show=True)
        _add_alert_zones(alerts_group, alert_geometries)
        alerts_group.add_to(fmap)

    sites_group = folium.FeatureGroup(name="Verified Shelters & Food", show=True)
    for site in sites:
        _add_site_circle(sites_group, site)
    if user_pin and user_pin.get("lat") is not None and user_pin.get("lon") is not None:
        _add_user_pin(sites_group, user_pin)
    sites_group.add_to(fmap)

    heatmap_group = folium.FeatureGroup(name="Community Report Heatmap", show=True)
    heat_points: list[list[float]] = []
    for cluster in report_clusters:
        if cluster.get("lat") is None or cluster.get("lon") is None:
            continue
        raw_weight = cluster.get("scam_reports") or cluster.get("reports") or 1
        heat_points.append(
            [float(cluster["lat"]), float(cluster["lon"]), max(1.0, float(raw_weight))]
        )
    if heat_points:
        HeatMap(
            heat_points,
            radius=24,
            blur=16,
            min_opacity=0.35,
        ).add_to(heatmap_group)
    heatmap_group.add_to(fmap)

    has_claims = bool(claim_pin or claim_locations)
    if has_claims:
        claims_group = folium.FeatureGroup(name="Scanned Claims", show=True)
        if claim_pin and claim_pin.get("lat") is not None and claim_pin.get("lon") is not None:
            _add_claim_pin(claims_group, claim_pin, nearest_site=nearest_site)
        for loc in claim_locations:
            try:
                _add_claim_square(claims_group, loc)
            except Exception:
                continue
        claims_group.add_to(fmap)

    Fullscreen(
        position="topleft",
        title="Expand map to full screen",
        title_cancel="Exit full screen",
        force_separate_button=True,
    ).add_to(fmap)
    folium.LayerControl(collapsed=False).add_to(fmap)
    fmap.get_root().html.add_child(folium.Element(_legend_html(show_claims=has_claims)))

    return _render_map_html(fmap, height_px=height_px)


# ---------------------------------------------------------------------------
# build_site_map — on-load, sites + flood zone + legend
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

    fmap.get_root().html.add_child(folium.Element(_legend_html(show_claims=False)))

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
    Always draws the sites and flood zone.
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

    _add_claim_pin(
        fmap,
        {"lat": lat, "lon": lon, "label": label, "trust_score": trust_score},
        nearest_site=nearest_site,
    )

    fmap.get_root().html.add_child(folium.Element(_legend_html(show_claims=True)))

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

    for loc in claim_locations:
        try:
            _add_claim_square(fmap, loc)
        except Exception:
            continue

    fmap.get_root().html.add_child(folium.Element(_legend_html(show_claims=True)))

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
