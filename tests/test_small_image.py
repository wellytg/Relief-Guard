"""PR #17: spaCy model order (env > lg > sm > regex), never downloads; image build files."""
import pathlib

import core.gate1_extractor as g1

ROOT = pathlib.Path(__file__).resolve().parent.parent


def test_missing_model_returns_none_without_download(monkeypatch):
    import spacy

    monkeypatch.setattr(spacy.util, "is_package", lambda name: False)
    monkeypatch.setattr(spacy.cli, "download", lambda *a, **k: (_ for _ in ()).throw(AssertionError("download called")))
    assert g1._build_pii_analyzer() is None


def test_regex_fallback_still_strips_pii(monkeypatch):
    monkeypatch.setattr(g1, "_analyzer", None)
    out = g1.strip_pii("call 239-555-0101 or mail a@b.com")
    assert "239-555-0101" not in out and "a@b.com" not in out


def test_dockerfile_has_both_models_and_dev_tools():
    docker = (ROOT / "Dockerfile").read_text(encoding="utf-8")
    assert "spacy download en_core_web_lg" in docker and "spacy download en_core_web_sm" in docker
    assert "RG_SPACY_MODEL=en_core_web_lg" in docker
    assert "requirements-dev.txt" in docker
    assert "pytest" not in (ROOT / "requirements.txt").read_text(encoding="utf-8")
    assert "pytest" in (ROOT / "requirements-dev.txt").read_text(encoding="utf-8")
    ignore = (ROOT / ".dockerignore").read_text(encoding="utf-8").split()
    assert "tests" not in ignore and "docs" not in ignore


def _chosen_model(monkeypatch, installed, env=None):
    """Run _build_pii_analyzer with fake installed models; return the model name it picked (or None)."""
    import spacy
    import presidio_analyzer
    import presidio_analyzer.nlp_engine as ne

    picked = {}

    class FakeProvider:
        def __init__(self, nlp_configuration):
            picked["model"] = nlp_configuration["models"][0]["model_name"]

        def create_engine(self):
            return object()

    monkeypatch.setattr(spacy.util, "is_package", lambda name: name in installed)
    monkeypatch.setattr(ne, "NlpEngineProvider", FakeProvider)
    monkeypatch.setattr(presidio_analyzer, "AnalyzerEngine", lambda **kw: "engine")
    if env is None:
        monkeypatch.delenv("RG_SPACY_MODEL", raising=False)
    else:
        monkeypatch.setenv("RG_SPACY_MODEL", env)
    result = g1._build_pii_analyzer()
    return picked.get("model") if result is not None else None


def test_prefers_lg_when_installed_and_unset(monkeypatch):
    assert _chosen_model(monkeypatch, {"en_core_web_lg", "en_core_web_sm"}) == "en_core_web_lg"


def test_falls_back_to_sm_without_lg(monkeypatch):
    assert _chosen_model(monkeypatch, {"en_core_web_sm"}) == "en_core_web_sm"


def test_env_override_wins(monkeypatch):
    assert _chosen_model(monkeypatch, {"en_core_web_lg", "en_core_web_sm"}, env="en_core_web_sm") == "en_core_web_sm"


def test_env_model_missing_falls_through_to_lg(monkeypatch):
    assert _chosen_model(monkeypatch, {"en_core_web_lg"}, env="en_core_web_md") == "en_core_web_lg"


def test_env_model_missing_falls_through_to_sm(monkeypatch):
    assert _chosen_model(monkeypatch, {"en_core_web_sm"}, env="en_core_web_lg") == "en_core_web_sm"


def test_no_model_installed_gives_regex_fallback(monkeypatch):
    assert _chosen_model(monkeypatch, set()) is None
