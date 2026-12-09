# ui/resident_view.py — wired to real pipeline in Wave 2 (I2)

import hashlib
import json
import re
import sys
import pathlib
# Ensure the project root is on sys.path when running from ui/
sys.path.insert(0, str(pathlib.Path(__file__).parent.parent))

import gradio as gr
from core.pipeline import run as pipeline_run
from core.schema import RawInput

_DEMO_PATH = pathlib.Path(__file__).parent.parent / "data" / "demo_inputs.json"


def _load_demo_index() -> dict[str, str]:
    """Return {text: id} for all demo items for quick lookup."""
    try:
        with open(_DEMO_PATH, encoding="utf-8") as fh:
            items = json.load(fh)
        return {item["text"]: item["id"] for item in items}
    except Exception:
        return {}


_DEMO_INDEX: dict[str, str] = _load_demo_index()


def _make_item_id(text: str, url: str) -> str:
    """
    C2: If text exactly matches a demo item, return its demo id.
    Otherwise return 'live_' + first 12 hex chars of sha256(text+url).
    """
    if text in _DEMO_INDEX:
        return _DEMO_INDEX[text]
    h = hashlib.sha256((text + (url or "")).encode("utf-8")).hexdigest()
    return f"live_{h[:12]}"

try:
    from ui.geocoder import geocode
    from ui.flood_zones import load_flood_zones
    from ui.map_builder import build_resident_map
    _MAP_AVAILABLE = True
except Exception:
    _MAP_AVAILABLE = False


def _real_run(text: str, url: str) -> dict:
    """Call the real pipeline and return a plain dict for the renderer."""
    item_id = _make_item_id(text, url.strip())
    # For demo items, also pull fixture fields (domain_age_days, redirects_to)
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


def _score_color(score: int) -> str:
    if score <= 30:
        return "#c0392b"   # red
    if score <= 60:
        return "#e67e22"   # amber
    return "#27ae60"       # green


def _status_label(score: int, hard_floored: bool) -> str:
    if hard_floored or score <= 30:
        return "SCAM"
    if score <= 60:
        return "SUSPICIOUS"
    return "LIKELY LEGITIMATE"


def _render_result(result: dict) -> str:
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
    return f"""
{unverified_banner}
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


def _extract_zip(text: str) -> "str | None":
    m = re.search(r'\b\d{5}(-\d{4})?\b', text)
    return m.group(0)[:5] if m else None


def _build_map_html(text: str, trust_score: int) -> str:
    if not _MAP_AVAILABLE:
        return ""
    zip_code = _extract_zip(text)
    if not zip_code:
        return ""
    coords = geocode(zip_code)
    if coords is None:
        return ""
    lat = coords["lat"]
    lon = coords["lon"]
    flood_zone_features = load_flood_zones()
    return build_resident_map(lat, lon, label=zip_code, trust_score=trust_score,
                               flood_zones=flood_zone_features)


def _on_submit(text: str, url: str) -> tuple:
    if not text.strip():
        empty = "<p style='color:#888'>Enter a message or URL above and press <b>Check This</b>.</p>"
        return empty, ""
    result = _real_run(text, url)
    score_html = _render_result(result)
    map_html = _build_map_html(text, result["score"])
    return score_html, map_html


def build() -> None:
    """Render the Resident Scanner tab inside the current gr.Blocks context."""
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

    map_html = gr.HTML(value="", label="Flood Risk Map")

    submit_btn.click(
        fn=_on_submit,
        inputs=[text_input, url_input],
        outputs=[result_html, map_html],
    )
