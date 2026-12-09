"""fix/small-image: Presidio uses the small spaCy model and never downloads one at runtime."""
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


def test_dockerfile_uses_small_model_and_no_pytest_in_runtime():
    docker = (ROOT / "Dockerfile").read_text(encoding="utf-8")
    assert "en_core_web_sm" in docker and "en_core_web_lg" not in docker
    reqs = (ROOT / "requirements.txt").read_text(encoding="utf-8")
    assert "pytest" not in reqs
    ignore = (ROOT / ".dockerignore").read_text(encoding="utf-8").split()
    assert "tests" in ignore and "docs" in ignore
