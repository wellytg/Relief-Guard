# ui/app.py — Track D, Wave 1 + D10 Carbon dark theme
import pathlib
import gradio as gr
from ui import resident_view, coordinator_view

_CSS = (pathlib.Path(__file__).parent / "theme.css").read_text(encoding="utf-8")

with gr.Blocks(title="ReliefGuard") as app:
    gr.HTML(f"<style>{_CSS}</style>")
    gr.Markdown("# 🛡️ ReliefGuard — Post-Disaster Relief Verifier")
    with gr.Tabs():
        with gr.TabItem("Resident Scanner"):
            resident_view.build()
        with gr.TabItem("Coordinator Inbox"):
            coordinator_view.build()

if __name__ == "__main__":
    app.launch(theme=gr.themes.Default())
