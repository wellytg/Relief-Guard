"""
Module: core/runtime_status.py
Purpose: Report the active PII model and Granite backend for visibility in logs and UI.
"""

import os
import urllib.request

from core import gate1_extractor, gate2_model


def pii_model_label() -> str:
    """
    Determine the label for the active PII model.

    Returns:
        str: The label for the PII model, or a fallback if unavailable.
    """
    try:
        a = gate1_extractor._analyzer
        if a is None:
            return "regex fallback"
        name = a.nlp_engine.nlp["en"].meta.get("name", "")
    except Exception:
        return "unknown"

    if name == "core_web_lg":
        return "large model"
    if name == "core_web_sm":
        return "small model"
    return name


def granite_label() -> str:
    """
    Determine the label for the active Granite backend.

    Returns:
        str: The label for the Granite backend, or a fallback if unavailable.
    """
    backend = gate2_model._get_backend()
    if backend == "watsonx":
        if os.environ.get("WATSONX_API_KEY") and os.environ.get("WATSONX_PROJECT_ID"):
            return "watsonx"
        return "unavailable (watsonx credentials not set)"
    if backend == "ollama":
        try:
            urllib.request.urlopen("http://127.0.0.1:11434/api/tags", timeout=1)
            return "Ollama (local)"
        except Exception:
            return "unavailable (Ollama not running)"
    return f"unavailable (unknown backend {backend})"


def status_line() -> str:
    """
    Generate a status line showing the PII model and Granite backend labels.

    Returns:
        str: The status line.
    """
    return f"PII: {pii_model_label()} | Granite: {granite_label()}"


def log_status() -> str:
    """
    Log the status line and return it.

    Returns:
        str: The logged status line.
    """
    line = status_line()
    print(f"[ReliefGuard] {line}", flush=True)
    return line
