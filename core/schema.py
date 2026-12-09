from typing import TypedDict, List, Optional
from typing_extensions import NotRequired


class RawInput(TypedDict):
    id: str           # demo item ID or "live_<hash>"
    text: str         # raw user-submitted text (may contain PII)
    url: Optional[str]
    user_lat: NotRequired[Optional[float]]
    user_lon: NotRequired[Optional[float]]
    user_zip: NotRequired[Optional[str]]
    live_lookup: NotRequired[bool]


class SignalBundle(TypedDict):
    id: str
    clean_text: str           # PII-stripped
    domain_age_days: Optional[int]
    redirects_to: Optional[str]
    org_name: Optional[str]
    org_verified: bool
    phone_present: bool
    qr_destination: Optional[str]
    gate1_error: bool
    red_flags: List[str]      # (code) labels; any entry caps score at 30
    extracted_url: NotRequired[Optional[str]]
    url_hostname: NotRequired[Optional[str]]
    checks: NotRequired[List[dict]]          # [{"name", "status", "detail"}]
    location_hint: NotRequired[Optional[str]]
    live_lookup_note: NotRequired[Optional[str]]


class ConfidenceVector(TypedDict):
    id: str
    urgency_pressure: float       # 0.0–1.0
    impersonation: float
    geo_implausible: float
    template_match: float
    gate2_error: bool
    from_cache: bool
    explanation: NotRequired[str]


class TrustResult(TypedDict):
    id: str
    score: int                    # 0–100, higher = more trustworthy
    hard_floored: bool            # True if any hard block was applied
    signals: List[str]            # human-readable signal descriptions
    recommendation: str           # plain-English action for the user
    audit_ref: str                # log reference (no PII)
    unverified: bool              # True if any gate errored (fail-closed)
    checks: NotRequired[List[dict]]
    explanation: NotRequired[str]
    score_breakdown: NotRequired[dict]
    live_lookup_note: NotRequired[Optional[str]]
    location_context: NotRequired[Optional[dict]]
