# ui/app.py — Track D: Map-First 2-Tab Carbon UI
import os
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).parent.parent))

import gradio as gr
from ui import coordinator_view, resident_view, suggest_view

_CSS = (pathlib.Path(__file__).parent / "theme.css").read_text(encoding="utf-8")

_CARBON_THEME = gr.themes.Base(
    primary_hue="blue",
    secondary_hue="slate",
    neutral_hue="zinc",
).set(
    body_background_fill="#161616",
    body_background_fill_dark="#161616",
    body_text_color="#F4F4F4",
    body_text_color_dark="#F4F4F4",
    body_text_color_subdued="#a8a8a8",
    body_text_color_subdued_dark="#a8a8a8",
    background_fill_primary="#262626",
    background_fill_primary_dark="#262626",
    background_fill_secondary="#1c1c1c",
    background_fill_secondary_dark="#1c1c1c",
    block_background_fill="#262626",
    block_background_fill_dark="#262626",
    block_border_color="#3d3d3d",
    block_border_color_dark="#3d3d3d",
    block_label_background_fill="#262626",
    block_label_background_fill_dark="#262626",
    block_label_text_color="#c6c6c6",
    block_label_text_color_dark="#c6c6c6",
    block_title_text_color="#F4F4F4",
    block_title_text_color_dark="#F4F4F4",
    border_color_primary="#3d3d3d",
    border_color_primary_dark="#3d3d3d",
    input_background_fill="#1c1c1c",
    input_background_fill_dark="#1c1c1c",
    input_border_color="#3d3d3d",
    input_border_color_dark="#3d3d3d",
    input_border_color_focus="#78a9ff",
    input_border_color_focus_dark="#78a9ff",
    input_placeholder_color="#8d8d8d",
    input_placeholder_color_dark="#8d8d8d",
    table_even_background_fill="#202020",
    table_even_background_fill_dark="#202020",
    table_odd_background_fill="#262626",
    table_odd_background_fill_dark="#262626",
    table_border_color="#3d3d3d",
    table_border_color_dark="#3d3d3d",
    button_primary_background_fill="#0f62fe",
    button_primary_background_fill_dark="#0f62fe",
    button_primary_background_fill_hover="#0353e9",
    button_primary_background_fill_hover_dark="#0353e9",
    button_primary_text_color="#ffffff",
    button_primary_text_color_dark="#ffffff",
    button_secondary_background_fill="#393939",
    button_secondary_background_fill_dark="#393939",
    button_secondary_border_color="#525252",
    button_secondary_border_color_dark="#525252",
    button_secondary_text_color="#F4F4F4",
    button_secondary_text_color_dark="#F4F4F4",
    button_cancel_background_fill="#2d0709",
    button_cancel_background_fill_dark="#2d0709",
    button_cancel_border_color="#da1e28",
    button_cancel_border_color_dark="#da1e28",
    button_cancel_text_color="#ffb3b8",
    button_cancel_text_color_dark="#ffb3b8",
)

with gr.Blocks(title="ReliefGuard", fill_width=True) as app:
    gr.HTML(f"<style>{_CSS}</style>")
    gr.HTML(
        '<div class="rg-header">'
        "<div>"
        '<div class="rg-header-title">🛡️ ReliefGuard — Verified Aid Map &amp; Scam Threat Intelligence</div>'
        '<div class="rg-header-sub">'
        "Live shelter &amp; food verification, NWS flood advisories, and multi-gate donation scam inspection"
        "</div>"
        "</div>"
        '<span class="rg-chip rg-chip-blue">IBM Carbon Threat Intel UI</span>'
        "</div>"
    )

    with gr.Tabs():
        with gr.TabItem("🗺️ Aid Map & Scam Scanner"):
            resident_view.build()
            suggest_view.build_submit_form()
        with gr.TabItem("🛡️ Threat Feed & Shelter Gate"):
            coordinator_view.build()
            suggest_view.build_moderation_queue()

    gr.HTML(
        '<div class="rg-footer">'
        "Demo messages are simulated. Real organisations appear only as verified examples."
        "</div>"
    )

if __name__ == "__main__":
    server_name = os.environ.get("GRADIO_SERVER_NAME", "127.0.0.1")
    server_port = int(os.environ.get("PORT") or os.environ.get("GRADIO_SERVER_PORT", "7860"))
    app.launch(
        server_name=server_name,
        server_port=server_port,
        theme=_CARBON_THEME,
        css=_CSS,
    )
