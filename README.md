# ReliefGuard

**Post-Disaster Relief Content Verifier**

ReliefGuard is a three-gate trust verification pipeline that detects scams in
post-disaster relief content (fake donation drives, impersonated NGOs, fraudulent aid
requests) and surfaces legitimate small relief operators — protecting both residents
and aid coordinators.

---

## Quick Start

### 1. Prerequisites

- Python 3.11+
- A watsonx.ai account with an API key and project ID

### 2. Install dependencies

```bash
pip install -r requirements.txt
```

> **Note:** `presidio-analyzer` requires a spaCy language model on first run:
> ```bash
> python -m spacy download en_core_web_lg
> ```
> If the model is unavailable, ReliefGuard falls back to regex-based PII stripping automatically.

### 3. Configure secrets

```bash
cp .env.example .env
```

Edit `.env` and set:

```
WATSONX_API_KEY=your_api_key_here
WATSONX_PROJECT_ID=your_project_id_here
```

### 4. Pre-populate the Granite cache (one-time)

This runs all 10 demo items through IBM Granite and writes
`data/cache/gate2_cache.json`. After this step the demo runs at zero token cost.

```bash
python core/populate_cache.py
```

### 5. Launch the app

```bash
python ui/app.py
```

Then open `http://localhost:7860` in your browser.

---

## How It Works

```
INPUT (text + optional URL)
        │
        ▼
[Gate 1 — gate1_extractor.py]  no AI
  Strip PII → check domain age → trace URL redirects
  → look up org name in verified_orgs.json
  → extract phone presence / QR destination
  → output: SignalBundle

        │
        ▼
[Gate 2 — gate2_model.py]  IBM Granite via watsonx.ai
  Check cache first (gate2_cache.json)
  Cache miss → call Granite, write result to cache
  → output: ConfidenceVector (4 floats: 0.0–1.0)

        │
        ▼
[Gate 3 — gate3_scorer.py]  no AI
  Weighted score (0–100):
    (1 − urgency_pressure) × 20
    (1 − impersonation)    × 25
    (1 − geo_implausible)  × 15
    (1 − template_match)   × 20
    org_verified           × 20
  Hard floor: any single signal > 0.85 → score capped at 30
  Write audit log (no PII)
  → output: TrustResult
```

**Fail-closed rule:** any gate error → `unverified=True`, `score=0`,
recommendation = "Could not verify — treat with caution."

---

## Two Interfaces

### Resident Scanner

Paste any suspicious message, donation request, or URL.
ReliefGuard returns:

- **Trust Score** (0–100) with colour-coded badge
- **Status**: SCAM / SUSPICIOUS / LIKELY LEGITIMATE
- **Detected signals** list
- **Recommendation** in plain English
- Unverified warning if any gate could not complete

### Coordinator Inbox

Batch view of all demo aid requests.

- **Scan All** runs the full pipeline over every item
- Rows colour-coded: 🔴 FLAGGED / 🟡 SUSPICIOUS / 🟢 PASS / ⚪ UNVERIFIED
- Select a row by ID and **Approve** or **Block** it; decisions logged in-session

---

## Demo Script (30 seconds)

| Step | Input | Expected output |
|------|-------|-----------------|
| 1 | Resident tab → paste `scam_001` text (Hurricane Ian QR code scam) | Score ≤ 30 · SCAM · "Do not engage…" |
| 2 | Resident tab → paste `legit_001` text (Greater Houston Community Foundation) | Score ≥ 61 · LIKELY LEGITIMATE · "Organisation appears legitimate…" |
| 3 | Coordinator tab → Scan All | `coord_002` and `scam_*` rows flagged 🔴; `legit_*` rows 🟢 |

---

## Repository Structure

```
reliefguard/
├── core/
│   ├── schema.py              shared TypedDicts
│   ├── gate1_extractor.py     PII strip + structural signal extraction
│   ├── gate2_model.py         Granite prompt chain + cache
│   ├── gate3_scorer.py        weighted scoring + policy + audit log
│   ├── pipeline.py            Gate1 → Gate2 → Gate3 orchestrator
│   └── populate_cache.py      one-time cache pre-population script
├── data/
│   ├── demo_inputs.json       10 fixture items (4 scam, 3 legit, 3 coordinator)
│   ├── verified_orgs.json     registered legitimate relief organisations
│   ├── scam_patterns.json     signal pattern library from public advisories
│   ├── audit_log.jsonl        append-only audit log (no PII)
│   └── cache/
│       └── gate2_cache.json   pre-scored Granite outputs
├── ui/
│   ├── app.py                 Gradio entry point
│   ├── resident_view.py       Resident Scanner tab
│   └── coordinator_view.py    Coordinator Inbox tab
├── tests/
│   ├── test_gate1.py          23 tests
│   ├── test_gate2.py          12 tests
│   ├── test_gate3.py          30 tests
│   └── test_pipeline.py       19 tests (I4 smoke + I5 fail-closed)
├── requirements.txt
└── .env.example
```

---

## Running Tests

```bash
pytest tests/ -v
```

Expected: **74 passed, 20 skipped** (skipped = Granite score-range checks that
require `WATSONX_API_KEY` to be set). No failures.

---

## Key Constraints

| Constraint | Enforcement |
|---|---|
| Fail-closed | Any gate error → `unverified=True`, `score=0` |
| PII never leaves Gate 1 | Only `clean_text` is passed to Gate 2 and beyond |
| Gate 2 cannot override Gate 3 hard floor | Model score influences weight, not policy |
| Demo runs at zero token cost | All 10 demo items are pre-cached in `gate2_cache.json` |
| No real personal data in fixtures | All demo items paraphrased from public advisories |

---

## IBM Granite Connection

Gate 2 is **IBM Granite (`ibm/granite-4-h-small`) on watsonx.ai**. The demo replays
cached Granite outputs (`data/cache/gate2_cache.json`) to run at zero token cost.
Run `python core/check_granite.py` to prove the live connection: it makes one real call
and prints the model id, a UTC timestamp, the parsed four scores, and the response time.

---

> **Demo messages are simulated. Real organisations appear only as verified examples.**

---

## Technology Stack

| Layer | Technology |
|---|---|
| Language | Python 3.11 |
| AI / LLM | IBM Granite (`ibm/granite-4-h-small`) via watsonx.ai |
| Gate 2 cache | JSON file (`data/cache/gate2_cache.json`) |
| UI | Gradio 4.x |
| PII stripping | presidio-anonymizer (regex fallback if spaCy unavailable) |
| URL analysis | requests + python-whois + tldextract |
| Testing | pytest |
| Env secrets | python-dotenv |
