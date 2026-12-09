# ui/resident_view.py — M2/M3 rewrite: on-load map, nearest verified site

import hashlib
import json
import math
import re
import sys
import pathlib

sys.path.insert(0, str(pathlib.Path(__file__).parent.parent))

import gradio as gr
from core.pipeline import run as pipeline_run
from core.schema import RawInput

_DEMO_PATH = pathlib.Path(__file__).parent.parent / "data" / "demo_inputs.json"


def _load_demo_index() -> dict[str, str]:
    try:
        with open(_DEMO_PATH, encoding="utf-8") as fh:
            items = json.load(fh)
        return {item["text"]: item["id"] for item in items}
    except Exception:
        return {}


_DEMO_INDEX: dict[str, str] = _load_demo_index()


def _make_item_id(text: str, url: str) -> str:
    if text in _DEMO_INDEX:
        return _DEMO_INDEX[text]
    h = hashlib.sha256((text + (url or "")).encode("utf-8")).hexdigest()
    return f"live_{h[:12]}"


try:
    from ui.flood_zones import load_flood_zones
    from ui.map_builder import build_resident_map, build_site_map
    from ui.site_manager import load_sites, freshness
    _MAP_AVAILABLE = True
except Exception:
    _MAP_AVAILABLE = False


# ---------------------------------------------------------------------------
# Nearest non-stale verified site
# ---------------------------------------------------------------------------

def _haversine(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Return approximate distance in km between two lat/lon points."""
    R = 6371.0
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2
    return R * 2 * math.asin(math.sqrt(a))


def _find_nearest_site(lat: float, lon: float, need_type: str, sites: list) -> dict | None:
    """
    Find the nearest non-stale site matching need_type (food/shelter).
    Falls back to any non-stale site if no type match exists.
    Returns None if all sites are stale.
    """
    non_stale = [s for s in sites if freshness(s) != "stale"]
    if not non_stale:
        return None

    # Prefer matching type
    typed = [s for s in non_stale if s.get("type") == need_type]
    candidates = typed if typed else non_stale

    return min(
        candidates,
        key=lambda s: _haversine(lat, lon, s["lat"], s["lon"]),
    )


def _guess_need_type(text: str) -> str:
    text_lower = text.lower()
    if any(w in text_lower for w in ("food", "meal", "nutrition", "pantry", "kitchen", "hunger", "harvest", "plate", "grocer", "water")):
        return "food"
    return "shelter"


# ---------------------------------------------------------------------------
# Pipeline runner
# ---------------------------------------------------------------------------

def _real_run(text: str, url: str) -> dict:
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
        **demo_extra,  # type: ignore[misc]
    }
    result = pipeline_run(raw)
    return dict(result)


# ---------------------------------------------------------------------------
# Result renderer
# ---------------------------------------------------------------------------

def _score_color(score: int) -> str:
    if score <= 30:
        return "#c0392b"
    if score <= 60:
        return "#e67e22"
    return "#27ae60"


def _status_label(score: int, hard_floored: bool) -> str:
    if hard_floored or score <= 30:
        return "SCAM"
    if score <= 60:
        return "SUSPICIOUS"
    return "LIKELY LEGITIMATE"


def _render_result(result: dict, nearest_site: dict | None = None) -> str:
    score = result["score"]
    color = _score_color(score)
    status = _status_label(score, result["hard_floored"])
    signals_html = "".join(
        f'<li style="margin:2px 0">{s}</li>' for s in result["signals"]
    )
    unverified_banner = (
        '<div style="background:#fff3cd;border:1px solid #ffc107;border-radius:6px;'
        'padding:8px 12px;margin-bottom:12px;font-weight:600;color:#856404;">'
        "⚠️  UNVERIFIED — one or more checks could not complete. "
        "Result may be incomplete."
        "</div>"
        if result.get("unverified")
        else ""
    )

    # Nearby verified site banner for SCAM/SUSPICIOUS
    nearby_html = ""
    if nearest_site and status in ("SCAM", "SUSPICIOUS"):
        minutes = nearest_site.get("checkin_minutes_ago", "?")
        nearby_html = (
            '<div style="background:#d4edda;border:1px solid #27ae60;border-radius:6px;'
            'padding:8px 12px;margin-bottom:12px;color:#155724;">'
            f"✅ <b>Verified help nearby:</b> {nearest_site['name']} "
            f"({nearest_site.get('type','?')}, checked in {minutes} min ago)"
            "</div>"
        )

    return f"""
{unverified_banner}
{nearby_html}
<div class="rg-card" style="max-width:560px">
  <div style="display:flex;align-items:center;gap:16px;margin-bottom:14px">
    <div style="background:{color};color:#fff;border-radius:50%;width:72px;height:72px;
                display:flex;align-items:center;justify-content:center;
                font-size:1.6rem;font-weight:700;flex-shrink:0">
      {score}
    </div>
    <div>
      <div style="font-size:1.3rem;font-weight:700;color:{color}">{status}</div>
      <div style="font-size:0.8rem;color:var(--rg-muted,#8d8d8d)">Trust Score (0 = definite scam, 100 = verified)</div>
    </div>
  </div>

  <div class="rg-card" style="margin-bottom:10px">
    <div style="font-weight:600;margin-bottom:4px">Detected signals</div>
    <ul style="margin:0;padding-left:18px">{signals_html}</ul>
  </div>

  <div class="rg-card" style="margin-bottom:10px">
    <div style="font-weight:600;margin-bottom:4px">Recommendation</div>
    <div>{result["recommendation"]}</div>
  </div>

  <div style="font-size:0.75rem;color:var(--rg-muted,#8d8d8d)">Audit ref: {result["audit_ref"]}</div>
</div>
<div style="margin-top:12px;font-size:0.72rem;color:#666;text-align:center;border-top:1px solid #3d3d3d;padding-top:8px">
  Demo messages are simulated. Real organisations appear only as verified examples.
</div>
"""


# ---------------------------------------------------------------------------
# Map builders
# ---------------------------------------------------------------------------

def _build_initial_map() -> str:
    """Build the on-load map with 6 sites and Lee County flood zone."""
    if not _MAP_AVAILABLE:
        return ""
    try:
        sites = load_sites()
        flood_zones = load_flood_zones("lee_fl")
        return build_site_map(sites, flood_zones)
    except Exception:
        return ""


def _build_claim_map(lat: float, lon: float, label: str, trust_score: int,
                     nearest_site: dict | None = None) -> str:
    """Build map after a claim is checked."""
    if not _MAP_AVAILABLE:
        return ""
    try:
        sites = load_sites()
        flood_zones = load_flood_zones("lee_fl")
        return build_resident_map(
            lat=lat, lon=lon, label=label, trust_score=trust_score,
            flood_zones=flood_zones, sites=sites, nearest_site=nearest_site,
        )
    except Exception:
        return ""


# ---------------------------------------------------------------------------
# Event handlers
# ---------------------------------------------------------------------------

def _on_submit(text: str, url: str) -> tuple:
    if not text.strip():
        empty = "<p style='color:#888'>Enter a message or URL above and press <b>Check This</b>.</p>"
        return empty, _build_initial_map()

    result = _real_run(text, url)
    score = result["score"]
    hard_floored = result.get("hard_floored", False)
    status = _status_label(score, hard_floored)

    # M3: find nearest site for SCAM/SUSPICIOUS using stored lat/lon when available
    nearest_site = None
    lat, lon = None, None

    # Try to get lat/lon from demo_inputs first
    item_id = result.get("id", "")
    try:
        with open(_DEMO_PATH, encoding="utf-8") as fh:
            demo_items = json.load(fh)
        demo = next((d for d in demo_items if d["id"] == item_id), None)
        if demo and "lat" in demo:
            lat = demo["lat"]
            lon = demo["lon"]
    except Exception:
        pass

    if lat is None:
        # Fallback: extract zip and geocode
        m = re.search(r'\b\d{5}(-\d{4})?\b', text)
        zip_code = m.group(0)[:5] if m else None
        if zip_code:
            try:
                from ui.geocoder import geocode
                coords = geocode(zip_code)
                if coords:
                    lat, lon = coords["lat"], coords["lon"]
            except Exception:
                pass

    if status in ("SCAM", "SUSPICIOUS") and _MAP_AVAILABLE:
        need_type = _guess_need_type(text)
        search_lat = lat if lat is not None else 26.625
        search_lon = lon if lon is not None else -81.870
        try:
            sites = load_sites()
            nearest_site = _find_nearest_site(search_lat, search_lon, need_type, sites)
        except Exception:
            pass

    score_html = _render_result(result, nearest_site)

    if lat is not None:
        map_html = _build_claim_map(lat, lon, item_id or "claim", score, nearest_site)
    else:
        map_html = _build_initial_map()

    return score_html, map_html


def build() -> None:
    """Render the Resident Scanner tab."""
    gr.Markdown("### Resident Scanner\nPaste a suspicious message, donation request, or URL to check its trustworthiness.")

    with gr.Row():
        with gr.Column(scale=3):
            text_input = gr.Textbox(
                label="Paste suspicious message, donation request, or URL",
                placeholder="e.g. URGENT: Flood victims need help NOW. Donate via QR code…",
                lines=5,
            )
            url_input = gr.Textbox(
                label="URL (optional)",
                placeholder="https://example.org/donate",
                lines=1,
            )
            submit_btn = gr.Button("Check This", variant="primary")

        with gr.Column(scale=4):
            result_html = gr.HTML(
                value="<p style='color:#888'>Enter a message or URL above and press <b>Check This</b>.</p>",
                label="Result",
            )

    map_html = gr.HTML(value=_build_initial_map(), label="Aid Map")

    submit_btn.click(
        fn=_on_submit,
        inputs=[text_input, url_input],
        outputs=[result_html, map_html],
    )
