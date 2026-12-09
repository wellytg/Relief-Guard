# ReliefGuard — Build Plan (2-Day Sprint)

> Reference document for all agents. Read this before starting any task.
> Deadline: Thursday Dec 10, 5:00 PM ET.

---

## What We Are Building

ReliefGuard is a three-gate trust verification pipeline for post-disaster relief content.
It detects scams (fake donation drives, impersonated NGOs, fraudulent aid requests) and
surfaces legitimate small relief operators — protecting both residents and coordinators.

Two interfaces share one engine:
- **Resident Scanner** — paste any suspicious message/URL → get a trust score + breakdown + action
- **Coordinator Inbox** — batch view of aid requests → flagged queue with human-approval gate

---

## Technology Stack

| Layer | Technology | Why |
|---|---|---|
| Language | Python 3.11 | consistency with Context Forge prior work |
| AI / LLM | IBM Granite via watsonx.ai (ibm-watsonx-ai SDK) | primary AI requirement |
| Gate 2 cache | JSON file (data/cache/gate2_cache.json) | zero runtime token cost during demo |
| UI | Gradio 4.x | fastest single-file demo UI |
| PII stripping | presidio-anonymizer (Microsoft, open-source) | regex + NER, no external calls |
| URL analysis | requests + whois + tldextract | domain age, redirect chains |
| Testing | pytest | matches Context Forge prior work |
| Env secrets | python-dotenv | WATSONX_API_KEY, WATSONX_PROJECT_ID |
| Data fixtures | JSON (hand-authored from public scam advisories) | reproducible, no fabrication |

### requirements.txt (target)
```
gradio>=4.0
ibm-watsonx-ai>=0.2
presidio-anonymizer>=2.2
presidio-analyzer>=2.2
requests>=2.31
python-whois>=0.8
tldextract>=5.1
python-dotenv>=1.0
pytest>=7.4
```

---

## Repository Structure

```
reliefguard/
├── PLAN.md                        ← this file
├── README.md
├── requirements.txt
├── .env.example
├── core/
│   ├── schema.py                  ← shared TypedDicts (all gates import this)
│   ├── gate1_extractor.py         ← PII strip + structural signal extraction
│   ├── gate2_model.py             ← Granite prompt chain + cache loader
│   ├── gate3_scorer.py            ← weighted scoring + policy + audit log
│   └── pipeline.py                ← orchestrates Gate1 → Gate2 → Gate3
├── data/
│   ├── demo_inputs.json           ← 10 hardcoded demo items (scam + legit + coordinator)
│   ├── verified_orgs.json         ← registered legitimate relief orgs
│   ├── scam_patterns.json         ← signal pattern library from public advisories
│   └── cache/
│       └── gate2_cache.json       ← pre-scored Granite outputs (written once, read always)
├── ui/
│   ├── app.py                     ← Gradio app entry point
│   ├── resident_view.py           ← tab: paste input → score card
│   └── coordinator_view.py        ← tab: batch inbox → flagged queue
└── tests/
    ├── test_gate1.py
    ├── test_gate2.py
    └── test_gate3.py
```

---

## Shared Schema (core/schema.py) — define before any gate is built

```python
from typing import TypedDict, List, Optional

class RawInput(TypedDict):
    id: str           # demo item ID or "live"
    text: str         # raw user-submitted text (may contain PII)
    url: Optional[str]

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

class ConfidenceVector(TypedDict):
    id: str
    urgency_pressure: float       # 0.0–1.0
    impersonation: float
    geo_implausible: float
    template_match: float
    gate2_error: bool
    from_cache: bool

class TrustResult(TypedDict):
    id: str
    score: int                    # 0–100, higher = more trustworthy
    hard_floored: bool            # True if any hard block was applied
    signals: List[str]            # human-readable signal descriptions
    recommendation: str           # plain-English action for the user
    audit_ref: str                # log reference (no PII)
    unverified: bool              # True if any gate errored (fail-closed)
```

---

## Three-Gate Pipeline

```
INPUT (RawInput)
    │
    ▼
[Gate 1 — gate1_extractor.py]  — code only, no AI
  strip PII → check domain age → trace URL redirects
  → lookup org name in verified_orgs.json
  → extract phone / QR destination
  → output: SignalBundle  (gate1_error=True → pipeline returns UNVERIFIED)

    │
    ▼
[Gate 2 — gate2_model.py]  — Granite (cached for demo data)
  check cache first by input id
  if cache hit → load ConfidenceVector from gate2_cache.json
  if cache miss → call Granite, write result to cache
  → output: ConfidenceVector  (gate2_error=True → pipeline returns UNVERIFIED)

    │
    ▼
[Gate 3 — gate3_scorer.py]  — code only, no AI
  weighted score = (1 - urgency_pressure)*20 + (1 - impersonation)*25
                 + (1 - geo_implausible)*15 + (1 - template_match)*20
                 + org_verified*20
  hard floor: if any single signal > 0.85 → score capped at max 30
  write audit log entry (id, score, signals — no PII)
  → output: TrustResult
```

**Fail-closed rule:** any gate returning an error → TrustResult with `unverified=True`, score=0, recommendation="Could not verify — treat with caution."

---

## 2-Day Sprint — Parallel Task Breakdown

### WAVE 0 — Must complete first (sequential, ~1 hour total, one person)
These produce the shared foundations every other task depends on.

| ID | Task | Output | Est. |
|---|---|---|---|
| W0-1 | Scaffold repo, requirements.txt, .env.example | Directory structure exists | 15 min |
| W0-2 | Write core/schema.py (TypedDicts above) | schema.py | 15 min |
| W0-3 | Author data/demo_inputs.json (10 items: 4 scam, 3 legit, 3 coordinator-batch) | demo_inputs.json | 20 min |
| W0-4 | Author data/verified_orgs.json + data/scam_patterns.json | two JSON files | 15 min |

> **W0-3 guidance:** Use documented scam patterns from Hurricane Ian (2022), Valencia floods (2024),
> FEMA post-disaster fraud advisories. Paraphrase — do not reproduce verbatim.
> Each item needs: id, text, url (optional), expected_score_range, expected_signals[].

---

### WAVE 1 — Parallel tracks (start all simultaneously after Wave 0)

**⚠ Dependency: all Wave 1 tasks require Wave 0 complete.**

#### Track A — Gate 1 (gate1_extractor.py + test_gate1.py)
No AI. No external API calls needed beyond whois/requests.

| ID | Task | Depends on |
|---|---|---|
| A1 | Implement PII stripper using presidio-anonymizer | W0-2 |
| A2 | Implement domain age check (python-whois) + URL redirect tracer (requests) | W0-2 |
| A3 | Implement org name lookup against verified_orgs.json | W0-2, W0-4 |
| A4 | Assemble gate1_extractor.py: RawInput → SignalBundle, gate1_error on exception | A1, A2, A3 |
| A5 | Write tests/test_gate1.py against demo_inputs.json fixture | A4, W0-3 |

#### Track B — Gate 2 (gate2_model.py + cache + test_gate2.py)
This is the only track that touches Granite. Run all Granite calls here and write to cache.

| ID | Task | Depends on |
|---|---|---|
| B1 | Write Granite prompt template (SignalBundle → ConfidenceVector) | W0-2 |
| B2 | Implement cache loader: check gate2_cache.json by id, return hit or None | W0-2 |
| B3 | Run Granite against all 10 demo_inputs via SignalBundle, write gate2_cache.json | B1, B2, A4 (needs Gate1 output), W0-3 |
| B4 | Assemble gate2_model.py: cache-first, live fallback | B2, B3 |
| B5 | Write tests/test_gate2.py (verify cache hits, verify schema compliance) | B4 |

#### Track C — Gate 3 (gate3_scorer.py + test_gate3.py)
Pure arithmetic + policy. Can be written and tested against mocked ConfidenceVectors immediately.

| ID | Task | Depends on |
|---|---|---|
| C1 | Implement weighted scoring formula | W0-2 |
| C2 | Implement hard floor logic (any signal > 0.85 → cap at 30) | C1 |
| C3 | Implement audit log writer (append JSON lines, no PII) | W0-2 |
| C4 | Implement action recommendation (score bands: 0-30 scam, 31-60 suspicious, 61-100 likely legit) | C1 |
| C5 | Assemble gate3_scorer.py: ConfidenceVector → TrustResult | C1, C2, C3, C4 |
| C6 | Write tests/test_gate3.py with mocked ConfidenceVectors | C5 |

#### Track D — UI (ui/app.py, resident_view.py, coordinator_view.py)
Can be built against a mocked pipeline.run() until Wave 2 wires the real one.

| ID | Task | Depends on |
|---|---|---|
| D1 | Gradio app skeleton: two tabs, layout only, no logic | None |
| D2 | Resident tab: text input + score card display (score, signals list, recommendation) | D1, W0-2 (schema for display shape) |
| D3 | Coordinator tab: load demo_inputs.json batch, display as table with flag colours | D1, W0-3 |
| D4 | Wire coordinator tab: approval/block buttons update row state | D3 |

---

### WAVE 2 — Integration (sequential, after all Wave 1 tracks complete)

| ID | Task | Depends on |
|---|---|---|
| I1 | Write core/pipeline.py: chain Gate1 → Gate2 → Gate3, fail-closed on any error | A4, B4, C5 |
| I2 | Connect ui/app.py resident tab to pipeline.run() (replace mock) | I1, D2 |
| I3 | Connect ui/app.py coordinator tab to pipeline.run() over batch | I1, D3, D4 |
| I4 | Full smoke test: run all 10 demo items, verify scores match expected_score_range | I2, I3 |
| I5 | Fail-closed test: force gate1_error=True, confirm unverified=True output | I1 |
| I6 | Write README.md (setup, run instructions, architecture summary) | I4 |

---

## Demo Script (3 inputs, 30 seconds)

1. **Resident tab** — paste scam item (fake flood donation QR code, Hurricane Ian pattern)
   → score 12/100, signals: ["urgency pressure language", "unregistered domain", "QR destination mismatch"]
   → recommendation: "Do not donate. Report to consumer protection agency."

2. **Resident tab** — paste legit item (university food bank flood relief, pre-verified token)
   → score 91/100, signals: ["verified organisation token matched"]
   → recommendation: "Organisation is pre-verified. Proceed with confidence."

3. **Coordinator tab** — batch of 5 requests, 2 share identical phrasing (known fraud pattern)
   → rows 2 and 4 flagged red, dispatch blocked pending human approval
   → remaining 3 rows show approve/block buttons

---

## Granite Prompt Design (Gate 2)

```
You are a trust signal analyser for disaster relief content.
Given a cleaned message (no PII), score the following signals from 0.0 (absent) to 1.0 (strongly present).
Return JSON only. No explanation.

Message: {clean_text}
Org name mentioned: {org_name}
Domain: {redirects_to}

Output format:
{
  "urgency_pressure": <float>,
  "impersonation": <float>,
  "geo_implausible": <float>,
  "template_match": <float>
}
```

Call this once per demo item during B3. Write results to gate2_cache.json keyed by item id.

---

## Key Constraints

- **Fail-closed**: any gate error → `unverified=True`. Never silently pass.
- **PII never leaves Gate 1**: only `clean_text` is passed to Gate 2 and beyond.
- **Gate 2 cannot override a Gate 3 hard floor**: model score influences weight, not policy.
- **Demo runs at zero token cost**: all 10 demo items are pre-cached.
- **No real personal data in fixtures**: all demo items are paraphrased from public advisories.

---

## Agent Handoff Notes

- Start with Wave 0 tasks W0-1 through W0-4 before anything else.
- After W0 is done, all four Wave 1 tracks (A, B, C, D) can run simultaneously.
- Track B (Gate 2) depends on Track A (Gate 1) completing A4 before B3 can run. B1 and B2 are independent.
- Track D (UI) is fully independent until Wave 2.
- Wave 2 integration cannot begin until all Wave 1 tracks are complete.
- If blocked on a dependency, work on tests or README while waiting.
