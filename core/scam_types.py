"""
Module for labeling types of disaster scams based on simple keyword and signal rules.
These categories are used for labeling only; the final score still comes from the
three-gate pipeline.
"""

from __future__ import annotations
import re

CATEGORIES: dict[str, dict] = {
    "payment": {"label": "Risky payment request", "icon": "💸"},
    "bank_id": {"label": "Bank or identity harvesting", "icon": "🪪"},
    "impersonation": {"label": "Impersonation (agency, charity or insurer)", "icon": "🎭"},
    "fake_charity": {"label": "Fake charity or donation drive", "icon": "🎗️"},
    "contractor": {"label": "Fake contractor or repair deposit", "icon": "🔨"},
    "shelter_redirect": {"label": "Shelter or aid redirect", "icon": "🔀"},
    "link": {"label": "Suspicious link", "icon": "🔗"},
    "callback": {"label": "Unverified callback number", "icon": "📞"},
    "urgency": {"label": "Pressure or urgency tactics", "icon": "⏰"},
}

_PAYMENTS_RE = re.compile(
    r"\b(zelle|venmo|cash\s?app|\$[a-z][a-z0-9_]{2,}|gift\s?cards?|bitcoin|btc|crypto|usdt|wire\s+transfer|western\s+union|moneygram|apple\s?pay|paypal\.me)\b",
    re.IGNORECASE,
)
_BANK_ID_RE = re.compile(
    r"\b(ssn|social\s+security|bank\s+(account|details|info)|routing\s+number|account\s+number|card\s+number|pin\b|password|one[-\s]?time\s+code|otp|verify\s+your\s+identity|date\s+of\s+birth|driver'?s\s+licen[cs]e)",
    re.IGNORECASE,
)
_IMPERSONATION_RE = re.compile(
    r"\b(fema|red\s+cross|salvation\s+army|unicef|irs|national\s+guard|sheriff|police|insurance|adjuster|government|federal|county\s+emergency)\b",
    re.IGNORECASE,
)
_CHARITY_RE = re.compile(
    r"\b(donat\w*|charity|fundrais\w*|relief\s+fund|gofundme|give\s+now|sponsor\s+a\s+family)\b",
    re.IGNORECASE,
)
_CONTRACTOR_RE = re.compile(
    r"\b(roof\w*|debris|tree\s+removal|contractor|repair\w*|tarp\w*|cleanup|clean-up)\b",
    re.IGNORECASE,
)
_UPFRONT_RE = re.compile(
    r"\b(deposit|upfront|up\s+front|advance\s+fee|pay\s+first|booking\s+fee)\b",
    re.IGNORECASE,
)
_SHELTER_RE = re.compile(
    r"\b(shelter|food\s+bank|pantry|distribution|evacuation\s+cent(er|re)|aid\s+station)\b",
    re.IGNORECASE,
)
_REDIRECT_RE = re.compile(
    r"\b(closed|is\s+full|moved|relocated|instead|go\s+to|send\s+(families|people|them|everyone)|new\s+location|redirect\w*)\b",
    re.IGNORECASE,
)
_LINK_RE = re.compile(r"(https?://|www\.|\b[a-z0-9-]+\.(com|org|net|info|xyz|top|click|live|site|online|ly|co|us|io)\b)", re.IGNORECASE)
_PHONE_RE = re.compile(r"\+?1?[\s.-]?\(?\d{3}\)?[\s.-]?\d{3}[\s.-]?\d{4}", re.IGNORECASE)
_URGENCY_RE = re.compile(
    r"\b(urgent\w*|act\s+now|immediately|right\s+now|tonight\s+only|last\s+chance|expires?|within\s+\d+\s+(hours?|minutes?)|before\s+it'?s\s+too\s+late|asap)\b",
    re.IGNORECASE,
)

def classify(
    text: str,
    url: str = "",
    signals: list[str] | None = None,
    score: int | None = None,
) -> list[dict]:
    """
    Classify the given text and return a list of detected scam types.

    Args:
        text: The message text to classify.
        url: Optional URL that was part of the message.
        signals: Optional list of additional signals (keywords) from earlier
            stages of processing.
        score: Optional overall score from the three-gate pipeline.

    Returns:
        A list of dictionaries, each containing:
            - "key": The category key.
            - "label": Human-readable label for the category.
            - "icon": Emoji icon for the category.
            - "reason": Short explanation of why the category was matched.
        The list is ordered according to the CATEGORIES definition.
    """
    sig = " ".join(signals or []).lower()
    t = text or ""
    has_url = bool((url or "").strip())

    matches: dict[str, str] = {}

    if _PAYMENTS_RE.search(t) or "personal/untraceable payment" in sig:
        matches["payment"] = "Asks for payment by an untraceable or personal method"
    if _BANK_ID_RE.search(t) or "bank details" in sig:
        matches["bank_id"] = "Asks for bank, card or identity details"
    if (
        "name used with unverified domain" in sig
        or "impersonation" in sig
        or (_IMPERSONATION_RE.search(t) and score is not None and score <= 60)
    ):
        matches["impersonation"] = "Uses the name of an agency, charity or insurer"
    if _CHARITY_RE.search(t) and (score is None or score <= 60):
        matches["fake_charity"] = "Asks for donations without a verified charity"
    if (_CONTRACTOR_RE.search(t) and _UPFRONT_RE.search(t)) or "deposit for storm repair" in sig:
        matches["contractor"] = "Asks for an upfront fee for repairs or cleanup"
    if _SHELTER_RE.search(t) and _REDIRECT_RE.search(t):
        matches["shelter_redirect"] = "Tells people a shelter or aid site has closed or moved"
    if (
        any(phrase in sig for phrase in ("shortened", "new domain", "unverified domain", "malformed", "lookalike", "raw ip", "punycode", "uncommon domain ending"))
        or (has_url or _LINK_RE.search(re.sub(r"\S+@\S+", " ", t)))
        and score is not None
        and score <= 60
    ):
        matches["link"] = "Contains a link; open links only from official sites"
    if _PHONE_RE.search(t) and ("not on a verified list" in sig or "premium-rate" in sig):
        matches["callback"] = "Asks you to call or text a number from the message"
    if _URGENCY_RE.search(t) or "urgency" in sig:
        matches["urgency"] = "Uses pressure or a deadline"

    return [
        {
            "key": key,
            "label": CATEGORIES[key]["label"],
            "icon": CATEGORIES[key]["icon"],
            "reason": matches[key],
        }
        for key in CATEGORIES
        if key in matches
    ]

NEXT_STEPS: dict[str, str] = {
    "payment": "Do not send money by Zelle, Cash App, gift card, crypto or wire to someone you do not know. If you already paid, call your bank or payment app now.",
    "bank_id": "Never share bank, Social Security or login details from a text or link. If you already did, contact your bank and go to IdentityTheft.gov.",
    "impersonation": "Contact the organisation through its official website, not through the message.",
    "fake_charity": "Give only through the charity's own official website, typed in yourself.",
    "contractor": "Do not pay a large deposit up front. Get a written contract and check the contractor's licence with your state.",
    "shelter_redirect": "Confirm shelter locations on the verified aid map or with local officials before you travel.",
    "link": "Do not open the link. Type the official website address yourself.",
    "callback": "Do not call the number in the message. Look up the official number yourself.",
    "urgency": "Slow down. Real aid programmes do not make you act within minutes.",
}

REPORT_LINKS: list[tuple[str, str]] = [
    ("Report it to the FTC", "https://reportfraud.ftc.gov/"),
    ("Report disaster fraud (US Dept. of Justice)", "https://www.justice.gov/disaster-fraud"),
]

def next_steps(scam_types: list[dict]) -> list[str]:
    """Return the next-step advice for each found scam type, in order, without duplicates."""
    output = []
    for item in scam_types:
        key = item.get("key")
        if key in NEXT_STEPS and NEXT_STEPS[key] not in output:
            output.append(NEXT_STEPS[key])
    return output
