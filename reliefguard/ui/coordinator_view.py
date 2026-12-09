# ui/coordinator_view.py — wired to real pipeline in Wave 2 (I3)

import json
import pathlib
import re
import sys

# Ensure project root is on sys.path
sys.path.insert(0, str(pathlib.Path(__file__).parent.parent))

import gradio as gr
from core.pipeline import run_batch as pipeline_run_batch
from core.schema import RawInput

try:
    from ui.geocoder import geocode
    from ui.flood_zones import load_flood_zones
    from ui.map_builder import build_coordinator_map
    _MAP_AVAILABLE = True
except ImportError:
    _MAP_AVAILABLE = False

_DEMO_PATH = pathlib.Path(__file__).parent.parent / "data" / "demo_inputs.json"

_ZIP_RE = re.compile(r'\b\d{5}(-\d{4})?\b')


def _extract_zip(text: str) -> "str | None":
    """Return the first US zip code found in text, or None."""
    m = _ZIP_RE.search(text)
    return m.group(0)[:5] if m else None


def _build_batch_map_html(results: list, demo_items: list) -> str:
    """Geocode each result's zip and return a Folium map HTML string."""
    if not _MAP_AVAILABLE:
        return ""

    locations = []
    for result in results:
        item_id = result["id"]
        score = result["score"]
        demo = next((d for d in demo_items if d["id"] == item_id), None)
        text = demo["text"] if demo else ""
        zip_code = _extract_zip(text)
        if not zip_code:
            continue
        coords = geocode(zip_code)
        if coords is None:
            continue
        locations.append({"lat": coords["lat"], "lon": coords["lon"], "label": item_id, "trust_score": score})

    if not locations:
        return ""

    flood_zones = load_flood_zones()
    return build_coordinator_map(locations, flood_zones)


def _load_demo_items() -> list:
    with open(_DEMO_PATH, encoding="utf-8") as fh:
        return json.load(fh)


def _initial_rows(demo_items: list) -> list:
    """Build the initial table with PENDING rows (no scores yet)."""
    return [
        [item["id"], item["text"][:80], "PENDING", "", ""]
        for item in demo_items
    ]


def _real_scan_all(demo_items: list) -> list:
    """Run the real pipeline over all demo items and return table rows."""
    raws: list[RawInput] = [
        {"id": item["id"], "text": item["text"], "url": item.get("url")}
        for item in demo_items
    ]
    results = pipeline_run_batch(raws)
    rows = []
    for result in results:
        score = result["score"]
        if result.get("unverified"):
            flag = "⚪ UNVERIFIED"
        elif score <= 30:
            flag = "🔴 FLAGGED"
        elif score <= 60:
            flag = "🟡 SUSPICIOUS"
        else:
            flag = "🟢 PASS"
        # Find the matching demo item preview
        demo = next((d for d in demo_items if d["id"] == result["id"]), None)
        preview = demo["text"][:80] if demo else result["id"]
        rows.append([result["id"], preview, "SCANNED", score, flag])
    return rows


def build() -> None:
    """Render the Coordinator Inbox tab inside the current gr.Blocks context."""
    gr.Markdown(
        "### Coordinator Inbox\n"
        "Batch-scan all demo items and approve or block individual entries."
    )

    demo_items = _load_demo_items()

    # --- state ---
    decisions_state = gr.State({})   # {id: "APPROVED" | "BLOCKED"}

    # --- table ---
    table = gr.Dataframe(
        headers=["ID", "Preview", "Status", "Score", "Flag"],
        value=_initial_rows(demo_items),
        datatype=["str", "str", "str", "number", "str"],
        interactive=False,
        label="Inbox",
        wrap=True,
    )

    scan_btn = gr.Button("🔍 Scan All", variant="primary")

    map_html = gr.HTML(value="", label="Batch Map")

    gr.Markdown("---")
    gr.Markdown("#### Row Action")

    with gr.Row():
        selected_id = gr.Textbox(
            label="Selected ID",
            placeholder="Type an ID from the table above, e.g. scam_001",
            scale=3,
        )
        approve_btn = gr.Button("✅ Approve", variant="secondary", scale=1)
        block_btn = gr.Button("🚫 Block", variant="stop", scale=1)

    decision_log = gr.Textbox(
        label="Decision Log",
        value="",
        lines=6,
        interactive=False,
        placeholder="Approve/Block decisions will appear here…",
    )

    # --- callbacks ---

    def _on_scan_all():
        rows = _real_scan_all(demo_items)
        # Reconstruct results list from rows to pass to map builder
        results = [
            {"id": row[0], "score": row[3]}
            for row in rows
        ]
        html = _build_batch_map_html(results, demo_items)
        return rows, html

    def _on_approve(sel_id: str, decisions: dict):
        sel_id = sel_id.strip()
        if not sel_id:
            return decisions, _format_log(decisions)
        decisions = {**decisions, sel_id: "✅ APPROVED"}
        return decisions, _format_log(decisions)

    def _on_block(sel_id: str, decisions: dict):
        sel_id = sel_id.strip()
        if not sel_id:
            return decisions, _format_log(decisions)
        decisions = {**decisions, sel_id: "🚫 BLOCKED"}
        return decisions, _format_log(decisions)

    def _format_log(decisions: dict) -> str:
        if not decisions:
            return ""
        return "\n".join(f"{k}  →  {v}" for k, v in decisions.items())

    scan_btn.click(fn=_on_scan_all, inputs=[], outputs=[table, map_html])

    approve_btn.click(
        fn=_on_approve,
        inputs=[selected_id, decisions_state],
        outputs=[decisions_state, decision_log],
    )

    block_btn.click(
        fn=_on_block,
        inputs=[selected_id, decisions_state],
        outputs=[decisions_state, decision_log],
    )
