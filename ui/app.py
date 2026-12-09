# ui/app.py — M4: three tabs
import pathlib
import gradio as gr
from ui import resident_view, coordinator_view, site_updates_view

_CSS = (pathlib.Path(__file__).parent / "theme.css").read_text(encoding="utf-8")

with gr.Blocks(title="ReliefGuard") as app:
    gr.HTML(f"<style>{_CSS}</style>")
    gr.Markdown("# 🛡️ ReliefGuard — Verified Aid Map for Flood Relief")
    with gr.Tabs():
        with gr.TabItem("Resident Scanner"):
            resident_view.build()
        with gr.TabItem("Coordinator Inbox"):
            coordinator_view.build()
        with gr.TabItem("Site updates"):
            site_updates_view.build()

if __name__ == "__main__":
    app.launch(theme=gr.themes.Default())
