# ui/coordinator_view.py — M2 rewrite: on-load map, Load sample data, permission gate

import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).parent.parent))

import gradio as gr
from core.pipeline import run_batch as pipeline_run_batch
from core.schema import RawInput

try:
    from ui.flood_zones import load_flood_zones
    from ui.map_builder import build_coordinator_map, build_site_map
    from ui.site_manager import load_sites
    _MAP_AVAILABLE = True
except ImportError:
    _MAP_AVAILABLE = False

_DEMO_PATH = pathlib.Path(__file__).parent.parent / "data" / "demo_inputs.json"


def _load_demo_items() -> list:
    with open(_DEMO_PATH, encoding="utf-8") as fh:
        return json.load(fh)


def _initial_rows(demo_items: list) -> list:
    return [
        [item["id"], item["text"][:80], "PENDING", "", ""]
        for item in demo_items
    ]


def _real_scan_all(demo_items: list) -> list:
    """Run the real pipeline over all demo items and return table rows."""
    raws: list[RawInput] = []
    for item in demo_items:
        raw: RawInput = {"id": item["id"], "text": item["text"], "url": item.get("url")}  # type: ignore[misc]
        if "domain_age_days" in item:
            raw["domain_age_days"] = item["domain_age_days"]  # type: ignore[misc]
        if "redirects_to" in item:
            raw["redirects_to"] = item["redirects_to"]  # type: ignore[misc]
        raws.append(raw)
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
        demo = next((d for d in demo_items if d["id"] == result["id"]), None)
        preview = demo["text"][:80] if demo else result["id"]
        rows.append([result["id"], preview, "SCANNED", score, flag])
    return rows


def _build_initial_map() -> str:
    if not _MAP_AVAILABLE:
        return ""
    try:
        sites = load_sites()
        flood_zones = load_flood_zones("lee_fl")
        return build_site_map(sites, flood_zones)
    except Exception:
        return ""


def _build_scan_map(rows: list, demo_items: list) -> str:
    """Build coordinator map with both sites and claim squares after scanning."""
    if not _MAP_AVAILABLE:
        return ""
    try:
        sites = load_sites()
        flood_zones = load_flood_zones("lee_fl")

        # Build claim locations from results + stored lat/lon
        claim_locations = []
        for row in rows:
            item_id = row[0]
            score = row[3]
            demo = next((d for d in demo_items if d["id"] == item_id), None)
            if demo and "lat" in demo and "lon" in demo:
                claim_locations.append({
                    "lat": demo["lat"],
                    "lon": demo["lon"],
                    "label": item_id,
                    "trust_score": score,
                    "signals": [],
                })

        return build_coordinator_map(sites, claim_locations, flood_zones)
    except Exception:
        return ""


def build() -> None:
    """Render the Coordinator Inbox tab."""
    gr.Markdown(
        "### Coordinator Inbox\n"
        "The map shows verified aid sites. Use **Load sample data** to scan all 10 demo claims and see their verdicts on the map."
    )

    demo_items = _load_demo_items()

    decisions_state = gr.State({})

    table = gr.Dataframe(
        headers=["ID", "Preview", "Status", "Score", "Flag"],
        value=_initial_rows(demo_items),
        datatype=["str", "str", "str", "number", "str"],
        interactive=False,
        label="Inbox",
        wrap=True,
    )

    with gr.Row():
        scan_btn = gr.Button("🔍 Scan All", variant="primary")
        load_btn = gr.Button("📍 Load sample data", variant="secondary")

    map_html = gr.HTML(value=_build_initial_map(), label="Aid Map")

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
        return rows, _build_initial_map()

    def _on_load_sample():
        rows = _real_scan_all(demo_items)
        html = _build_scan_map(rows, demo_items)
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
    load_btn.click(fn=_on_load_sample, inputs=[], outputs=[table, map_html])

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
