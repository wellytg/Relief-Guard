"""PR #17: startup status line shows the active PII model and Granite backend."""
import core.gate1_extractor as g1
from core import gate2_model, runtime_status as rs


class _FakeNlp:
    def __init__(self, name):
        self.meta = {"name": name}


class _FakeAnalyzer:
    def __init__(self, name):
        self.nlp_engine = type("E", (), {"nlp": {"en": _FakeNlp(name)}})()


def test_pii_labels(monkeypatch):
    monkeypatch.setattr(g1, "_analyzer", _FakeAnalyzer("core_web_lg"))
    assert rs.pii_model_label() == "large model"
    monkeypatch.setattr(g1, "_analyzer", _FakeAnalyzer("core_web_sm"))
    assert rs.pii_model_label() == "small model"
    monkeypatch.setattr(g1, "_analyzer", None)
    assert rs.pii_model_label() == "regex fallback"


def test_watsonx_label_never_shows_credentials(monkeypatch):
    monkeypatch.setattr(gate2_model, "_get_backend", lambda: "watsonx")
    monkeypatch.setenv("WATSONX_API_KEY", "SECRET-KEY-123")
    monkeypatch.setenv("WATSONX_PROJECT_ID", "proj-456")
    assert rs.granite_label() == "watsonx"
    line = rs.status_line()
    assert "SECRET-KEY-123" not in line and "proj-456" not in line
    monkeypatch.delenv("WATSONX_API_KEY")
    assert rs.granite_label().startswith("unavailable")


def test_ollama_down_is_unavailable(monkeypatch):
    import urllib.request

    monkeypatch.setattr(gate2_model, "_get_backend", lambda: "ollama")
    def _boom(*a, **k):
        raise OSError("down")
    monkeypatch.setattr(urllib.request, "urlopen", _boom)
    assert rs.granite_label() == "unavailable (Ollama not running)"


def test_status_line_format_and_log(monkeypatch, capsys):
    monkeypatch.setattr(rs, "pii_model_label", lambda: "large model")
    monkeypatch.setattr(rs, "granite_label", lambda: "watsonx")
    assert rs.log_status() == "PII: large model | Granite: watsonx"
    assert "[ReliefGuard] PII: large model | Granite: watsonx" in capsys.readouterr().out


def test_footer_shows_status():
    import ui.app as app_mod
    assert hasattr(app_mod, "_status") and app_mod._status.startswith("PII: ")
