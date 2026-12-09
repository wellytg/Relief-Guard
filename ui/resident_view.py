# ui/resident_view.py — Map-First Aid & Scam Scanner (Track D)

from __future__ import annotations

import hashlib
import html
import json
import math
import pathlib
import re
import sys
from typing import Optional

sys.path.insert(0, str(pathlib.Path(__file__).parent.parent))

import gradio as gr
from core.pipeline import run as pipeline_run
from core.schema import RawInput

_DEMO_PATH = pathlib.Path(__file__).parent.parent / "data" / "demo_inputs.json"

_ZONE_DEFAULTS: dict[str, tuple[str, float, float, str]] = {
    "lee_fl": ("33901", 26.6250, -81.8700, "Lee County, FL"),
    "harris_tx": ("77002", 29.7604, -95.3698, "Harris County, TX"),
    "buncombe_nc": ("28801", 35.5951, -82.5515, "Buncombe County, NC"),
    "all": ("33901", 26.6250, -81.8700, "Lee County, FL (All Flood Zones)"),
}

_PRESETS: dict[str, tuple[str, str]] = {
    "fake_second_harvest": (
        "URGENT: Second Harvest FL flood emergency! Donate now via QR code or "
        "CashApp $shfbrelief — matching donations end tonight in Fort Myers 33901!",
        "http://secondharvest-relief-help.info/donate",
    ),
    "fake_fema": (
        "FEMA approved relief payout — you qualify for $3,400. Confirm identity "
        "and bank details at fema-disasterrelief.org/claim to receive funds within 24 hours.",
        "http://fema-disasterrelief.org/claim",
    ),
    "legit_second_harvest": (
        "Second Harvest Food Bank is distributing emergency food boxes to flood-affected "
        "households in Lee County. No registration required. Locations at secondharvestfl.org.",
        "https://www.secondharvestfl.org/disaster-relief",
    ),
    "grassroots_church": (
        "Aid request from Westside Community Church: 200 displaced residents need cots "
        "and water purification tablets. Contact pastor Mike at church office 555-0142.",
        "",
    ),
}


def _load_demo_index() -> dict[str, str]:
    try:
        with open(_DEMO_PATH, encoding="utf-8") as fh:
            items = json.load(fh)
        return {item["text"]: item["id"] for item in items}
    except Exception:
        return {}


_DEMO_INDEX: dict[str, str] = _load_demo_index()


def _make_item_id(text: str, url: str) -> str:
    """Return deterministic demo ID for known demo text, else live_<12-hex-chars>."""
    if text in _DEMO_INDEX:
        return _DEMO_INDEX[text]
    h = hashlib.sha256((text + (url or "")).encode("utf-8")).hexdigest()
    return f"live_{h[:12]}"


try:
    from ui.flood_zones import load_flood_zones
    from ui.geocoder import geocode
    from ui.map_builder import build_aid_and_risk_map
    from ui.site_manager import (
        freshness,
        get_live_sites,
        load_report_clusters,
        rank_sites_by_proximity,
        record_live_report,
    )
    from ui.weather_feed import get_weather_advisory
    _MAP_AVAILABLE = True
except Exception:
    _MAP_AVAILABLE = False


# ---------------------------------------------------------------------------
# Location, proximity & geo helpers
# ---------------------------------------------------------------------------

def _haversine(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Return approximate distance in km between two lat/lon points."""
    radius_km = 6371.0
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    a = (
        math.sin(dphi / 2) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2
    )
    return radius_km * 2 * math.asin(math.sqrt(a))


def _find_nearest_site(lat: float, lon: float, need_type: str, sites: list) -> dict | None:
    """Find the nearest non-stale site matching need_type (food/shelter)."""
    non_stale = [s for s in sites if freshness(s) != "stale"]
    if not non_stale:
        return None

    typed = [s for s in non_stale if s.get("type") == need_type]
    candidates = typed if typed else non_stale

    nearest = min(
        candidates,
        key=lambda s: _haversine(lat, lon, s["lat"], s["lon"]),
    )
    copy_site = dict(nearest)
    copy_site["distance_km"] = round(_haversine(lat, lon, nearest["lat"], nearest["lon"]), 2)
    return copy_site


def _guess_need_type(text: str) -> str:
    text_lower = text.lower()
    if any(
        w in text_lower
        for w in ("food", "meal", "nutrition", "pantry", "kitchen", "hunger", "harvest", "plate", "grocer", "water")
    ):
        return "food"
    return "shelter"


def _resolve_location(zip_code: str, flood_zone_key: str) -> tuple[float, float, str]:
    """Resolve user (lat, lon, display_label) from ZIP with flood-zone fallback."""
    zone_key = flood_zone_key if flood_zone_key in _ZONE_DEFAULTS else "lee_fl"
    default_zip, default_lat, default_lon, default_label = _ZONE_DEFAULTS[zone_key]
    cleaned_zip = (zip_code or "").strip()

    if cleaned_zip and _MAP_AVAILABLE:
        try:
            coords = geocode(cleaned_zip)
            if coords and coords.get("lat") is not None and coords.get("lon") is not None:
                label = default_label if cleaned_zip[:5] == default_zip else f"ZIP {cleaned_zip[:5]}"
                return float(coords["lat"]), float(coords["lon"]), label
        except Exception:
            pass

    return default_lat, default_lon, default_label


def _load_zone_features(flood_zone_key: str) -> list[dict]:
    if not _MAP_AVAILABLE:
        return []
    key = None if flood_zone_key == "all" else flood_zone_key
    try:
        return load_flood_zones(key)
    except Exception:
        return []


# ---------------------------------------------------------------------------
# Pipeline runner
# ---------------------------------------------------------------------------

def _real_run(
    text: str,
    url: str,
    user_zip: Optional[str] = None,
    user_lat: Optional[float] = None,
    user_lon: Optional[float] = None,
    live_lookup: Optional[bool] = None,
) -> dict:
    """Run core.pipeline.run() for user text/URL and location/lookup context."""
    item_id = _make_item_id(text, url.strip())
    demo_extra: dict = {}
    if item_id in {v for v in _DEMO_INDEX.values()}:
        try:
            with open(_DEMO_PATH, encoding="utf-8") as fh:
                items = json.load(fh)
            demo = next((d for d in items if d["id"] == item_id), None)
            if demo:
                if "domain_age_days" in demo:
                    demo_extra["domain_age_days"] = demo["domain_age_days"]
                if "redirects_to" in demo:
                    demo_extra["redirects_to"] = demo["redirects_to"]
        except Exception:
            pass

    raw: RawInput = {
        "id": item_id,
        "text": text,
        "url": url.strip() or None,
        "user_zip": (user_zip or "").strip() or None,
        "user_lat": user_lat,
        "user_lon": user_lon,
        **demo_extra,  # type: ignore[misc]
    }
    if live_lookup is not None:
        raw["live_lookup"] = bool(live_lookup)

    result = pipeline_run(raw)
    return dict(result)


# ---------------------------------------------------------------------------
# Shared Carbon HTML rendering helpers (reused by coordinator_view.py)
# ---------------------------------------------------------------------------

def score_color(score: int) -> str:
    """Return Carbon hex colour for a trust score (0-100)."""
    if score <= 30:
        return "#fa4d56"
    if score <= 60:
        return "#f1c21b"
    return "#42be65"


def status_label(score: int, hard_floored: bool) -> str:
    """Map trust score and hard_floored flag to verdict label."""
    if hard_floored or score <= 30:
        return "SCAM"
    if score <= 60:
        return "SUSPICIOUS"
    return "LIKELY LEGITIMATE"


def render_score_bar_html(score: int) -> str:
    """Render segmented Carbon trust score bar with positioned pointer."""
    clamped = max(0, min(100, int(score)))
    return (
        '<div class="rg-score-bar">'
        '<div class="rg-segment-scam" title="0–30: Scam"></div>'
        '<div class="rg-segment-suspicious" title="31–60: Suspicious"></div>'
        '<div class="rg-segment-legit" title="61–100: Likely Legitimate"></div>'
        f'<div class="rg-score-pointer" style="left: {clamped}%"></div>'
        "</div>"
        '<div style="display:flex;justify-content:space-between;font-size:0.7rem;color:#8d8d8d;">'
        "<span>0 (Scam)</span><span>30</span><span>60</span><span>100 (Verified)</span>"
        "</div>"
    )


def render_check_matrix_html(checks: list[dict]) -> str:
    """Render VirusTotal / urlscan style check matrix table."""
    if not checks:
        return '<div style="font-size:0.82rem;color:#8d8d8d;">No structured check rows returned.</div>'

    badge_cls_map = {
        "PASS": "rg-check-pass",
        "WARN": "rg-check-warn",
        "FAIL": "rg-check-fail",
        "INFO": "rg-check-info",
    }
    rows_html: list[str] = []
    for chk in checks:
        name = html.escape(str(chk.get("name", "Check")))
        status = str(chk.get("status", "INFO")).upper()
        detail = html.escape(str(chk.get("detail", "—")))
        badge_cls = badge_cls_map.get(status, "rg-check-info")
        rows_html.append(
            "<tr>"
            f'<td style="font-weight:600;white-space:nowrap">{name}</td>'
            f'<td><span class="rg-check-badge {badge_cls}">{html.escape(status)}</span></td>'
            f'<td style="color:#c6c6c6">{detail}</td>'
            "</tr>"
        )

    return (
        '<table class="rg-check-table">'
        "<thead><tr><th>Inspector Check</th><th>Status</th><th>Evidence &amp; Detail</th></tr></thead>"
        f"<tbody>{''.join(rows_html)}</tbody>"
        "</table>"
    )


def render_signal_chips_html(signals: list[str], score: int) -> str:
    """Render Carbon signal chips (.rg-chip-red / amber / green)."""
    if not signals:
        return '<span class="rg-chip rg-chip-green">No risk signals triggered</span>'

    chips: list[str] = []
    for sig in signals:
        text = str(sig)
        safe = html.escape(text)
        low = text.lower()
        if "verified organisation" in low or "official" in low:
            cls = "rg-chip-green"
        elif text.startswith("(code)") or score <= 30:
            cls = "rg-chip-red"
        else:
            cls = "rg-chip-amber"
        chips.append(f'<span class="rg-chip {cls}">{safe}</span>')
    return f'<div class="rg-chips-wrap">{"".join(chips)}</div>'


def _render_nearby_sites_html(sites: list[dict], location_label: str) -> str:
    """Render Nearby Verified Aid cards sorted by proximity."""
    safe_loc = html.escape(location_label)
    if not sites:
        return (
            '<div class="rg-card">'
            f'<div class="rg-section-title">Nearby Verified Aid ({safe_loc})</div>'
            '<div class="rg-banner rg-banner-warn" style="margin-bottom:0">'
            "No verified aid sites match the current Site Type / Freshness filters. "
            "Try unchecking <b>Fresh only (&lt;2h)</b> or selecting <b>All</b>."
            "</div></div>"
        )

    cards: list[str] = []
    for site in sites:
        name = html.escape(str(site.get("name", "Verified Aid Site")))
        site_type = html.escape(str(site.get("type", "?")).upper())
        status = html.escape(str(site.get("status", "open")).upper())
        address = html.escape(str(site.get("address") or "Address unavailable"))
        phone = html.escape(str(site.get("phone") or "—"))
        capacity = html.escape(str(site.get("capacity", "?")))
        minutes = html.escape(str(site.get("checkin_minutes_ago", "?")))
        dist = site.get("distance_km")
        dist_str = f"{dist:.2f} km" if isinstance(dist, (int, float)) else "—"

        fresh = site.get("freshness") or freshness(site)
        if fresh == "fresh":
            fresh_cls, fresh_txt = "rg-freshness-fresh", f"FRESH · {minutes}m ago"
        elif fresh == "ageing":
            fresh_cls, fresh_txt = "rg-freshness-ageing", f"AGEING · {minutes}m ago"
        else:
            fresh_cls, fresh_txt = "rg-freshness-stale", f"STALE · {minutes}m ago (call first)"

        status_color = "#42be65" if status == "OPEN" else ("#f1c21b" if status in ("FULL", "LIMITED") else "#fa4d56")

        cards.append(
            '<div class="rg-site-card">'
            '<div class="rg-site-card-header">'
            f'<div><div class="rg-site-name">{name}</div>'
            f'<div style="font-size:0.72rem;color:#a8a8a8;margin-top:1px;">'
            f'<span class="rg-mono" style="color:#78a9ff">{dist_str}</span> · '
            f'{site_type} · Status: <span style="color:{status_color};font-weight:700">{status}</span>'
            f"</div></div>"
            f'<span class="rg-freshness-badge {fresh_cls}">{fresh_txt}</span>'
            "</div>"
            f'<div class="rg-site-meta">'
            f"📍 {address}<br>"
            f"📞 {phone} · Capacity: {capacity}"
            "</div>"
            "</div>"
        )

    return (
        '<div class="rg-card">'
        '<div class="rg-section-title">'
        f'<span>Nearby Verified Aid — {safe_loc}</span>'
        f'<span class="rg-chip rg-chip-blue">{len(sites)} site(s)</span>'
        "</div>"
        f'<div class="rg-site-list">{"".join(cards)}</div>'
        "</div>"
    )


def _render_weather_html(lat: float, lon: float, county_label: str) -> str:
    """Fetch and render Carbon Weather & Flood Advisory HTML."""
    if not _MAP_AVAILABLE:
        return '<div class="rg-card">Weather feed unavailable.</div>'
    try:
        advisory = get_weather_advisory(lat=lat, lon=lon, county_label=county_label)
        return str(advisory.get("summary_html") or "")
    except Exception:
        return (
            '<div class="rg-card">'
            '<div class="rg-banner rg-banner-warn" style="margin-bottom:0">'
            "Weather advisory temporarily unavailable."
            "</div></div>"
        )


def _render_result(result: dict, nearest_site: dict | None = None) -> str:
    """Render Carbon dark VirusTotal/urlscan/Scamadviser-style Threat Verdict card."""
    score = int(result["score"])
    color = score_color(score)
    status = status_label(score, bool(result.get("hard_floored")))
    chip_cls = "rg-chip-red" if status == "SCAM" else ("rg-chip-amber" if status == "SUSPICIOUS" else "rg-chip-green")

    unverified_banner = ""
    if result.get("unverified"):
        unverified_banner = (
            '<div class="rg-banner rg-banner-warn">'
            "⚠️ <b>UNVERIFIED</b> — one or more checks could not complete. "
            "Fail-closed defaults were applied; verify independently."
            "</div>"
        )

    nearby_html = ""
    if nearest_site and status in ("SCAM", "SUSPICIOUS"):
        minutes = html.escape(str(nearest_site.get("checkin_minutes_ago", "?")))
        dist = nearest_site.get("distance_km")
        dist_txt = f"{dist:.2f} km away, " if isinstance(dist, (int, float)) else ""
        nearby_html = (
            '<div class="rg-banner rg-banner-green">'
            f"✅ <b>Verified help nearby:</b> {html.escape(str(nearest_site['name']))} "
            f"({html.escape(str(nearest_site.get('type', '?')))}, {dist_txt}"
            f"checked in {minutes} min ago)<br>"
            f"<span style='font-size:0.78rem;color:#c6f6d5'>"
            f"📍 {html.escape(str(nearest_site.get('address') or '—'))} · "
            f"📞 {html.escape(str(nearest_site.get('phone') or '—'))}"
            "</span></div>"
        )

    live_note = result.get("live_lookup_note")
    live_note_html = ""
    if live_note:
        live_note_html = (
            '<div class="rg-banner rg-banner-info" style="margin-top:10px;margin-bottom:0">'
            f"🌐 <b>WHOIS / Redirect Telemetry:</b> {html.escape(str(live_note))}"
            "</div>"
        )

    explanation = html.escape(
        str(result.get("explanation") or "No detailed explanation available.")
    )
    recommendation = html.escape(str(result.get("recommendation") or ""))
    audit_ref = html.escape(str(result.get("audit_ref") or ""))
    checks_html = render_check_matrix_html(result.get("checks") or [])
    signals_html = render_signal_chips_html(result.get("signals") or [], score)
    bar_html = render_score_bar_html(score)

    return f"""
{unverified_banner}
{nearby_html}
<div class="rg-card">
  <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:12px;margin-bottom:10px;">
    <div style="display:flex;align-items:center;gap:14px;">
      <div style="background:#1c1c1c;border:2px solid {color};color:{color};border-radius:6px;
                  min-width:68px;height:56px;padding:0 10px;display:flex;align-items:center;
                  justify-content:center;font-size:1.45rem;font-weight:700;" class="rg-mono">
        {score}
      </div>
      <div>
        <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;">
          <span style="font-size:1.15rem;font-weight:700;color:{color};">{status}</span>
          <span class="rg-chip {chip_cls}">Score {score}/100</span>
        </div>
        <div style="font-size:0.78rem;color:#a8a8a8;margin-top:2px;">
          Threat Intelligence Verdict &amp; Policy Check Matrix
        </div>
      </div>
    </div>
    <div class="rg-mono" style="font-size:0.72rem;color:#8d8d8d;">Ref: {audit_ref}</div>
  </div>

  {bar_html}

  <div style="margin-top:12px;padding:10px 12px;background:#1c1c1c;border:1px solid #3d3d3d;border-radius:4px;">
    <div style="font-size:0.75rem;text-transform:uppercase;letter-spacing:0.05em;color:#8d8d8d;margin-bottom:4px;">
      Assessment Summary
    </div>
    <div style="font-size:0.86rem;line-height:1.5;color:#F4F4F4;">{explanation}</div>
  </div>

  <div style="margin-top:12px;">
    <div style="font-size:0.75rem;text-transform:uppercase;letter-spacing:0.05em;color:#8d8d8d;margin-bottom:6px;">
      Inspector Check Matrix
    </div>
    {checks_html}
  </div>

  {live_note_html}

  <div style="margin-top:12px;">
    <div style="font-size:0.75rem;text-transform:uppercase;letter-spacing:0.05em;color:#8d8d8d;margin-bottom:6px;">
      Detected Signals
    </div>
    {signals_html}
  </div>

  <div style="margin-top:12px;padding:10px 12px;background:#1c1c1c;border-left:3px solid {color};border-radius:4px;">
    <div style="font-size:0.75rem;text-transform:uppercase;letter-spacing:0.05em;color:#8d8d8d;margin-bottom:2px;">
      Recommended Action
    </div>
    <div style="font-size:0.85rem;color:#F4F4F4;">{recommendation}</div>
  </div>
</div>
"""


# ---------------------------------------------------------------------------
# Map + Sidebar Refresh Helpers
# ---------------------------------------------------------------------------

def _build_map_and_panels(
    zip_code: str,
    flood_zone_key: str,
    site_type: str,
    fresh_only: bool,
    claim_pin: Optional[dict] = None,
    nearest_site: Optional[dict] = None,
) -> tuple[str, str, str]:
    """Return (map_html, nearby_sites_html, weather_html) for current filters."""
    lat, lon, loc_label = _resolve_location(zip_code, flood_zone_key)

    if not _MAP_AVAILABLE:
        return "", '<div class="rg-card">Map modules unavailable.</div>', ""

    try:
        all_sites = get_live_sites()
        ranked_sites = rank_sites_by_proximity(
            lat=lat,
            lon=lon,
            sites=all_sites,
            site_type=site_type,
            fresh_only=bool(fresh_only),
        )
        flood_zones = _load_zone_features(flood_zone_key)
        clusters = load_report_clusters(include_live=True)
        center = (
            [float(claim_pin["lat"]), float(claim_pin["lon"])]
            if claim_pin and claim_pin.get("lat") is not None and claim_pin.get("lon") is not None
            else [lat, lon]
        )
        map_html = build_aid_and_risk_map(
            sites=ranked_sites,
            flood_zones=flood_zones,
            report_clusters=clusters,
            claim_pin=claim_pin,
            nearest_site=nearest_site,
            center=center,
            zoom=12,
        )
    except Exception:
        ranked_sites = []
        map_html = ""

    nearby_html = _render_nearby_sites_html(ranked_sites, loc_label)
    weather_html = _render_weather_html(lat, lon, loc_label)
    return map_html, nearby_html, weather_html


# ---------------------------------------------------------------------------
# Event handlers
# ---------------------------------------------------------------------------

def _on_refresh_map(
    zip_code: str,
    flood_zone_key: str,
    site_type: str,
    fresh_only: bool,
) -> tuple[str, str, str]:
    return _build_map_and_panels(zip_code, flood_zone_key, site_type, fresh_only)


def _on_zone_change(
    flood_zone_key: str,
    site_type: str,
    fresh_only: bool,
) -> tuple[str, str, str, str]:
    default_zip = _ZONE_DEFAULTS.get(flood_zone_key, _ZONE_DEFAULTS["lee_fl"])[0]
    map_html, nearby_html, weather_html = _build_map_and_panels(
        default_zip, flood_zone_key, site_type, fresh_only
    )
    return default_zip, map_html, nearby_html, weather_html


def _on_submit(
    text: str,
    url: str,
    zip_code: str,
    flood_zone_key: str,
    site_type: str,
    fresh_only: bool,
    live_lookup: bool,
) -> tuple[str, str, str, str]:
    user_lat, user_lon, _ = _resolve_location(zip_code, flood_zone_key)

    if not (text or "").strip():
        empty_html = (
            '<div class="rg-card" style="color:#a8a8a8;">'
            "Paste a suspicious message, donation request, or URL above and click "
            "<b>🔍 Scan &amp; Verify</b>."
            "</div>"
        )
        map_html, nearby_html, weather_html = _build_map_and_panels(
            zip_code, flood_zone_key, site_type, fresh_only
        )
        return empty_html, map_html, nearby_html, weather_html

    result = _real_run(
        text=text,
        url=url or "",
        user_zip=zip_code,
        user_lat=user_lat,
        user_lon=user_lon,
        live_lookup=live_lookup,
    )
    score = int(result["score"])
    hard_floored = bool(result.get("hard_floored", False))
    status = status_label(score, hard_floored)
    item_id = str(result.get("id") or "live")

    # Determine coordinates for the scanned claim
    claim_lat, claim_lon = user_lat, user_lon
    found_demo_coords = False
    try:
        with open(_DEMO_PATH, encoding="utf-8") as fh:
            demo_items = json.load(fh)
        demo = next((d for d in demo_items if d["id"] == item_id), None)
        if demo and "lat" in demo and "lon" in demo:
            claim_lat = float(demo["lat"])
            claim_lon = float(demo["lon"])
            found_demo_coords = True
    except Exception:
        pass

    if not found_demo_coords:
        m = re.search(r"\b\d{5}(-\d{4})?\b", text)
        if m and _MAP_AVAILABLE:
            try:
                coords = geocode(m.group(0)[:5])
                if coords and coords.get("lat") is not None and coords.get("lon") is not None:
                    claim_lat = float(coords["lat"])
                    claim_lon = float(coords["lon"])
            except Exception:
                pass

    nearest_site = None
    if status in ("SCAM", "SUSPICIOUS") and _MAP_AVAILABLE:
        try:
            sites = get_live_sites()
            nearest_site = _find_nearest_site(claim_lat, claim_lon, _guess_need_type(text), sites)
        except Exception:
            nearest_site = None

    if _MAP_AVAILABLE:
        try:
            record_live_report(claim_lat, claim_lon, score, label=f"{status}: {item_id}")
        except Exception:
            pass

    verdict_html = _render_result(result, nearest_site)
    claim_pin = {
        "lat": claim_lat,
        "lon": claim_lon,
        "label": f"{status} ({item_id})",
        "trust_score": score,
    }
    map_html, nearby_html, weather_html = _build_map_and_panels(
        zip_code=zip_code,
        flood_zone_key=flood_zone_key,
        site_type=site_type,
        fresh_only=fresh_only,
        claim_pin=claim_pin,
        nearest_site=nearest_site,
    )
    return verdict_html, map_html, nearby_html, weather_html


# ---------------------------------------------------------------------------
# Tab 1 UI Builder
# ---------------------------------------------------------------------------

def build() -> None:
    """Render the Map-First Aid & Scam Scanner tab."""
    init_map_html, init_nearby_html, init_weather_html = _build_map_and_panels(
        zip_code="33901",
        flood_zone_key="lee_fl",
        site_type="All",
        fresh_only=False,
    )

    # ── Top Filter / Location Bar ──
    with gr.Row():
        zip_input = gr.Textbox(
            label="US ZIP Code",
            value="33901",
            placeholder="e.g. 33901, 77002, 28801",
            scale=2,
        )
        flood_zone_dd = gr.Dropdown(
            label="Flood Zone Overlay",
            choices=[
                ("Lee County, FL (Ian)", "lee_fl"),
                ("Harris County, TX (Harvey)", "harris_tx"),
                ("Buncombe County, NC (Helene)", "buncombe_nc"),
                ("All Flood Zones", "all"),
            ],
            value="lee_fl",
            scale=3,
        )
        site_type_dd = gr.Dropdown(
            label="Site Type",
            choices=["All", "Shelter", "Food"],
            value="All",
            scale=2,
        )
        fresh_only_cb = gr.Checkbox(
            label="Fresh only (<2h)",
            value=False,
            scale=2,
        )
        live_lookup_cb = gr.Checkbox(
            label="Live WHOIS / Redirect Check",
            value=True,
            scale=2,
        )
        update_map_btn = gr.Button(
            "🔄 Update Map & Weather",
            variant="secondary",
            scale=2,
        )

    # ── Split Row: Map (left, scale=7) + Proximity & Weather (right, scale=4) ──
    with gr.Row():
        with gr.Column(scale=7):
            map_html = gr.HTML(
                value=init_map_html,
                elem_classes=["rg-map-wrap"],
                label="Verified Aid & Threat Map",
            )
        with gr.Column(scale=4):
            nearby_sites_html = gr.HTML(value=init_nearby_html, label="Nearby Verified Aid")
            weather_html = gr.HTML(value=init_weather_html, label="Weather & Flood Advisory")

    gr.Markdown("---")

    # ── Scam & Legitimacy Scanner Section ──
    gr.Markdown(
        "### 🔍 Scam & Legitimacy Inspector\n"
        "Paste a suspicious flood relief message, QR/payment request, or URL to inspect domain integrity, "
        "organisation verification, and AI risk signals."
    )

    with gr.Row():
        with gr.Column(scale=5):
            text_input = gr.Textbox(
                label="Paste suspicious message, donation request, or URL",
                placeholder="e.g. URGENT: Flood victims need help NOW. Donate via QR code or CashApp…",
                lines=5,
            )
            url_input = gr.Textbox(
                label="URL (optional)",
                placeholder="https://example.org/donate",
                lines=1,
            )
            with gr.Row():
                preset_fake_sh = gr.Button("Scam: Fake Second Harvest", variant="secondary", size="sm")
                preset_fake_fema = gr.Button("Scam: Fake FEMA Payout", variant="secondary", size="sm")
                preset_legit_sh = gr.Button("Legit: Second Harvest", variant="secondary", size="sm")
                preset_church = gr.Button("Grassroots: Local Church", variant="secondary", size="sm")

            submit_btn = gr.Button("🔍 Scan & Verify", variant="primary")

        with gr.Column(scale=6):
            result_html = gr.HTML(
                value=(
                    '<div class="rg-card" style="color:#a8a8a8;">'
                    "Enter a message or URL on the left (or pick a quick preset) and click "
                    "<b>🔍 Scan & Verify</b> to view the threat score, check matrix, and nearest verified aid."
                    "</div>"
                ),
                label="Scan Verdict",
            )

    # ── Event wiring ──
    preset_fake_sh.click(
        fn=lambda: _PRESETS["fake_second_harvest"],
        inputs=[],
        outputs=[text_input, url_input],
    )
    preset_fake_fema.click(
        fn=lambda: _PRESETS["fake_fema"],
        inputs=[],
        outputs=[text_input, url_input],
    )
    preset_legit_sh.click(
        fn=lambda: _PRESETS["legit_second_harvest"],
        inputs=[],
        outputs=[text_input, url_input],
    )
    preset_church.click(
        fn=lambda: _PRESETS["grassroots_church"],
        inputs=[],
        outputs=[text_input, url_input],
    )

    update_map_btn.click(
        fn=_on_refresh_map,
        inputs=[zip_input, flood_zone_dd, site_type_dd, fresh_only_cb],
        outputs=[map_html, nearby_sites_html, weather_html],
    )
    zip_input.submit(
        fn=_on_refresh_map,
        inputs=[zip_input, flood_zone_dd, site_type_dd, fresh_only_cb],
        outputs=[map_html, nearby_sites_html, weather_html],
    )
    site_type_dd.change(
        fn=_on_refresh_map,
        inputs=[zip_input, flood_zone_dd, site_type_dd, fresh_only_cb],
        outputs=[map_html, nearby_sites_html, weather_html],
    )
    fresh_only_cb.change(
        fn=_on_refresh_map,
        inputs=[zip_input, flood_zone_dd, site_type_dd, fresh_only_cb],
        outputs=[map_html, nearby_sites_html, weather_html],
    )
    flood_zone_dd.change(
        fn=_on_zone_change,
        inputs=[flood_zone_dd, site_type_dd, fresh_only_cb],
        outputs=[zip_input, map_html, nearby_sites_html, weather_html],
    )

    submit_btn.click(
        fn=_on_submit,
        inputs=[
            text_input,
            url_input,
            zip_input,
            flood_zone_dd,
            site_type_dd,
            fresh_only_cb,
            live_lookup_cb,
        ],
        outputs=[result_html, map_html, nearby_sites_html, weather_html],
    )
