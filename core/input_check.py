from __future__ import annotations
import re
import unicodedata

RELIEF_TERMS = (
    "donat",
    "relief",
    "shelter",
    "food",
    "water",
    "help",
    "aid",
    "flood",
    "hurricane",
    "tornado",
    "storm",
    "disaster",
    "emergency",
    "evacuat",
    "fema",
    "red cross",
    "charity",
    "fund",
    "money",
    "pay",
    "cash",
    "zelle",
    "venmo",
    "cashapp",
    "cash app",
    "paypal",
    "gift card",
    "bitcoin",
    "crypto",
    "wire",
    "bank",
    "send",
    "victim",
    "famil",
    "volunteer",
    "supplies",
    "insurance",
    "claim",
    "contractor",
    "repair",
    "roof",
    "deposit",
    "grant",
    "rescue",
    "pantry",
    "meal",
    "church",
    "rebuild",
    "damage",
    "power",
    "generator",
)

MAX_CHARS = 3000
MIN_WORDS = 4


def normalize_text(text: str) -> str:
    """Normalize text for input checking."""
    text = unicodedata.normalize("NFKC", text)
    text = re.sub(r"[‘’]", "'", text)
    text = re.sub(r"[“”]", '"', text)
    text = re.sub(r"\u00A0", " ", text)
    text = re.sub(r"[\u200B\u200C\u200D\u2060\uFEFF]", "", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def check_input(text: str, url: str = "") -> dict:
    """Basic validation of user input for ReliefGuard."""
    text = normalize_text(text)

    if not text and not url:
        return {"ok": False, "reason": "Paste a message or link to check.", "text": text}

    if len(text) > MAX_CHARS:
        return {
            "ok": False,
            "reason": "That is too long to check. Paste one message (up to 3,000 characters).",
            "text": text,
        }

    if url or re.search(r"https?://|www\.|\b[a-z0-9-]+\.(com|org|net|gov|info|co|us|io|ly)\b", text, re.I):
        return {"ok": True, "reason": "", "text": text}

    words = re.findall(r"[A-Za-z]{2,}", text)
    if len(words) < MIN_WORDS:
        return {
            "ok": False,
            "reason": "Too short to assess. Paste the whole message, not just a few words.",
            "text": text,
        }

    vowel_words = sum(1 for w in words if re.search(r"[aeiouy]", w, re.I))
    gibberish = sum(
        1 for w in words if re.search(r"[aeiouy]", w, re.I) and not re.search(r"[bcdfghjklmnpqrstvwxyz]{5,}", w, re.I)
    )
    if gibberish / len(words) < 0.6:
        return {
            "ok": False,
            "reason": "This looks like random text, so nothing was scored.",
            "text": text,
        }

    lower_text = text.lower()
    if (
        not any(term in lower_text for term in RELIEF_TERMS)
        and not re.search(r"\+?1?[\s.-]?\(?\d{3}\)?[\s.-]?\d{3}[\s.-]?\d{4}", lower_text)
        and not re.search(r"\$\s?\d", lower_text)
    ):
        return {
            "ok": False,
            "reason": "ReliefGuard checks disaster relief, donation, shelter and aid messages. This doesn't look like one, so nothing was scored.",
            "text": text,
        }

    return {"ok": True, "reason": "", "text": text}
