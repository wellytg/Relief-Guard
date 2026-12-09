from __future__ import annotations
import html
import gradio as gr
from ui.suggestions import submit_suggestion, list_suggestions, approve_suggestion, block_suggestion


def build_submit_form() -> None:
    with gr.Accordion("➕ Know an aid site or pop-up centre? Suggest it here (a coordinator checks it before it goes on the map)", elem_classes=["rg-suggest"], open=False):
        gr.Markdown(
            "**Anyone can suggest a site.** "
            "Suggestions stay pending until a coordinator approves them. "
            "They never change a verified site. Your contact is only shown to coordinators."
        )
        name = gr.Textbox(label="Site name")
        site_type = gr.Dropdown(
            choices=["shelter", "food", "water", "other"],
            value="food",
            label="Type",
        )
        location = gr.Textbox(label="ZIP or address")
        offer = gr.Textbox(label="What is offered or needed")
        capacity = gr.Number(label="Capacity or quantity (if known)", value=0, precision=0)
        contact = gr.Textbox(label="Contact for verification (coordinators only)")
        minutes = gr.Number(label="Checked in how many minutes ago", value=0, precision=0)
        submit_btn = gr.Button("Submit suggestion", variant="primary")
        out_html = gr.HTML()

    def _on_submit(name, site_type, location, offer, capacity, contact, minutes):
        if not name.strip() or not location.strip():
            return '<div class="rg-banner rg-banner-warn">Please give a site name and a ZIP or address.</div>'
        result = submit_suggestion(
            name.strip(),
            site_type,
            location.strip(),
            offer.strip(),
            int(capacity or 0),
            contact.strip(),
            int(minutes or 0),
        )
        return '<div class="rg-banner rg-banner-green">Received as <b>{}</b>: pending coordinator review. It is not on the map yet.</div>'.format(
            html.escape(result["id"])
        )

    submit_btn.click(fn=_on_submit, inputs=[name, site_type, location, offer, capacity, contact, minutes], outputs=[out_html])


def _queue_html() -> str:
    suggestions = list_suggestions()
    if not suggestions:
        return '<div class="rg-card">No contributor suggestions yet.</div>'

    rows = []
    for sug in suggestions:
        flag_cell = ""
        if sug["hijack_flag"]:
            flag_cell = '<span style="color:#fa4d56;font-weight:700">⚠️ {}</span>'.format(html.escape(sug["hijack_reason"]))
        elif sug["hijack_reason"]:
            flag_cell = html.escape(sug["hijack_reason"])
        else:
            flag_cell = "—"

        rows.append(
            "<tr>"
            f"<td>{html.escape(sug['id'])}</td>"
            f"<td>{html.escape(sug['name'])}</td>"
            f"<td>{html.escape(sug['type'])}</td>"
            f"<td>{html.escape(sug['location'])}</td>"
            f"<td>{html.escape(sug['offer'])}</td>"
            f"<td>{html.escape(sug['contact'])}</td>"
            f"<td>{html.escape(str(sug['checkin_minutes_ago']))}</td>"
            f"<td>{html.escape(sug['status'])}</td>"
            f"<td>{flag_cell}</td>"
            "</tr>"
        )

    table = (
        "<table class=\"rg-check-table\">"
        "<thead><tr><th>ID</th><th>Name</th><th>Type</th><th>Location</th><th>Offer</th><th>Contact</th>"
        "<th>Check-in (min)</th><th>Status</th><th>Flag</th></tr></thead>"
        "<tbody>"
        + "".join(rows)
        + "</tbody></table>"
    )
    return table


def build_moderation_queue() -> None:
    gr.Markdown(
        "### 📝 Contributor Suggestions — Moderation Queue\n"
        "Pending suggestions are not on the public map. Approving publishes a new site with its check-in time. "
        "Suggestions that match a verified site are flagged and cannot overwrite it."
    )
    queue = gr.HTML(value=_queue_html())
    sug_id = gr.Textbox(label="Suggestion ID (e.g. sug_1)")
    refresh_btn = gr.Button("🔄 Refresh")
    approve_btn = gr.Button("✅ Approve", variant="secondary")
    block_btn = gr.Button("🚫 Block", variant="stop")
    result = gr.HTML()

    def _refresh():
        return _queue_html(), ""

    def _approve(id_):
        res = approve_suggestion((id_ or "").strip())
        banner = '<div class="rg-banner rg-banner-green">' + html.escape(res.get("message", "")) + "</div>" if res.get("allowed") else '<div class="rg-banner rg-banner-red">' + html.escape(res.get("message", "")) + "</div>"
        return _queue_html(), banner

    def _block(id_):
        res = block_suggestion((id_ or "").strip())
        banner = '<div class="rg-banner rg-banner-green">' + html.escape(res.get("message", "")) + "</div>" if res.get("allowed") else '<div class="rg-banner rg-banner-red">' + html.escape(res.get("message", "")) + "</div>"
        return _queue_html(), banner

    refresh_btn.click(fn=_refresh, outputs=[queue, result])
    approve_btn.click(fn=_approve, inputs=[sug_id], outputs=[queue, result])
    block_btn.click(fn=_block, inputs=[sug_id], outputs=[queue, result])
