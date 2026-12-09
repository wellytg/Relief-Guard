from __future__ import annotations
import json, re
from pathlib import Path

_DATA = Path(__file__).resolve().parent.parent / "data" / "advisory.json"

SAFETY_LINE = "If life is in danger, call 911. Check the official sources below."
_URL_RE = re.compile(r"(?:https?://)?(?:www\.)?((?:[a-z0-9-]+\.)+[a-z]{2,})(?:/[^\s)]*)?", re.IGNORECASE)
_PHONE_RE = re.compile(r"\+?1?[\s.-]?\(?\d{3}\)?[\s.-]?\d{3}[\s.-]?\d{4}")

def load_advisory() -> dict:
    """Read _DATA (utf-8) and return the dict; on error return {"source_note": "", "general_links": [], "hazards": {}}."""
    try:
        with _DATA.open("r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {"source_note": "", "general_links": [], "hazards": {}}

def hazard_choices() -> list[tuple[str, str]]:
    """Return [(label, key), ...] for each hazard in load_advisory()["hazards"], in file order."""
    return [(h["label"], key) for key, h in load_advisory()["hazards"].items()]

def filter_answer(text: str) -> str:
    """Remove links to untrusted sites and any phone number other than 911/211."""
    import re
    from core.link_check import trusted_domains

    trusted = trusted_domains()

    def _url(m):
        host = m.group(1).lower()
        reg = ".".join(host.split(".")[-2:])
        return m.group(0) if (reg in trusted or host in trusted or host.endswith(".gov")) else "[link removed]"

    out = _URL_RE.sub(_url, text or "")

    def _phone(m):
        return (m.group(0)[: len(m.group(0)) - len(m.group(0).lstrip())]) + "[number removed]"

    out = _PHONE_RE.sub(_phone, out)
    out = re.sub(r"\s*<[A-Z_]+>", "", out)
    out = re.sub(r" {2,}", " ", out)

    return out.strip()

def build_prompt(hazard_key: str, question: str) -> str:
    """Build the Granite prompt for one hazard and an anonymised question."""
    h = load_advisory()["hazards"].get(hazard_key) or {}
    label = h.get("label", "Disaster")
    now_steps = h.get("now", [])
    after_steps = h.get("after", [])
    prompt = (
        "You are a calm disaster-safety assistant for ReliefGuard. "
        f"The hazard is **{label}**.\n"
        "Now:\n"
        + "\n".join(f"- {step}" for step in now_steps)
        + "\nAfter:\n"
        + "\n".join(f"- {step}" for step in after_steps)
        + "\n\nUser question:\n"
        + question
        + "\n\nAnswer in at most 5 short plain sentences for someone who may be scared or new to the country. "
        "Speak to the person as you. Use only the steps above. Do not invent phone numbers, websites or organisations. "
        "Placeholders like <PERSON> or <LOCATION> replaced private details: never repeat them. "
        "If the question asks about money, donations or personal details, warn about scams. "
        "Reply ONLY as JSON {\"answer\": \"...\"}."
    )
    return prompt

def ask(hazard_key: str, question: str) -> dict:
    """Return {"ai_answer": str | None, "error": str | None}. Never raises."""
    question = (question or "").strip()[:500]
    if not question:
        return {"ai_answer": None, "error": None}
    try:
        from core.gate1_extractor import strip_pii
        from core import gate2_model
        clean = strip_pii(question)
        prompt = build_prompt(hazard_key, clean)
        raw = gate2_model._call_watsonx(prompt) if gate2_model._get_backend() == "watsonx" else gate2_model._call_ollama(prompt)
        m = re.search(r"\{.*\}", raw, re.DOTALL)
        answer = str(json.loads(m.group(0) if m else raw).get("answer") or "").strip()
        if not answer:
            return {"ai_answer": None, "error": "empty answer"}
        return {"ai_answer": filter_answer(answer) + " " + SAFETY_LINE, "error": None}
    except Exception:
        return {"ai_answer": None, "error": "internal_error"}

def render_advisory_html(hazard_key: str, ai_answer: str | None = None, error: str | None = None) -> str:
    """Return the advisory card HTML: optional AI answer, fixed official steps, official links."""
    import html as _html
    data = load_advisory(); h = data["hazards"].get(hazard_key)
    if h is None: return '<div class="rg-advisory"><p>Choose a type of disaster to see what to do.</p></div>'
    parts = ['<div class="rg-advisory">']
    if ai_answer: parts.append('<div class="rg-adv-ai"><div class="rg-adv-tag">AI answer (IBM Granite) · check against the official steps below</div><p>' + _html.escape(ai_answer) + '</p></div>')
    elif error: parts.append('<div class="rg-adv-note">The AI assistant is not available right now, so here are the official steps.</div>')
    parts.append('<div class="rg-adv-tag">Official guidance · ' + _html.escape(h["label"]) + '</div>')
    parts.append('<h4>Right now</h4><ol>' + ''.join('<li>'+_html.escape(s)+'</li>' for s in h["now"]) + '</ol>')
    parts.append('<h4>After</h4><ul>' + ''.join('<li>'+_html.escape(s)+'</li>' for s in h["after"]) + '</ul>')
    parts.append('<p class="rg-adv-src">Source: <a href="'+_html.escape(h.get("source", "https://www.ready.gov/"))+'" target="_blank" rel="noopener">Ready.gov</a> · ' + _html.escape(data.get("source_note","")) + '</p>')
    parts.append('<h4>Official help</h4><ul class="rg-adv-links">' + ''.join('<li><a href="'+_html.escape(link["url"])+'" target="_blank" rel="noopener">'+_html.escape(link["label"])+'</a></li>' for link in data.get("general_links", [])) + '</ul>')
    parts.append('<p class="rg-adv-911"><strong>If life is in danger, call 911.</strong></p></div>')
    return "".join(parts)
