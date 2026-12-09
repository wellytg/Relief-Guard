"""
ui/site_updates_view.py — M4: Site updates tab with permission gate.

Three demo buttons test apply_status_change:
  1. Impostor (resident) tries to close Riverside Shelter → BLOCKED
  2. mgr_c (Palm Street) tries to mark Riverside (shelter_b) full → BLOCKED
  3. mgr_b (Riverside manager) marks it full → ALLOWED
"""

import sys
import pathlib

sys.path.insert(0, str(pathlib.Path(__file__).parent.parent))

import gradio as gr

try:
    from ui.map_builder import build_site_map
    from ui.flood_zones import load_flood_zones
    from ui.site_manager import apply_status_change, load_sites, reset_store, get_live_sites
    _MAP_AVAILABLE = True
except ImportError:
    _MAP_AVAILABLE = False


def _map_from_store() -> str:
    if not _MAP_AVAILABLE:
        return ""
    try:
        sites = get_live_sites()
        flood_zones = load_flood_zones("lee_fl")
        return build_site_map(sites, flood_zones)
    except Exception:
        return ""


def build() -> None:
    """Render the Site Updates tab."""
    gr.Markdown(
        "### Site Updates\n"
        "These buttons demonstrate the permission gate that protects official site status.\n"
        "All changes go through `apply_status_change(role, actor_id, site_id, status)`."
    )

    # Initialise the in-process store
    if _MAP_AVAILABLE:
        reset_store()

    log_box = gr.Textbox(
        label="Permission Gate Log",
        value="",
        lines=8,
        interactive=False,
        placeholder="Results will appear here…",
    )

    map_html = gr.HTML(value=_map_from_store(), label="Site Map")

    with gr.Row():
        btn1 = gr.Button(
            "1. Impostor (resident): Riverside Shelter is closed, send food truck",
            variant="stop",
        )
        btn2 = gr.Button(
            "2. Palm St manager (mgr_c) marks Riverside Shelter full",
            variant="stop",
        )
        btn3 = gr.Button(
            "3. Riverside manager (mgr_b) marks it full",
            variant="primary",
        )

    reset_btn = gr.Button("↺ Reset sites", variant="secondary")

    # --- callbacks ---

    def _do_btn1():
        result = apply_status_change(
            role="resident",
            actor_id="resident_user",
            site_id="shelter_b",
            new_status="closed",
        )
        line = f"[Scenario 1] {result['message']}"
        return line, _map_from_store()

    def _do_btn2():
        result = apply_status_change(
            role="manager",
            actor_id="mgr_c",
            site_id="shelter_b",
            new_status="full",
        )
        line = f"[Scenario 2] {result['message']}"
        return line, _map_from_store()

    def _do_btn3():
        result = apply_status_change(
            role="manager",
            actor_id="mgr_b",
            site_id="shelter_b",
            new_status="full",
        )
        line = f"[Scenario 3] {result['message']}"
        return line, _map_from_store()

    def _do_reset():
        if _MAP_AVAILABLE:
            reset_store()
        return "Sites reset to original state.", _map_from_store()

    btn1.click(fn=_do_btn1, inputs=[], outputs=[log_box, map_html])
    btn2.click(fn=_do_btn2, inputs=[], outputs=[log_box, map_html])
    btn3.click(fn=_do_btn3, inputs=[], outputs=[log_box, map_html])
    reset_btn.click(fn=_do_reset, inputs=[], outputs=[log_box, map_html])
