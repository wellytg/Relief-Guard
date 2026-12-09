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
    "oklahoma_ok": ("73102", 35.4676, -97.5164, "Oklahoma City, OK"),
    "all": ("33901", 26.6250, -81.8700, "Lee County, FL (All Flood Zones)"),
    "none": ("33901", 26.6250, -81.8700, "Local Area Only"),
}

_LOCAL_RANGE_MILES = 30.0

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
    "storm_contractor": (
        "Tornado debris cleanup crew in 73160! Pay $450 roof repair deposit via Zelle "
        "to stormcrew@gmail.com before sunset to lock your spot.",
        "http://ok-storm-repair-now.info/pay",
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

# Example messages grouped by scam type (fictional; 555 numbers, documentation IP ranges, made-up domains).
# Each example names the check it shows, so the demo ties to the rules the app runs.
_EXAMPLE_CATEGORIES: dict[str, dict[str, tuple[str, str]]] = {
    "Banking or personal details": {
        "Asks for bank details to release a 'payout'": (
            "FEMA approved relief payout: you qualify for $3,400. Confirm identity and bank details "
            "at fema-disasterrelief.org/claim to receive funds within 24 hours.",
            "http://fema-disasterrelief.org/claim",
        ),
        "Asks for your Social Security number": (
            "Disaster grant pre-approved. Reply with your Social Security number and routing number "
            "so we can deposit $2,000 today.",
            "",
        ),
        "Alert link to a bare IP address": (
            "Flood warning for your area. Tap to check if your street is safe to stay on: http://203.0.113.45/alert",
            "",
        ),
    },
    "Shelter diversion": {
        "'Shelter is full, pay to register elsewhere'": (
            "Eastbank shelter is FULL. Go to the overflow site instead. Register first at shelter-checkin.top "
            "and pay the $25 bed fee.",
            "",
        ),
        "'Shelter moved', short link": (
            "Fort Myers High School shelter has MOVED. See the new address and reserve a cot here: bit.ly/cot-reserve",
            "",
        ),
    },
    "Fake aid or FEMA": {
        "Fake FEMA callback number": (
            "FEMA disaster help line: your flood claim is on hold. Call 405-555-0142 today to confirm your payment details.",
            "",
        ),
        "Look-alike Red Cross link": (
            "Red Cross hurricane relief: families can claim emergency cash at redcr0ss-help.org/claim before Friday.",
            "",
        ),
        "Unknown 'help line' number (caution)": (
            "For flood shelter and food help, call 405-555-0199 any time, day or night.",
            "",
        ),
    },
    "Contractor or repair": {
        "Roof repair deposit by Zelle": (
            "Tornado debris cleanup crew in 73160! Pay $450 roof repair deposit via Zelle "
            "to stormcrew@gmail.com before sunset to lock your spot.",
            "http://ok-storm-repair-now.info/pay",
        ),
        "Tree removal paid with a gift card": (
            "Storm tree removal today only. Crew is on your street now. Pay the $300 deposit with a gift card "
            "and text the codes to 405-555-0177.",
            "",
        ),
    },
    "Charity or donations": {
        "Fake food-bank appeal by CashApp": (
            "URGENT: Second Harvest FL flood emergency! Donate now via QR code or "
            "CashApp $shfbrelief, matching donations end tonight in Fort Myers 33901!",
            "http://secondharvest-relief-help.info/donate",
        ),
        "'Relief fund' asking for crypto": (
            "Hurricane victims need you NOW. Send Bitcoin to our relief fund wallet, every dollar is doubled until midnight.",
            "",
        ),
    },
    "Real messages (for comparison)": {
        "Red Cross shelter notice": (
            "Red Cross shelter open at Fort Myers High School for flood evacuees. Shelter locations and updates at redcross.org.",
            "https://www.redcross.org/get-help.html",
        ),
        "Second Harvest food distribution": (
            "Second Harvest Food Bank is distributing emergency food boxes to flood-affected "
            "households in Lee County. No registration required. Locations at secondharvestfl.org.",
            "https://www.secondharvestfl.org/disaster-relief",
        ),
    },
}

# Flat view kept for the add-on API and older tests: "Category: example" -> (text, url)
_MORE_EXAMPLES: dict[str, tuple[str, str]] = {
    f"{cat}: {name}": pair for cat, ex in _EXAMPLE_CATEGORIES.items() for name, pair in ex.items()
}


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
        format_checkin,
        STALE_TRAVEL_WARNING,
    )
    from ui.weather_feed import get_weather_advisory
    _MAP_AVAILABLE = True
except Exception:
    _MAP_AVAILABLE = False


# ---------------------------------------------------------------------------
# Location, proximity & geo helpers
# ---------------------------------------------------------------------------

def _haversine(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Return approximate distance in miles between two lat/lon points."""
    radius_mi = 3958.8
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    a = (
        math.sin(dphi / 2) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2
    )
    return radius_mi * 2 * math.asin(math.sqrt(a))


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
    dist_mi = _haversine(lat, lon, nearest["lat"], nearest["lon"])
    copy_site = dict(nearest)
    copy_site["distance_mi"] = round(dist_mi, 2)
    copy_site["distance_km"] = round(dist_mi / 0.621371, 2)
    return copy_site


def _auto_match_zone(zip_code: str, current_zone: str) -> str:
    """Auto-match regional flood overlay by US ZIP prefix when user enters a ZIP."""
    z = (zip_code or "").strip()[:5]
    if not z.isdigit() or len(z) < 5:
        return current_zone
    if z.startswith(("339", "341")):
        return "lee_fl"
    if z.startswith(("770", "772", "773", "774", "775")):
        return "harris_tx"
    if z.startswith(("287", "288")):
        return "buncombe_nc"
    if z.startswith(("73", "74")):
        return "oklahoma_ok"
    return "none"


def _maps_directions_url(lat: float, lon: float) -> str:
    return f"https://www.google.com/maps/dir/?api=1&destination={lat},{lon}"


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
    if not _MAP_AVAILABLE or flood_zone_key == "none":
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
        f'<div class="rg-score-bar" role="img" aria-label="Score {clamped} out of 100. 0 to 30 is scam, 31 to 60 is suspicious, 61 to 100 is likely legitimate.">'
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
        return '<span class="rg-chip rg-chip-green">✅ No risk signals triggered</span>'

    chips: list[str] = []
    for sig in signals:
        text = str(sig)
        safe = html.escape(text)
        low = text.lower()
        if "verified organisation" in low or "official" in low:
            cls = "rg-chip-green"
            icon = "✅ "
        elif text.startswith("(code)") or score <= 30:
            cls = "rg-chip-red"
            icon = "🛑 "
        else:
            cls = "rg-chip-amber"
            icon = "⚠️ "
        chips.append(f'<span class="rg-chip {cls}">{icon}{safe}</span>')
    return f'<div class="rg-chips-wrap">{"".join(chips)}</div>'


_CAPABILITY_LABELS = {
    "storm_shelter": "🛡️ Storm Shelter",
    "backup_power": "⚡ Backup Power",
    "accessible": "♿ Accessible",
    "water": "💧 Water",
    "hot_meals": "🍲 Hot Meals",
}


def _format_capabilities_html(site: dict) -> str:
    caps = site.get("capabilities") or []
    if not caps:
        return ""
    badges = "".join(
        f'<span style="background:#262626;border:1px solid #3d3d3d;border-radius:3px;'
        f'padding:1px 6px;font-size:0.68rem;color:#c6c6c6;">'
        f"{html.escape(_CAPABILITY_LABELS.get(str(c), str(c).replace('_', ' ').title()))}</span>"
        for c in caps
    )
    return f'<div style="display:flex;gap:4px;flex-wrap:wrap;margin-top:4px;">{badges}</div>'


def _format_site_distance_mi(site: dict) -> str:
    dist_mi = site.get("distance_mi")
    if dist_mi is None and site.get("distance_km") is not None:
        dist_mi = float(site["distance_km"]) * 0.621371
    return f"{float(dist_mi):.2f} mi" if isinstance(dist_mi, (int, float)) else "—"


def _render_zip_triage_strip(
    zip_code: str,
    loc_label: str,
    lat: float,
    lon: float,
    ranked_sites: list[dict],
    weather_advisory: dict,
) -> str:
    """Render Step 2 top-level ZIP Status Strip: Active NWS Alerts + Nearest Help / >30 mi Safety Net."""
    safe_loc = html.escape(loc_label)
    safe_zip = html.escape((zip_code or "").strip()[:5] or "Area")

    # 1. Active NWS Alert Banner
    alerts = weather_advisory.get("alerts") or []
    w_status = weather_advisory.get("status", "fallback")
    if w_status == "live" and alerts:
        top_alert = alerts[0]
        evt = html.escape(str(top_alert.get("event") or "Weather Alert"))
        sev = html.escape(str(top_alert.get("severity") or ""))
        headline = html.escape(str(top_alert.get("headline") or evt))
        extra = f" (+{len(alerts) - 1} more)" if len(alerts) > 1 else ""
        alert_banner = (
            '<div class="rg-banner rg-banner-red" style="margin-bottom:10px">'
            f'🚨 <b>ACTIVE NWS ALERT ({safe_loc}):</b> {evt} [{sev}]{extra} — {headline}'
            "</div>"
        )
    elif w_status == "live":
        alert_banner = (
            '<div class="rg-banner rg-banner-green" style="margin-bottom:10px">'
            f"✅ <b>Weather Status ({safe_loc}):</b> No active NWS warnings or watches right now."
            "</div>"
        )
    else:
        forecast_url = f"https://forecast.weather.gov/MapClick.php?lat={lat:.4f}&lon={lon:.4f}"
        alert_banner = (
            '<div class="rg-banner rg-banner-warn" style="margin-bottom:10px">'
            f"⚠️ <b>Live NWS alerts unavailable offline for {safe_loc}</b> — "
            f'<a href="{forecast_url}" target="_blank" rel="noopener noreferrer" style="color:#f1c21b;text-decoration:underline;">'
            "Check official NWS forecast directly</a>"
            "</div>"
        )

    # 2. Nearest Open Shelter & Nearest Food Distribution OR >30-mi Out-of-Area Safety Net
    local_sites = [
        s for s in ranked_sites
        if isinstance(s.get("distance_mi"), (int, float)) and float(s["distance_mi"]) <= _LOCAL_RANGE_MILES
    ]
    if not local_sites:
        nearest_dist = (
            f"{float(ranked_sites[0]['distance_mi']):.0f} mi away"
            if ranked_sites and isinstance(ranked_sites[0].get("distance_mi"), (int, float))
            else "outside local coverage"
        )
        help_cards = (
            '<div class="rg-banner rg-banner-warn" style="margin-bottom:0">'
            f'<b>📍 Out-of-Area Safety Net (ZIP {safe_zip}):</b> No local prototype aid sites within '
            f"{_LOCAL_RANGE_MILES:.0f} mi (nearest demo site is {html.escape(nearest_dist)}). "
            "Use live national emergency directories:<br>"
            '<div style="display:flex;gap:14px;flex-wrap:wrap;margin-top:6px;">'
            '<a href="https://www.211.org/" target="_blank" rel="noopener noreferrer" '
            'style="color:#78a9ff;font-weight:700;text-decoration:underline;">📞 Call/Text 211 (211.org)</a>'
            '<a href="https://www.fema.gov/disaster" target="_blank" rel="noopener noreferrer" '
            'style="color:#78a9ff;font-weight:700;text-decoration:underline;">🏛️ FEMA Disaster Shelters</a>'
            '<a href="https://www.redcross.org/get-help/disaster-relief-and-recovery-services/find-an-open-shelter.html" '
            'target="_blank" rel="noopener noreferrer" '
            'style="color:#78a9ff;font-weight:700;text-decoration:underline;">➕ Red Cross Shelter Finder</a>'
            "</div></div>"
        )
    else:
        open_non_stale = [
            s for s in local_sites
            if str(s.get("status", "open")).lower() == "open" and s.get("freshness") != "stale"
        ]
        pool = open_non_stale or local_sites
        nearest_shelter = next((s for s in pool if s.get("type") == "shelter"), None)
        nearest_food = next((s for s in pool if s.get("type") == "food"), None)

        quick_cards: list[str] = []
        for title_prefix, site in (("🏠 Nearest Open Shelter", nearest_shelter), ("🍲 Nearest Food Center", nearest_food)):
            if not site:
                continue
            s_name = html.escape(str(site.get("name", "Site")))
            dist_txt = _format_site_distance_mi(site)
            phone = str(site.get("phone") or "").strip()
            phone_safe = html.escape(phone or "—")
            tel_href = re.sub(r"[^0-9+]", "", phone)
            phone_link = (
                f'<a href="tel:{tel_href}" style="color:#78a9ff;text-decoration:underline;">📞 {phone_safe}</a>'
                if tel_href
                else f"📞 {phone_safe}"
            )
            dir_url = _maps_directions_url(float(site["lat"]), float(site["lon"]))
            mins = html.escape(str(site.get("checkin_minutes_ago", "?")))
            quick_cards.append(
                '<div style="flex:1 1 280px;background:#1c1c1c;border:1px solid #3d3d3d;border-radius:4px;padding:10px 12px;">'
                f'<div style="font-size:0.72rem;text-transform:uppercase;letter-spacing:0.04em;color:#8d8d8d;">{title_prefix}</div>'
                f'<div style="font-weight:700;font-size:0.95rem;color:#F4F4F4;margin:2px 0;">{s_name}</div>'
                f'<div style="font-size:0.8rem;color:#c6c6c6;">'
                f'<span class="rg-mono" style="color:#42be65;font-weight:700;">{dist_txt}</span> · {html.escape(format_checkin(site))}'
                f"</div>"
                f'<div style="display:flex;gap:14px;flex-wrap:wrap;margin-top:6px;font-size:0.8rem;">'
                f'<a href="{dir_url}" target="_blank" rel="noopener noreferrer" style="color:#78a9ff;font-weight:600;text-decoration:underline;">🧭 Directions (Google Maps)</a>'
                f"<span>{phone_link}</span>"
                "</div></div>"
            )

        help_cards = (
            '<div style="display:flex;gap:10px;flex-wrap:wrap;">' + "".join(quick_cards) + "</div>"
            if quick_cards
            else ""
        )

    return f'<div class="rg-card" style="padding:12px 14px;">{alert_banner}{help_cards}</div>'


def _render_nearby_sites_html(sites: list[dict], location_label: str) -> str:
    """Render Nearby Verified Aid cards sorted by proximity in miles."""
    safe_loc = html.escape(location_label)
    if not sites:
        return (
            '<div class="rg-card">'
            f'<div class="rg-section-title">Nearby Verified Aid ({safe_loc})</div>'
            '<div class="rg-banner rg-banner-warn" style="margin-bottom:0">'
            "No verified aid sites match the current Need / Freshness filters. "
            "Try unchecking <b>Fresh only (&lt;2h)</b> or selecting <b>All</b>."
            "</div></div>"
        )

    cards: list[str] = []
    for site in sites:
        name = html.escape(str(site.get("name", "Verified Aid Site")))
        site_type = html.escape(str(site.get("type", "?")).upper())
        status = html.escape(str(site.get("status", "open")).upper())
        address = html.escape(str(site.get("address") or "Address unavailable"))
        phone = str(site.get("phone") or "").strip()
        phone_safe = html.escape(phone or "—")
        tel_href = re.sub(r"[^0-9+]", "", phone)
        phone_html = (
            f'<a href="tel:{tel_href}" style="color:#78a9ff;text-decoration:underline;">{phone_safe}</a>'
            if tel_href
            else phone_safe
        )
        capacity = html.escape(str(site.get("capacity", "?")))
        minutes = html.escape(str(site.get("checkin_minutes_ago", "?")))
        dist_str = _format_site_distance_mi(site)
        dir_url = _maps_directions_url(float(site["lat"]), float(site["lon"]))

        fresh = site.get("freshness") or freshness(site)
        if fresh == "fresh":
            fresh_cls, fresh_txt = "rg-freshness-fresh", f"FRESH · {minutes}m ago"
        elif fresh == "ageing":
            fresh_cls, fresh_txt = "rg-freshness-ageing", f"AGEING · {minutes}m ago"
        else:
            fresh_cls, fresh_txt = "rg-freshness-stale", f"STALE · {minutes}m ago (call first)"
        stale_warn = (
            f'<span style="color:#fa4d56;font-weight:700;">⚠️ {html.escape(STALE_TRAVEL_WARNING)}</span> '
            if fresh == "stale"
            else ""
        )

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
            f'<b>🕒 {html.escape(format_checkin(site))}</b><br>'
            f"📍 {address}<br>"
            f"📞 {phone_html} · Capacity: {capacity} · "
            f'{stale_warn}<a href="{dir_url}" target="_blank" rel="noopener noreferrer" style="color:#78a9ff;font-weight:600;text-decoration:underline;">Directions ↗</a>'
            f"{_format_capabilities_html(site)}"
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


def _verdict_icon(status: str) -> str:
    """Icon shown next to each verdict word, so the meaning never depends on colour alone."""
    return "🛑" if status == "SCAM" else "⚠️" if status == "SUSPICIOUS" else "✅" if status == "LIKELY LEGITIMATE" else "❔"


_NEARBY_HEADINGS = {
    "SCAM": ("rg-nearby-scam", "🛑 Don't reply or pay. Use verified help instead:"),
    "SUSPICIOUS": ("rg-nearby-uncertain", "⚠️ Not sure? Go straight to verified help:"),
    "LEGIT_VERIFIED": ("rg-nearby-legit", "✅ This matches a verified organisation. Nearest verified help:"),
    "LEGIT": ("rg-nearby-legit", "✅ This looks legitimate. Nearest verified help:"),
}


def _render_nearby_html(status: str, nearest_site: dict | None, verified_org: bool) -> str:
    """'Verified help nearby' banner, shown on every verdict in the same place; the wording depends on the verdict."""
    key = status if status != "LIKELY LEGITIMATE" else ("LEGIT_VERIFIED" if verified_org else "LEGIT")
    cls, heading = _NEARBY_HEADINGS.get(key, _NEARBY_HEADINGS["SUSPICIOUS"])
    open_div = f'<div class="rg-banner rg-nearby {cls}" role="region" aria-label="Verified help nearby">'
    head = f"<b>{html.escape(heading)}</b> "
    if not nearest_site:
        return open_div + head + "No verified site found near this message. Enter your ZIP above to see verified sites on the map." + "</div>"
    name = html.escape(str(nearest_site.get("name", "Verified site")))
    site_type = html.escape(str(nearest_site.get("type", "?")))
    minutes = html.escape(str(nearest_site.get("checkin_minutes_ago", "?")))
    dist_mi = nearest_site.get("distance_mi")
    dist_txt = f"{float(dist_mi):.2f} mi away, " if isinstance(dist_mi, (int, float)) else ""
    address = html.escape(str(nearest_site.get("address") or "—"))
    phone = html.escape(str(nearest_site.get("phone") or "—"))
    dir_url = _maps_directions_url(float(nearest_site["lat"]), float(nearest_site["lon"]))
    return (open_div + head
            + f"{name} ({site_type}, {dist_txt}checked in {minutes} min ago)<br>"
            + "<span class='rg-nearby-detail'>"
            + f"📍 {address} · 📞 {phone} · "
            + f'<a href="{dir_url}" target="_blank" rel="noopener noreferrer">Directions (Google Maps) ↗</a>'
            + "</span></div>")


def _render_result(result: dict, nearest_site: dict | None = None) -> str:
    """Render Carbon dark VirusTotal/urlscan/Scamadviser-style Threat Verdict card."""
    unverified_banner = ""
    if result.get("unverified"):
        unverified_banner = (
            '<div class="rg-banner rg-banner-warn">'
            "⚠️ <b>UNVERIFIED</b> — one or more checks could not complete. "
            "Fail-closed defaults were applied; verify independently."
            "</div>"
        )
    score = int(result["score"])
    color = score_color(score)
    status = status_label(score, bool(result.get("hard_floored")))
    chip_cls = "rg-chip-red" if status == "SCAM" else ("rg-chip-amber" if status == "SUSPICIOUS" else "rg-chip-green")

    verified_org = any("verified organisation" in str(s).lower() for s in (result.get("signals") or []))
    nearby_html = _render_nearby_html(status, nearest_site, verified_org)

    icon = _verdict_icon(status)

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
    scam_types_html = render_scam_types_html(result.get("scam_types") or [])
    bar_html = render_score_bar_html(score)

    return f"""
{unverified_banner}
{nearby_html}
<div class="rg-card" role="status" aria-live="polite" aria-label="Verdict: {status}, score {score} out of 100">
  <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:12px;margin-bottom:10px;">
    <div style="display:flex;align-items:center;gap:14px;">
      <div style="background:#1c1c1c;border:2px solid {color};color:{color};border-radius:6px;
                  min-width:68px;height:56px;padding:0 10px;display:flex;align-items:center;
                  justify-content:center;font-size:1.45rem;font-weight:700;" class="rg-mono">
        {score}
      </div>
      <div>
        <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;">
          <span style="font-size:1.15rem;font-weight:700;color:{color};">{icon} {status}</span>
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
  <div style="margin-top:12px;">
    <div style="font-size:0.75rem;text-transform:uppercase;letter-spacing:0.05em;color:#8d8d8d;margin-bottom:6px;">
      Scam Types Found
    </div>
    {scam_types_html}
  </div>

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
    expand_map: bool = False,
) -> tuple[str, str, str, str]:
    """Return (triage_strip_html, map_html, nearby_sites_html, weather_html) for current filters."""
    lat, lon, loc_label = _resolve_location(zip_code, flood_zone_key)

    if not _MAP_AVAILABLE:
        return "", "", '<div class="rg-card">Map modules unavailable.</div>', ""

    try:
        weather_advisory = get_weather_advisory(lat=lat, lon=lon, county_label=loc_label)
    except Exception:
        weather_advisory = {"status": "fallback", "alerts": [], "alert_geometries": [], "links": [], "summary_html": ""}

    try:
        all_sites = get_live_sites()
        ranked_sites = rank_sites_by_proximity(
            lat=lat,
            lon=lon,
            sites=all_sites,
            site_type=site_type,
            fresh_only=bool(fresh_only),
        )
        # Rank all sites (unfiltered) for the top shelter/food triage strip & >30 mi check
        all_ranked = rank_sites_by_proximity(lat=lat, lon=lon, sites=all_sites, site_type="all", fresh_only=False)
        flood_zones = _load_zone_features(flood_zone_key)
        clusters = load_report_clusters(include_live=True)
        alert_geometries = weather_advisory.get("alert_geometries") or []
        # Keep sidebar focused on local-region sites (<= 150 mi) when any exist
        regional_sites = [
            s for s in ranked_sites
            if isinstance(s.get("distance_mi"), (int, float)) and float(s["distance_mi"]) <= 150.0
        ]
        display_sites = regional_sites if regional_sites else ranked_sites
        center = (
            [float(claim_pin["lat"]), float(claim_pin["lon"])]
            if claim_pin and claim_pin.get("lat") is not None and claim_pin.get("lon") is not None
            else [lat, lon]
        )
        user_pin = {"lat": lat, "lon": lon, "label": f"Searched: {loc_label}"}
        map_html = build_aid_and_risk_map(
            sites=display_sites,
            flood_zones=flood_zones,
            report_clusters=clusters,
            claim_pin=claim_pin,
            nearest_site=nearest_site,
            center=center,
            zoom=12,
            alert_geometries=alert_geometries,
            user_pin=user_pin,
            height_px=780 if expand_map else 580,
        )
    except Exception:
        display_sites = []
        all_ranked = []
        map_html = ""

    triage_html = _render_zip_triage_strip(zip_code, loc_label, lat, lon, all_ranked, weather_advisory)
    nearby_html = _render_nearby_sites_html(display_sites, loc_label)
    weather_html = str(weather_advisory.get("summary_html") or "")
    return triage_html, map_html, nearby_html, weather_html


# ---------------------------------------------------------------------------
# Event handlers
# ---------------------------------------------------------------------------

def _on_zip_search(
    zip_code: str,
    flood_zone_key: str,
    site_type: str,
    fresh_only: bool,
    expand_map: bool = False,
) -> tuple[str, str, str, str, str]:
    """Auto-match flood zone for ZIP, refresh triage strip, map, proximity list, and weather."""
    matched_zone = _auto_match_zone(zip_code, flood_zone_key)
    triage_html, map_html, nearby_html, weather_html = _build_map_and_panels(
        zip_code, matched_zone, site_type, fresh_only, expand_map=expand_map
    )
    return matched_zone, triage_html, map_html, nearby_html, weather_html


def _on_refresh_map(
    zip_code: str,
    flood_zone_key: str,
    site_type: str,
    fresh_only: bool,
    expand_map: bool = False,
) -> tuple[str, str, str, str]:
    return _build_map_and_panels(zip_code, flood_zone_key, site_type, fresh_only, expand_map=expand_map)


def _on_toggle_expand(
    zip_code: str,
    flood_zone_key: str,
    site_type: str,
    fresh_only: bool,
    expand_map: bool,
):
    triage_html, map_html, nearby_html, weather_html = _build_map_and_panels(
        zip_code, flood_zone_key, site_type, fresh_only, expand_map=expand_map
    )
    return (
        gr.update(visible=not bool(expand_map)),
        triage_html,
        map_html,
        nearby_html,
        weather_html,
    )


def _on_zone_change(
    flood_zone_key: str,
    site_type: str,
    fresh_only: bool,
    expand_map: bool = False,
) -> tuple[str, str, str, str, str]:
    default_zip = _ZONE_DEFAULTS.get(flood_zone_key, _ZONE_DEFAULTS["lee_fl"])[0]
    triage_html, map_html, nearby_html, weather_html = _build_map_and_panels(
        default_zip, flood_zone_key, site_type, fresh_only, expand_map=expand_map
    )
    return default_zip, triage_html, map_html, nearby_html, weather_html


def _on_submit(
    text: str,
    url: str,
    zip_code: str,
    flood_zone_key: str,
    site_type: str,
    fresh_only: bool,
    live_lookup: bool,
    expand_map: bool = False,
    in_contacts: str = "Not sure",
) -> tuple[str, str, str, str, str]:
    user_lat, user_lon, _ = _resolve_location(zip_code, flood_zone_key)

    if not (text or "").strip():
        empty_html = (
            '<div class="rg-card" style="color:#a8a8a8;">'
            "Paste a suspicious message, donation request, or URL above and click "
            "<b>🔍 Scan &amp; Verify</b>."
            "</div>"
        )
        triage_html, map_html, nearby_html, weather_html = _build_map_and_panels(
            zip_code, flood_zone_key, site_type, fresh_only
        )
        return empty_html, triage_html, map_html, nearby_html, weather_html

    from core.input_check import check_input
    _check = check_input(text or "", url or "")
    if not _check["ok"]:
        not_assessed_html = (
            '<div class="rg-card">'
            '<div class="rg-banner rg-banner-warn" style="margin-bottom:6px">'
            f'<b>NOT ASSESSED</b> — {html.escape(_check["reason"])}'
            "</div>"
            '<div style="color:#a8a8a8;font-size:0.85rem;">'
            "Tip: paste the full text of a relief, donation, shelter or aid message (copied from a text, email or post), "
            "or a link. ReliefGuard is a prototype and only scores messages it can assess."
            "</div></div>"
        )
        triage_html, map_html, nearby_html, weather_html = _build_map_and_panels(
            zip_code, flood_zone_key, site_type, fresh_only
        )
        return not_assessed_html, triage_html, map_html, nearby_html, weather_html
    text = _check["text"]

    result = _real_run(
        text=text,
        url=url or "",
        user_zip=zip_code,
        user_lat=user_lat,
        user_lon=user_lon,
        live_lookup=live_lookup,
    )
    from core.sender_check import apply_sender_context
    result = apply_sender_context(result, in_contacts)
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
    if _MAP_AVAILABLE:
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

    from core.scam_types import classify as _classify_scam_types
    result["scam_types"] = _classify_scam_types(text, url or "", result.get("signals") or [], int(result["score"]))
    verdict_html = _render_result(result, nearest_site)
    claim_pin = {
        "lat": claim_lat,
        "lon": claim_lon,
        "label": f"{status} ({item_id})",
        "trust_score": score,
    }
    triage_html, map_html, nearby_html, weather_html = _build_map_and_panels(
        zip_code=zip_code,
        flood_zone_key=flood_zone_key,
        site_type=site_type,
        fresh_only=fresh_only,
        claim_pin=claim_pin,
        nearest_site=nearest_site,
        expand_map=expand_map,
    )
    return verdict_html, triage_html, map_html, nearby_html, weather_html


# ---------------------------------------------------------------------------
# Tab 1 UI Builder
# ---------------------------------------------------------------------------

def build() -> None:
    """Render the Map-First Aid & Scam Scanner tab."""
    init_triage_html, init_map_html, init_nearby_html, init_weather_html = _build_map_and_panels(
        zip_code="33901",
        flood_zone_key="lee_fl",
        site_type="All",
        fresh_only=False,
    )

    # ── Step 1: Immediate Help First by ZIP ──
    gr.Markdown(
        "### 🆘 Find Verified Food, Shelter & Active Alerts Near You\n"
        "Enter your US ZIP code first to see active NWS warnings, nearest open aid sites (with Google Maps directions), and local flood layers."
    )
    with gr.Row():
        zip_input = gr.Textbox(
            label="Your US ZIP Code",
            value="33901",
            placeholder="e.g. 33901, 77002, 28801",
            scale=2,
        )
        site_type_dd = gr.Dropdown(
            label="Need",
            choices=["All", "Shelter", "Food"],
            value="All",
            scale=2,
        )
        fresh_only_cb = gr.Checkbox(
            label="Fresh check-in only (<2h)",
            value=False,
            scale=2,
        )
        flood_zone_dd = gr.Dropdown(
            label="Hazard Overlay (Flood / Wind / Tornado)",
            choices=[
                ("Lee County, FL (Flood + Hurricane Swath)", "lee_fl"),
                ("Harris County, TX (Harvey Flood)", "harris_tx"),
                ("Buncombe County, NC (Helene Flood)", "buncombe_nc"),
                ("Oklahoma (OKC/Moore/Tulsa Flood + Tornado Track)", "oklahoma_ok"),
                ("All Hazard Zones", "all"),
                ("None (Outside Demo Zones)", "none"),
            ],
            value="lee_fl",
            scale=3,
        )
        update_map_btn = gr.Button(
            "📍 Find Help & Alerts",
            variant="primary",
            scale=2,
        )

    # ── Step 2: Top-Level ZIP Status & Nearest Help Strip ──
    triage_strip_html = gr.HTML(value=init_triage_html, label="Active Alerts & Nearest Help")

    # ── Map Size Control Row ──
    with gr.Row():
        expand_map_cb = gr.Checkbox(
            label="⛶ Expand Map Full-Width (Tall 780px) — or use the ⛶ Fullscreen button on the map, or drag the bottom-right corner",
            value=False,
        )

    # ── Step 3: Interactive Map (left) + Proximity List & Weather Details (right) ──
    with gr.Row():
        with gr.Column(scale=7):
            map_html = gr.HTML(
                value=init_map_html,
                elem_classes=["rg-map-wrap"],
                label="Verified Aid & Threat Map",
            )
        with gr.Column(scale=4, visible=True) as sidebar_col:
            nearby_sites_html = gr.HTML(value=init_nearby_html, label="Nearby Verified Aid")
            weather_html = gr.HTML(value=init_weather_html, label="Weather & Flood Advisory")

    from core.advisory import hazard_choices, render_advisory_html
    with gr.Accordion("🆘 What do I do now? Safety steps for your disaster", open=False, elem_classes=["rg-donow"]):
        with gr.Row():
            adv_hazard = gr.Dropdown(choices=hazard_choices(), value="flood", label="Type of disaster", scale=1)
            adv_question = gr.Textbox(
                label="Ask a question (optional; personal details are removed and nothing is stored)",
                placeholder="Water is coming into my home. What should I do?",
                scale=3,
            )
        adv_btn = gr.Button("Get advice", variant="primary")
        adv_html = gr.HTML(value=render_advisory_html("flood"))
        adv_btn.click(fn=_on_advice, inputs=[adv_hazard, adv_question], outputs=[adv_html])
        adv_hazard.change(fn=lambda h: _on_advice(h, ""), inputs=[adv_hazard], outputs=[adv_html])

    gr.Markdown("---")

    # ── Scam & Legitimacy Scanner Section ──
    gr.Markdown(
        "### 🔍 Scam & Legitimacy Inspector\n"
        "Received a suspicious flood relief message, QR/payment request, or link? Paste it below to verify domain integrity, "
        "official registry status, and IBM Granite AI risk signals."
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
            live_lookup_cb = gr.Checkbox(
                label="Live WHOIS / Redirect Check (falls back with note if offline)",
                value=True,
            )
            contacts_radio = gr.Radio(
                choices=["Not sure", "Yes", "No"],
                value="Not sure",
                label="Is the sender in your contacts? (not stored)",
            )
            with gr.Group(elem_classes=["rg-examples"]):
                gr.HTML(
                    '<div class="rg-examples-label" title="Sample messages to try the scanner. They fill the box above and are not part of your results.">🧪 Try an example. These are sample inputs, not part of your results.</div>'
                )
                example_cat_dd = gr.Dropdown(
                    choices=list(_EXAMPLE_CATEGORIES), value=None, label="1. Pick a scam type"
                )
                example_dd = gr.Dropdown(
                    choices=[], value=None, label="2. Pick an example (fills the message box)"
                )

            submit_btn = gr.Button("🔍 Scan & Verify", variant="primary")

        with gr.Column(scale=6):
            result_html = gr.HTML(
                value=(
                    '<div class="rg-card" style="color:#a8a8a8;">'
                    "Enter a message or URL on the left (or try an example) and click "
                    "<b>🔍 Scan &amp; Verify</b> to view the threat score, check matrix, and nearest verified aid."
                    "</div>"
                ),
                label="Scan Verdict",
            )
            copy_box = gr.Textbox(
                label="📋 Copy this result to share (plain text)",
                lines=6,
                max_lines=14,
                interactive=False,
                buttons=["copy"],
            )

    with gr.Accordion("ℹ️ How IBM Granite Works & Future Scale Roadmap", open=False):
        gr.Markdown(
            "**How IBM Granite works in ReliefGuard (Three-Gate Pipeline):**\n"
            "1. **Gate 1 (Deterministic Code — No AI):** Strips personal data (emails, phones, SSNs, names) with Microsoft Presidio before anything leaves your machine, checks official domain ownership against `verified_orgs.json`, runs optional live WHOIS/redirect checks, and flags payment/credential-harvesting scams.\n"
            "2. **Gate 2 (IBM Granite via Ollama / watsonx.ai):** Evaluates the scrubbed text together with the target domain, ZIP hint, and nearby verified shelters to score 4 risk dimensions (`urgency_pressure`, `impersonation`, `geo_implausible`, `template_match`) and generate a plain-English explanation.\n"
            "3. **Gate 3 (Deterministic Policy — Fail-Closed):** Applies weighted scoring and a hard cap (`<= 30`) whenever high-confidence scam indicators fire. **The AI model can lower trust or explain risk, never override a code-level block.**\n\n"
            "**Future Scale-Up Roadmap (Beyond This Prototype):**\n"
            "- Connect live **FEMA Open Shelters**, **211**, and state emergency feeds instead of the 6 Fort Myers prototype sites.\n"
            "- Persist community scam reports and shelter check-ins in a database instead of in-memory state.\n"
            "- Add SMS / WhatsApp bot intake for residents with low bandwidth during disasters, and deploy on **IBM Cloud Code Engine + watsonx.ai**."
        )

    # ── Event wiring ──
    example_cat_dd.change(
        fn=lambda cat: gr.update(choices=list(_EXAMPLE_CATEGORIES.get(cat, {})), value=None),
        inputs=[example_cat_dd],
        outputs=[example_dd],
    )
    example_dd.change(
        fn=lambda cat, name: (
            _EXAMPLE_CATEGORIES.get(cat, {}).get(name, ("", ""))
            if cat and name and name in _EXAMPLE_CATEGORIES.get(cat, {})
            else (gr.update(), gr.update())
        ),
        inputs=[example_cat_dd, example_dd],
        outputs=[text_input, url_input],
    )

    update_map_btn.click(
        fn=_on_zip_search,
        inputs=[zip_input, flood_zone_dd, site_type_dd, fresh_only_cb, expand_map_cb],
        outputs=[flood_zone_dd, triage_strip_html, map_html, nearby_sites_html, weather_html],
    )
    zip_input.submit(
        fn=_on_zip_search,
        inputs=[zip_input, flood_zone_dd, site_type_dd, fresh_only_cb, expand_map_cb],
        outputs=[flood_zone_dd, triage_strip_html, map_html, nearby_sites_html, weather_html],
    )
    site_type_dd.change(
        fn=_on_refresh_map,
        inputs=[zip_input, flood_zone_dd, site_type_dd, fresh_only_cb, expand_map_cb],
        outputs=[triage_strip_html, map_html, nearby_sites_html, weather_html],
    )
    fresh_only_cb.change(
        fn=_on_refresh_map,
        inputs=[zip_input, flood_zone_dd, site_type_dd, fresh_only_cb, expand_map_cb],
        outputs=[triage_strip_html, map_html, nearby_sites_html, weather_html],
    )
    expand_map_cb.change(
        fn=_on_toggle_expand,
        inputs=[zip_input, flood_zone_dd, site_type_dd, fresh_only_cb, expand_map_cb],
        outputs=[sidebar_col, triage_strip_html, map_html, nearby_sites_html, weather_html],
    )
    flood_zone_dd.change(
        fn=_on_zone_change,
        inputs=[flood_zone_dd, site_type_dd, fresh_only_cb, expand_map_cb],
        outputs=[zip_input, triage_strip_html, map_html, nearby_sites_html, weather_html],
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
            expand_map_cb,
            contacts_radio,
        ],
        outputs=[result_html, triage_strip_html, map_html, nearby_sites_html, weather_html],
    ).then(fn=verdict_to_text, inputs=[result_html], outputs=[copy_box])

def render_scam_types_html(scam_types: list[dict]) -> str:
    """Render the 'Scam types found' chips for the verdict card."""
    if not scam_types:
        return '<div style="font-size:0.82rem;color:#a8a8a8;">No known scam pattern found. Still check the sender before acting.</div>'
    else:
        from core.scam_types import next_steps, REPORT_LINKS
        import html
        chips = ''.join(
            f'<span class="rg-scamtype" title="{html.escape(t["reason"])}">'
            f'{t["icon"]} <b>{html.escape(t["label"])}</b><br>'
            f'<span class="rg-scamtype-why">{html.escape(t["reason"])}</span>'
            '</span>'
            for t in scam_types
        )
        steps = next_steps(scam_types)
        items = ''.join(f'<li>{html.escape(s)}</li>' for s in steps)
        links = ' · '.join(f'<a href="{html.escape(u)}" target="_blank" rel="noopener">{html.escape(l)}</a>' for l, u in REPORT_LINKS)
        checklist = ('<div class="rg-nextsteps"><div class="rg-adv-tag">What to do next</div>'
                     f'<ul>{items}</ul><div class="rg-nextsteps-report">{links}</div></div>')
        return f'<div style="display:flex;flex-wrap:wrap;gap:8px;">{chips}{checklist}</div>'

def _on_advice(hazard_key: str, question: str) -> str:
    """Handle the "What do I do now?" panel: fixed official steps, plus a Granite answer if a question was asked."""
    from core.advisory import ask, render_advisory_html
    question = (question or "").strip()
    if not question:
        return render_advisory_html(hazard_key)
    result = ask(hazard_key, question)
    return render_advisory_html(hazard_key, result.get("ai_answer"), result.get("error"))

def verdict_to_text(verdict_html: str) -> str:
    """Turn the rendered verdict card into plain text a person can copy and share."""
    import html as _html, re as _re
    if not (verdict_html or "").strip() or "Enter a message or URL" in verdict_html: return ""
    t = _re.sub(r'<style.*?</style>|<script.*?</script>', '', verdict_html, flags=_re.DOTALL | _re.IGNORECASE)
    t = _re.sub(r"<li[^>]*>", "\n- ", t, flags=_re.IGNORECASE)
    t = _re.sub(r"</(div|li|p|h[1-6]|tr|span|b)>|<br\s*/?>", "\n", t, flags=_re.IGNORECASE)
    t = _re.sub(r"<[^>]+>", "", t)
    t = _html.unescape(t)
    lines = [line.strip() for line in t.splitlines() if line.strip()]
    lines = [lines[i] for i in range(len(lines)) if i == 0 or lines[i] != lines[i-1]]
    _drop = ("Ref:", "0 (Scam)", "100 (Verified)", "Threat Intelligence Verdict & Policy Check Matrix")
    lines = [line for line in lines if line and not line.isdigit() and not line.startswith(_drop)]
    body = "\n".join(lines)
    if len(body) > 1500:
        body = body[:1500].rstrip() + " ..."
    return "ReliefGuard check (prototype, verify independently)\n\n" + body + "\n\nIf life is in danger, call 911. Report scams: https://reportfraud.ftc.gov/"
