# ui/coordinator_view.py — Threat Feed & Shelter Gate (Track D)

from __future__ import annotations

import datetime
import html
import json
import pathlib
import sys
from typing import Optional

sys.path.insert(0, str(pathlib.Path(__file__).parent.parent))

import gradio as gr
from core.pipeline import run_batch as pipeline_run_batch
from core.schema import RawInput
from ui.resident_view import (
    render_check_matrix_html,
    render_score_bar_html,
    render_signal_chips_html,
    score_color,
    status_label,
)

try:
    from ui.flood_zones import load_flood_zones
    from ui.map_builder import build_aid_and_risk_map
    from ui.site_manager import (
        apply_status_change,
        freshness,
        get_live_sites,
        load_report_clusters,
        reset_store,
        format_checkin,
    )
    _MAP_AVAILABLE = True
except ImportError:
    _MAP_AVAILABLE = False

_DEMO_PATH = pathlib.Path(__file__).parent.parent / "data" / "demo_inputs.json"


def _load_demo_items() -> list:
    with open(_DEMO_PATH, encoding="utf-8") as fh:
        return json.load(fh)


def _flag_for_result(result: dict) -> str:
    score = result["score"]
    if result.get("unverified"):
        return "⚪ UNVERIFIED"
    if score <= 30:
        return "🔴 FLAGGED"
    if score <= 60:
        return "🟡 SUSPICIOUS"
    return "🟢 PASS"


def _scan_with_details(demo_items: list) -> tuple[list, dict[str, dict]]:
    """Run pipeline_run_batch and return (5-column rows, results_by_id)."""
    raws: list[RawInput] = []
    for item in demo_items:
        raw: RawInput = {"id": item["id"], "text": item["text"], "url": item.get("url")}  # type: ignore[misc]
        if "domain_age_days" in item:
            raw["domain_age_days"] = item["domain_age_days"]  # type: ignore[misc]
        if "redirects_to" in item:
            raw["redirects_to"] = item["redirects_to"]  # type: ignore[misc]
        raws.append(raw)

    results = pipeline_run_batch(raws)
    rows: list = []
    results_by_id: dict[str, dict] = {}
    for result in results:
        res_dict = dict(result)
        results_by_id[res_dict["id"]] = res_dict
        flag = _flag_for_result(res_dict)
        demo = next((d for d in demo_items if d["id"] == res_dict["id"]), None)
        preview = demo["text"][:80] if demo else res_dict["id"]
        rows.append([res_dict["id"], preview, "SCANNED", res_dict["score"], flag])
    return rows, results_by_id


def _real_scan_all(demo_items: list) -> list:
    """Run the real pipeline over all demo items and return 5-col table rows."""
    rows, _ = _scan_with_details(demo_items)
    return rows


def _attach_action_column(rows_5col: list, decisions: dict[str, str]) -> list:
    """Append the 6th Action column without mutating _real_scan_all's 5-col contract."""
    return [
        [*row[:5], decisions.get(row[0], "—")]
        for row in rows_5col
    ]


def _initial_table_rows(demo_items: list) -> list:
    return [
        [item["id"], item["text"][:80], "PENDING", None, "—", "—"]
        for item in demo_items
    ]


# ---------------------------------------------------------------------------
# KPI, Map, Inspector & Shelter Summary Renderers
# ---------------------------------------------------------------------------

def _render_kpi_html(rows_6col: list, decisions: dict[str, str]) -> str:
    flagged = sum(1 for r in rows_6col if "FLAGGED" in str(r[4]))
    suspicious = sum(1 for r in rows_6col if "SUSPICIOUS" in str(r[4]))
    passing = sum(1 for r in rows_6col if "PASS" in str(r[4]))
    reviewed = len(decisions)
    total = len(rows_6col)

    return (
        '<div class="rg-kpi-grid">'
        '<div class="rg-kpi-card" style="border-left:3px solid #da1e28">'
        '<div class="rg-kpi-label">Flagged (Scam)</div>'
        f'<div class="rg-kpi-value" style="color:#fa4d56">{flagged}</div>'
        "</div>"
        '<div class="rg-kpi-card" style="border-left:3px solid #f1c21b">'
        '<div class="rg-kpi-label">Suspicious</div>'
        f'<div class="rg-kpi-value" style="color:#f1c21b">{suspicious}</div>'
        "</div>"
        '<div class="rg-kpi-card" style="border-left:3px solid #24a148">'
        '<div class="rg-kpi-label">Pass (Legitimate)</div>'
        f'<div class="rg-kpi-value" style="color:#42be65">{passing}</div>'
        "</div>"
        '<div class="rg-kpi-card" style="border-left:3px solid #0f62fe">'
        '<div class="rg-kpi-label">Coordinator Reviewed</div>'
        f'<div class="rg-kpi-value" style="color:#78a9ff">{reviewed} / {total}</div>'
        "</div>"
        "</div>"
    )


def _render_claim_inspector_html(
    item_id: str,
    demo_items: list,
    results_by_id: dict[str, dict],
    decisions: dict[str, str],
) -> str:
    if not item_id:
        return (
            '<div class="rg-inspector" style="color:#a8a8a8;">'
            "Click any row in the <b>Threat Inbox</b> table to inspect full message content, "
            "trust score, explanation, and signal checks."
            "</div>"
        )

    demo = next((d for d in demo_items if d["id"] == item_id), None)
    result = results_by_id.get(item_id)
    decision = decisions.get(item_id, "Unreviewed")

    full_text = html.escape(str(demo["text"])) if demo else f"Item {html.escape(item_id)}"
    url_val = demo.get("url") if demo else None
    url_html = (
        f'<div class="rg-mono" style="font-size:0.78rem;color:#78a9ff;margin-top:4px;">'
        f'URL: {html.escape(str(url_val))}</div>'
        if url_val
        else '<div style="font-size:0.75rem;color:#8d8d8d;margin-top:4px;">No URL provided</div>'
    )

    if not result:
        return (
            '<div class="rg-inspector">'
            '<div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px;">'
            f'<span style="font-weight:700;font-size:0.95rem;">Claim Inspector — <span class="rg-mono">{html.escape(item_id)}</span></span>'
            '<span class="rg-chip rg-chip-amber">PENDING SCAN</span>'
            "</div>"
            f'<div style="background:#1c1c1c;border:1px solid #3d3d3d;border-radius:4px;padding:10px;font-size:0.85rem;">{full_text}{url_html}</div>'
            '<div style="margin-top:8px;font-size:0.8rem;color:#a8a8a8;">'
            "Click <b>🔍 Scan All &amp; Update Map</b> to run the 3-gate verification pipeline."
            "</div></div>"
        )

    score = int(result["score"])
    color = score_color(score)
    status = status_label(score, bool(result.get("hard_floored")))
    chip_cls = "rg-chip-red" if status == "SCAM" else ("rg-chip-amber" if status == "SUSPICIOUS" else "rg-chip-green")
    explanation = html.escape(str(result.get("explanation") or "—"))
    recommendation = html.escape(str(result.get("recommendation") or "—"))
    checks_html = render_check_matrix_html(result.get("checks") or [])
    signals_html = render_signal_chips_html(result.get("signals") or [], score)
    bar_html = render_score_bar_html(score)

    return (
        '<div class="rg-inspector">'
        '<div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px;margin-bottom:8px;">'
        f'<div style="font-weight:700;font-size:0.98rem;">Claim Inspector — <span class="rg-mono">{html.escape(item_id)}</span></div>'
        '<div style="display:flex;align-items:center;gap:8px;">'
        f'<span class="rg-chip {chip_cls}">{status} · {score}/100</span>'
        f'<span class="rg-chip rg-chip-blue">{html.escape(decision)}</span>'
        "</div>"
        "</div>"
        f"{bar_html}"
        '<div style="margin-top:10px;background:#1c1c1c;border:1px solid #3d3d3d;border-radius:4px;padding:10px;">'
        '<div style="font-size:0.72rem;text-transform:uppercase;color:#8d8d8d;margin-bottom:3px;">Full Message</div>'
        f'<div style="font-size:0.84rem;line-height:1.45;color:#F4F4F4;">{full_text}</div>'
        f"{url_html}"
        "</div>"
        '<div style="margin-top:10px;background:#1c1c1c;border-left:3px solid ' + color + ';border-radius:4px;padding:9px 10px;">'
        '<div style="font-size:0.72rem;text-transform:uppercase;color:#8d8d8d;margin-bottom:3px;">Explanation</div>'
        f'<div style="font-size:0.83rem;color:#F4F4F4;">{explanation}</div>'
        "</div>"
        '<div style="margin-top:10px;">'
        '<div style="font-size:0.72rem;text-transform:uppercase;color:#8d8d8d;margin-bottom:5px;">Signal Checks</div>'
        f"{signals_html}"
        "</div>"
        '<div style="margin-top:10px;">'
        '<div style="font-size:0.72rem;text-transform:uppercase;color:#8d8d8d;margin-bottom:5px;">Check Matrix</div>'
        f"{checks_html}"
        "</div>"
        f'<div style="margin-top:8px;font-size:0.8rem;color:#c6c6c6;"><b>Recommendation:</b> {recommendation}</div>'
        "</div>"
    )


def _render_site_status_html(sites: list[dict]) -> str:
    """Render live shelter/food site status summary cards for Section 2."""
    rows: list[str] = []
    for s in sites:
        sid = html.escape(str(s.get("id", "")))
        name = html.escape(str(s.get("name", "")))
        mgr = html.escape(str(s.get("manager_id", "")))
        status = html.escape(str(s.get("status", "open")).upper())
        minutes = html.escape(str(s.get("checkin_minutes_ago", "?")))
        f = freshness(s)
        f_cls = f"rg-freshness-{f}"
        s_color = "#42be65" if status == "OPEN" else ("#f1c21b" if status in ("FULL", "LIMITED") else "#fa4d56")
        rows.append(
            "<tr>"
            f'<td class="rg-mono">{sid}</td>'
            f'<td style="font-weight:600">{name}</td>'
            f'<td class="rg-mono" style="color:#78a9ff">{mgr}</td>'
            f'<td style="font-weight:700;color:{s_color}">{status}</td>'
            f'<td><span class="rg-freshness-badge {f_cls}">{f.upper()} · {html.escape(format_checkin(s))}</span></td>'
            "</tr>"
        )
    return (
        '<table class="rg-check-table">'
        "<thead><tr><th>Site ID</th><th>Site Name</th><th>Owner</th><th>Status</th><th>Freshness</th></tr></thead>"
        f"<tbody>{''.join(rows)}</tbody>"
        "</table>"
    )


def _build_coordinator_threat_map(
    demo_items: list,
    results_by_id: Optional[dict[str, dict]] = None,
) -> str:
    """Build unified Carbon-compatible Folium map with sites, flood zones, heatmap, and scanned claims."""
    if not _MAP_AVAILABLE:
        return ""
    try:
        sites = get_live_sites()
        flood_zones = load_flood_zones("lee_fl")
        clusters = load_report_clusters(include_live=True)

        claim_locations: list[dict] = []
        if results_by_id:
            for item_id, res in results_by_id.items():
                demo = next((d for d in demo_items if d["id"] == item_id), None)
                if demo and "lat" in demo and "lon" in demo:
                    claim_locations.append(
                        {
                            "lat": demo["lat"],
                            "lon": demo["lon"],
                            "label": item_id,
                            "trust_score": res["score"],
                            "signals": res.get("signals") or [],
                        }
                    )

        return build_aid_and_risk_map(
            sites=sites,
            flood_zones=flood_zones,
            report_clusters=clusters,
            claim_locations=claim_locations or None,
            zoom=12,
        )
    except Exception:
        return ""


def _format_decision_log(decisions: dict[str, str]) -> str:
    if not decisions:
        return ""
    return "\n".join(f"{k}  →  {v}" for k, v in decisions.items())


def _append_perm_log(log_entries: list[str], actor_desc: str, message: str) -> tuple[list[str], str]:
    ts = datetime.datetime.now().strftime("%H:%M:%S")
    updated = [*log_entries, f"[{ts}] {actor_desc} → {message}"]
    return updated, "\n".join(updated)


# ---------------------------------------------------------------------------
# Tab 2 UI Builder
# ---------------------------------------------------------------------------

def build() -> None:
    """Render the Threat Feed & Shelter Gate tab."""
    demo_items = _load_demo_items()
    init_rows = _initial_table_rows(demo_items)
    init_results: dict[str, dict] = {}
    init_inspect_id = ""
    try:
        _pre_rows, init_results = _scan_with_details(demo_items)
        init_rows = _attach_action_column(
            [[r[0], r[1], "DEMO (preloaded)", r[3], r[4]] for r in _pre_rows], {}
        )
        init_inspect_id = next((r[0] for r in _pre_rows if "FLAGGED" in str(r[4])), "")
    except Exception:
        init_results = {}
    live_sites = get_live_sites() if _MAP_AVAILABLE else []
    site_choices = [
        (f"{s['name']} ({s['id']}, owner: {s['manager_id']})", s["id"])
        for s in live_sites
    ]

    # Session states
    rows_state = gr.State(init_rows)
    results_state = gr.State(init_results)
    decisions_state = gr.State({})
    perm_log_state = gr.State([])

    # =======================================================================
    # Section 1 — Threat & Incoming Request Feed
    # =======================================================================
    gr.Markdown(
        "### 🛡️ Section 1 — Threat & Incoming Request Feed\n"
        "Batch-scan incoming aid requests, plot threat pins with live signal popups on the map, "
        "and click any row to inspect or approve/block."
    )

    with gr.Row():
        scan_btn = gr.Button("🔍 Scan All & Update Map", variant="primary", scale=2)
        selected_id = gr.Textbox(
            label="Selected Claim ID",
            placeholder="Click a row below or type an ID (e.g. scam_001)",
            scale=3,
        )
        approve_btn = gr.Button("✅ Approve", variant="secondary", scale=1)
        block_btn = gr.Button("🚫 Block", variant="stop", scale=1)

    kpi_html = gr.HTML(value=_render_kpi_html(init_rows, {}), label="Threat Summary")

    with gr.Row():
        with gr.Column(scale=7):
            table = gr.Dataframe(
                headers=["ID", "Preview", "Status", "Score", "Flag", "Action"],
                value=init_rows,
                datatype=["str", "str", "str", "number", "str", "str"],
                interactive=False,
                label="Threat Inbox (click a row to inspect)",
                wrap=True,
            )
            inspector_html = gr.HTML(
                value=_render_claim_inspector_html(init_inspect_id, demo_items, init_results, {}),
                label="Claim Inspector",
            )
        with gr.Column(scale=5):
            map_html = gr.HTML(
                value=_build_coordinator_threat_map(demo_items, init_results),
                elem_classes=["rg-map-wrap"],
                label="Coordinator Threat & Site Map",
            )
            decision_log = gr.Textbox(
                label="Coordinator Decision Log",
                value="",
                lines=5,
                interactive=False,
                placeholder="Approve / Block decisions will appear here…",
            )

    gr.Markdown("---")

    # =======================================================================
    # Section 2 — Shelter Status & Permission Gate
    # =======================================================================
    gr.Markdown(
        "### 🔐 Section 2 — Shelter Status & Permission Gate\n"
        "Every site status update is enforced by `apply_status_change(role, actor_id, site_id, new_status)`. "
        "Only a site's designated `manager_id` may modify its status."
    )

    with gr.Row():
        with gr.Column(scale=6):
            with gr.Row():
                role_dd = gr.Dropdown(
                    label="Role",
                    choices=["manager", "resident", "coordinator"],
                    value="manager",
                    scale=1,
                )
                actor_input = gr.Textbox(
                    label="Actor ID",
                    value="mgr_b",
                    placeholder="e.g. mgr_a, mgr_b, mgr_c, resident_user",
                    scale=2,
                )
                site_dd = gr.Dropdown(
                    label="Verified Site",
                    choices=site_choices,
                    value="shelter_b" if site_choices else None,
                    scale=3,
                )
                new_status_dd = gr.Dropdown(
                    label="New Status",
                    choices=["open", "full", "closed", "limited"],
                    value="full",
                    scale=1,
                )
            apply_gate_btn = gr.Button("Apply Status Change", variant="primary")

            gr.Markdown("#### Quick Permission Gate Scenarios")
            with gr.Row():
                demo_btn1 = gr.Button(
                    "1. Impostor resident (blocked)",
                    variant="stop",
                    size="sm",
                )
                demo_btn2 = gr.Button(
                    "2. Wrong manager mgr_c (blocked)",
                    variant="stop",
                    size="sm",
                )
                demo_btn3 = gr.Button(
                    "3. Correct manager mgr_b (allowed)",
                    variant="primary",
                    size="sm",
                )
                reset_btn = gr.Button("↺ Reset", variant="secondary", size="sm")

            perm_log_box = gr.Textbox(
                label="Permission Audit Log (append-only)",
                value="",
                lines=6,
                interactive=False,
                placeholder="Permission gate attempts and outcomes will be logged here…",
            )

        with gr.Column(scale=5):
            site_status_html = gr.HTML(
                value=_render_site_status_html(live_sites),
                label="Live Shelter & Food Site Registry",
            )

    # =======================================================================
    # Callbacks
    # =======================================================================

    def _on_scan_all(decisions: dict):
        rows_5col, results_by_id = _scan_with_details(demo_items)
        rows_6col = _attach_action_column(rows_5col, decisions)
        kpi = _render_kpi_html(rows_6col, decisions)
        map_out = _build_coordinator_threat_map(demo_items, results_by_id)
        return rows_6col, rows_6col, results_by_id, kpi, map_out

    def _on_row_select(
        evt: gr.SelectData,
        current_rows: list,
        results_by_id: dict,
        decisions: dict,
    ):
        item_id = ""
        if getattr(evt, "row_value", None):
            item_id = str(evt.row_value[0])
        elif getattr(evt, "index", None) is not None:
            idx = evt.index[0] if isinstance(evt.index, (list, tuple)) else evt.index
            if isinstance(idx, int) and 0 <= idx < len(current_rows):
                item_id = str(current_rows[idx][0])
        inspector = _render_claim_inspector_html(item_id, demo_items, results_by_id, decisions)
        return item_id, inspector

    def _apply_decision(
        sel_id: str,
        label: str,
        current_rows: list,
        results_by_id: dict,
        decisions: dict,
    ):
        clean_id = (sel_id or "").strip()
        if not clean_id:
            return (
                decisions,
                _format_decision_log(decisions),
                current_rows,
                current_rows,
                _render_kpi_html(current_rows, decisions),
                _render_claim_inspector_html("", demo_items, results_by_id, decisions),
            )
        updated_decisions = {**decisions, clean_id: label}
        updated_rows = _attach_action_column(current_rows, updated_decisions)
        return (
            updated_decisions,
            _format_decision_log(updated_decisions),
            updated_rows,
            updated_rows,
            _render_kpi_html(updated_rows, updated_decisions),
            _render_claim_inspector_html(clean_id, demo_items, results_by_id, updated_decisions),
        )

    def _on_approve(sel_id: str, current_rows: list, results_by_id: dict, decisions: dict):
        return _apply_decision(sel_id, "✅ APPROVED", current_rows, results_by_id, decisions)

    def _on_block(sel_id: str, current_rows: list, results_by_id: dict, decisions: dict):
        return _apply_decision(sel_id, "🚫 BLOCKED", current_rows, results_by_id, decisions)

    def _run_gate_change(
        role: str,
        actor_id: str,
        site_id: str,
        new_status: str,
        log_entries: list[str],
        results_by_id: dict,
    ):
        if not _MAP_AVAILABLE:
            return log_entries, "Site manager unavailable.", "", ""
        res = apply_status_change(
            role=(role or "").strip(),
            actor_id=(actor_id or "").strip(),
            site_id=(site_id or "").strip(),
            new_status=(new_status or "").strip(),
        )
        actor_desc = f"{role}:{actor_id} -> {site_id}={new_status}"
        updated_log, log_text = _append_perm_log(log_entries, actor_desc, res["message"])
        sites_now = get_live_sites()
        return (
            updated_log,
            log_text,
            _render_site_status_html(sites_now),
            _build_coordinator_threat_map(demo_items, results_by_id),
        )

    def _on_demo_1(log_entries: list[str], results_by_id: dict):
        return _run_gate_change("resident", "resident_user", "shelter_b", "closed", log_entries, results_by_id)

    def _on_demo_2(log_entries: list[str], results_by_id: dict):
        return _run_gate_change("manager", "mgr_c", "shelter_b", "full", log_entries, results_by_id)

    def _on_demo_3(log_entries: list[str], results_by_id: dict):
        return _run_gate_change("manager", "mgr_b", "shelter_b", "full", log_entries, results_by_id)

    def _on_reset_sites(log_entries: list[str], results_by_id: dict):
        if _MAP_AVAILABLE:
            reset_store()
        updated_log, log_text = _append_perm_log(
            log_entries, "SYSTEM", "Sites reset to original state."
        )
        sites_now = get_live_sites() if _MAP_AVAILABLE else []
        return (
            updated_log,
            log_text,
            _render_site_status_html(sites_now),
            _build_coordinator_threat_map(demo_items, results_by_id),
        )

    # Wire Section 1
    scan_btn.click(
        fn=_on_scan_all,
        inputs=[decisions_state],
        outputs=[table, rows_state, results_state, kpi_html, map_html],
    )
    table.select(
        fn=_on_row_select,
        inputs=[rows_state, results_state, decisions_state],
        outputs=[selected_id, inspector_html],
    )
    approve_btn.click(
        fn=_on_approve,
        inputs=[selected_id, rows_state, results_state, decisions_state],
        outputs=[decisions_state, decision_log, table, rows_state, kpi_html, inspector_html],
    )
    block_btn.click(
        fn=_on_block,
        inputs=[selected_id, rows_state, results_state, decisions_state],
        outputs=[decisions_state, decision_log, table, rows_state, kpi_html, inspector_html],
    )

    # Wire Section 2
    gate_outputs = [perm_log_state, perm_log_box, site_status_html, map_html]
    apply_gate_btn.click(
        fn=_run_gate_change,
        inputs=[role_dd, actor_input, site_dd, new_status_dd, perm_log_state, results_state],
        outputs=gate_outputs,
    )
    demo_btn1.click(fn=_on_demo_1, inputs=[perm_log_state, results_state], outputs=gate_outputs)
    demo_btn2.click(fn=_on_demo_2, inputs=[perm_log_state, results_state], outputs=gate_outputs)
    demo_btn3.click(fn=_on_demo_3, inputs=[perm_log_state, results_state], outputs=gate_outputs)
    reset_btn.click(fn=_on_reset_sites, inputs=[perm_log_state, results_state], outputs=gate_outputs)
