"""
ui/weather_feed.py
------------------
Live National Weather Service (NWS) advisory & official forecast link feed
with graceful offline fallback.

Public API
----------
get_weather_advisory(lat=26.625, lon=-81.870, county_label="Lee County, FL") -> dict
    Returns {"status": "live"|"fallback", "note": str|None, "alerts": list[dict],
             "links": list[dict], "summary_html": str}.
"""

from __future__ import annotations

import html
import logging
from typing import Optional

import requests

_logger = logging.getLogger(__name__)

_NWS_ALERTS_URL = "https://api.weather.gov/alerts/active"
_NWS_FORECAST_URL = "https://forecast.weather.gov/MapClick.php"
_USER_AGENT = "ReliefGuard/1.0"
_TIMEOUT_SECONDS = 4
_FALLBACK_NOTE = (
    "Live NWS alert feed unavailable (offline or timed out); "
    "showing official forecast links."
)


def _official_links(lat: float, lon: float, county_label: str) -> list[dict]:
    """Build official NWS / NOAA / NHC / FEMA resource links for a point."""
    forecast_url = f"{_NWS_FORECAST_URL}?lat={lat:.4f}&lon={lon:.4f}"
    return [
        {
            "label": f"NWS Local Forecast ({county_label})",
            "url": forecast_url,
            "description": "Point forecast, radar, and active local hazards",
        },
        {
            "label": "NOAA Water Prediction",
            "url": "https://water.noaa.gov/",
            "description": "River gauges and flood inundation outlook",
        },
        {
            "label": "National Hurricane Center (NHC)",
            "url": "https://www.nhc.noaa.gov/",
            "description": "Tropical cyclones and storm surge advisories",
        },
        {
            "label": "FEMA Disasters",
            "url": "https://www.fema.gov/disaster",
            "description": "Federal disaster declarations and assistance",
        },
    ]


def _parse_alerts(payload: dict, county_label: str) -> list[dict]:
    """Normalize NWS GeoJSON alert features into compact dictionaries."""
    features = payload.get("features") or []
    alerts: list[dict] = []
    for feat in features:
        props = (feat or {}).get("properties") or {}
        geometry = (feat or {}).get("geometry")
        alerts.append(
            {
                "event": str(props.get("event") or "Weather Advisory"),
                "severity": str(props.get("severity") or "Unknown"),
                "urgency": str(props.get("urgency") or "Unknown"),
                "headline": str(props.get("headline") or ""),
                "area": str(props.get("areaDesc") or county_label),
                "expires": str(props.get("expires") or ""),
                "description": str(props.get("description") or "")[:400],
                "geometry": geometry,
            }
        )
    return alerts


def _extract_alert_geometries(payload: dict, alerts: list[dict]) -> list[dict]:
    """Build GeoJSON Feature dicts for NWS alerts that include polygon geometry."""
    features = payload.get("features") or []
    geo_features: list[dict] = []
    for idx, feat in enumerate(features):
        geom = (feat or {}).get("geometry")
        if not geom:
            continue
        alert = alerts[idx] if idx < len(alerts) else {}
        geo_features.append(
            {
                "type": "Feature",
                "geometry": geom,
                "properties": {
                    "event": alert.get("event", "Weather Advisory"),
                    "severity": alert.get("severity", "Unknown"),
                    "headline": alert.get("headline", ""),
                },
            }
        )
    return geo_features


def _severity_color(severity: str) -> str:
    sev = severity.lower()
    if sev in ("extreme", "severe"):
        return "#da1e28"
    if sev == "moderate":
        return "#ff832b"
    return "#4589ff"


def _render_summary_html(
    status: str,
    note: Optional[str],
    alerts: list[dict],
    links: list[dict],
    lat: float,
    lon: float,
    county_label: str,
) -> str:
    """Render Carbon-styled HTML summary card for weather alerts and official links."""
    safe_county = html.escape(county_label)
    badge_bg = "#198038" if status == "live" else "#6f6f6f"
    badge_text = "LIVE NWS FEED" if status == "live" else "OFFLINE / FALLBACK LINKS"

    body_parts: list[str] = []
    if note:
        body_parts.append(
            f'<div style="background:#262626;border-left:3px solid #f1c21b;'
            f'padding:8px 10px;margin:8px 0;font-size:12px;color:#f4f4f4;">'
            f"{html.escape(note)}</div>"
        )

    if status == "live":
        if alerts:
            for alert in alerts[:5]:
                sev = alert["severity"]
                color = _severity_color(sev)
                headline = alert["headline"] or alert["event"]
                body_parts.append(
                    f'<div style="background:#262626;border-left:3px solid {color};'
                    f'padding:8px 10px;margin:6px 0;border-radius:2px;">'
                    f'<div style="font-weight:700;font-size:13px;color:#f4f4f4;">'
                    f'{html.escape(alert["event"])} '
                    f'<span style="font-size:11px;color:{color};">[{html.escape(sev)}]</span>'
                    f"</div>"
                    f'<div style="font-size:12px;color:#c6c6c6;margin-top:2px;">'
                    f"{html.escape(headline)}</div>"
                    f'<div style="font-size:11px;color:#8d8d8d;margin-top:2px;">'
                    f'Area: {html.escape(alert["area"])}'
                    + (
                        f' &middot; Expires: {html.escape(alert["expires"])}'
                        if alert["expires"]
                        else ""
                    )
                    + "</div></div>"
                )
        else:
            body_parts.append(
                '<div style="font-size:12px;color:#a7f0ba;margin:8px 0;">'
                "No active NWS weather alerts reported for this point."
                "</div>"
            )

    links_html = "".join(
        f'<li style="margin:4px 0;">'
        f'<a href="{html.escape(link["url"], quote=True)}" target="_blank" '
        f'rel="noopener noreferrer" style="color:#78a9ff;text-decoration:underline;'
        f'font-weight:600;">{html.escape(link["label"])}</a>'
        f'<span style="color:#a8a8a8;font-size:11px;"> — {html.escape(link["description"])}</span>'
        f"</li>"
        for link in links
    )

    return (
        '<div style="background:rgba(22,22,22,0.94);color:#F4F4F4;'
        'border:1px solid #3d3d3d;border-radius:6px;padding:12px 14px;'
        'font-family:IBM Plex Sans,Segoe UI,sans-serif;">'
        '<div style="display:flex;justify-content:space-between;align-items:center;'
        'flex-wrap:wrap;gap:8px;">'
        f'<div style="font-weight:700;font-size:14px;">Weather &amp; Hazard Feed — {safe_county} '
        f'<span style="font-weight:400;font-size:11px;color:#a8a8a8;">({lat:.4f}, {lon:.4f})</span></div>'
        f'<span style="background:{badge_bg};color:#ffffff;font-size:10px;'
        f'font-weight:700;padding:2px 7px;border-radius:3px;letter-spacing:0.4px;">'
        f"{badge_text}</span>"
        "</div>"
        + "".join(body_parts)
        + '<div style="margin-top:10px;font-size:12px;font-weight:600;color:#c6c6c6;">'
        "Official Forecast &amp; Hazard Portals</div>"
        f'<ul style="margin:4px 0 0 0;padding-left:18px;font-size:12px;">{links_html}</ul>'
        "</div>"
    )


def get_weather_advisory(
    lat: float = 26.625,
    lon: float = -81.870,
    county_label: str = "Lee County, FL",
) -> dict:
    """
    Fetch active NWS alerts for (lat, lon) with graceful offline fallback.

    Always returns direct clickable links to NWS Local Forecast, NOAA Water
    Prediction, NHC, and FEMA Disasters.
    """
    links = _official_links(lat, lon, county_label)
    url = f"{_NWS_ALERTS_URL}?point={lat:.4f},{lon:.4f}"

    try:
        resp = requests.get(
            url,
            headers={
                "User-Agent": _USER_AGENT,
                "Accept": "application/geo+json",
            },
            timeout=_TIMEOUT_SECONDS,
        )
        resp.raise_for_status()
        payload = resp.json()
        alerts = _parse_alerts(payload, county_label)
        alert_geometries = _extract_alert_geometries(payload, alerts)
        status = "live"
        note: Optional[str] = None
    except Exception as exc:
        _logger.debug("NWS live alert fetch failed (%s); using fallback links.", exc)
        alerts = []
        alert_geometries = []
        status = "fallback"
        note = _FALLBACK_NOTE

    summary_html = _render_summary_html(
        status=status,
        note=note,
        alerts=alerts,
        links=links,
        lat=lat,
        lon=lon,
        county_label=county_label,
    )

    return {
        "status": status,
        "note": note,
        "alerts": alerts,
        "alert_geometries": alert_geometries,
        "links": links,
        "summary_html": summary_html,
    }
