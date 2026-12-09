# ReliefGuard

**Verified aid map for flood relief: food and shelter you can trust, scams kept off the map**

> Track: AI for Good · IBM SkillsBuild AI Builders Challenge – North America

---

## The Problem

After a major flood, scammers post fake donation links and fraudulent aid requests within hours. Residents searching for food or shelter cannot tell which pins on a map are real. Coordination teams waste time manually vetting every incoming claim, while victims wait.

---

## What It Does

ReliefGuard gives residents, donors, and coordinators three things:

1. **A verified aid map** — six real-time help sites shown on page load, coloured by freshness (green = checked in under 2 hours; amber = 2–6 hours; grey = stale, call before going).
2. **A scam checker** — paste any suspicious message or URL; the pipeline rates it in under a second, cites its signals, and points you to the nearest verified alternative when the verdict is SCAM or SUSPICIOUS.
3. **A permission gate** — only the designated manager of a site may change its official status. Residents and other managers are blocked and logged.

---

## Who It Serves

| Persona | What they see |
|---|---|
| **Resident / evacuee** | Checks a suspicious donation link before clicking; gets the nearest verified shelter or food point on the same map. |
| **Donor** | Verifies that an org is in the registry before sending money. |
| **Coordinator / field tech** | Scans all 10 demo claims in one click; approves or blocks each one; updates site status through the permission gate. |

---

## How It Works

```
TEXT + URL
     │
     ▼
[Gate 1 — gate1_extractor.py]  no AI, no key required
  Strip PII → check domain age (or use fixture) → trace URL redirect
  → look up org name in verified_orgs.json
  → compute red flags: new domain, personal payment, credential harvest
  → output: SignalBundle

     │
     ▼
[Gate 2 — gate2_model.py]  IBM Granite via Ollama (default) or watsonx.ai
  Cache-first (gate2_cache.json)
  Cache miss → POST to Ollama or call watsonx.ai
  → output: ConfidenceVector (4 floats: 0.0–1.0)

     │
     ▼
[Gate 3 — gate3_scorer.py]  no AI
  Weighted score (0–100):
    (1 − urgency_pressure)  × 20
    (1 − impersonation)     × 25
    (1 − geo_implausible)   × 15
    (1 − template_match)    × 20
    org_verified            × 20
  Hard floor: code flag OR any single Granite signal > 0.85 → score capped at 30
  "Code can downgrade a pin; the model can never upgrade one."
  Write audit log (no PII)
  → output: TrustResult
```

**Fail-closed rule:** any gate error → `unverified=True`, `score=0`, recommendation = "Could not verify — treat with caution."

**Freshness rule:** `checkin_minutes_ago < 120` → fresh (green); `< 360` → ageing (amber); `≥ 360` → stale (grey, popup says "Call before going"). Code decides freshness; it cannot be overridden from the UI.

---

## How IBM Bob Was Used

IBM Bob (the AI coding assistant) was used throughout development:

- Scaffolded the three-gate pipeline (`core/gate1_extractor.py`, `core/gate2_model.py`, `core/gate3_scorer.py`)
- Wrote the Ollama and watsonx.ai backend wiring in `gate2_model.py`
- Built `ui/site_manager.py` with the `apply_status_change` permission gate
- Rewrote `ui/map_builder.py` to use OpenStreetMap tiles and freshness-coloured circles
- Generated the full test suite (`tests/`) and kept it green across all milestones
- Wrote `core/check_granite.py` with dual-backend support

---

## Demo Steps and Expected Results

| Step | Action | Expected |
|---|---|---|
| 1 | Open app → Resident Scanner tab | Map shows 6 aid sites (green/amber/grey circles), Lee County flood zone, legend |
| 2 | Paste scam_002 text, press **Check This** | Score ≤ 30 · SCAM · "Do not engage…" · nearby verified site shown |
| 3 | Coordinator Inbox tab | Same map on load. Click **Load sample data** → 10 coloured squares added to map |
| 4 | Site updates tab → Button 1 (Impostor) | Log: "BLOCKED: role='resident' cannot change site status" |
| 5 | Site updates tab → Button 2 (Wrong manager) | Log: "BLOCKED: manager 'mgr_c' does not own site 'shelter_b'" |
| 6 | Site updates tab → Button 3 (Correct manager) | Log: "ALLOWED: 'shelter_b' status set to 'full'" · map pin updates to fresh green |

---

## Quick Start (no key required)

### 1. Start Ollama with the Granite model

```bash
ollama pull granite4:tiny-h
ollama serve          # already running if you installed Ollama Desktop
```

### 2. Install dependencies

```bash
pip install -r requirements.txt
```

> **Optional PII model:** `python -m spacy download en_core_web_lg`
> (ReliefGuard falls back to regex PII stripping if spaCy is unavailable.)

### 3. Launch the app

```bash
python -m ui.app
```

Open `http://localhost:7860`. Both maps load immediately — no button press needed.

### 4. Run the test suite

```bash
pytest tests/ -v
```

Expected: **107 passed, 10 skipped** (skipped = Granite score-range checks that require `WATSONX_API_KEY`).

### 5. Check the Granite connection

```bash
RG_BACKEND=ollama python core/check_granite.py
```

---

## Optional: watsonx.ai Backend

```bash
cp .env.example .env
# edit .env: set WATSONX_API_KEY and WATSONX_PROJECT_ID
RG_BACKEND=watsonx python core/check_granite.py
# pre-populate cache with live Granite scores:
python core/populate_cache.py
```

---

## Repository Structure

```
reliefguard/
├── core/
│   ├── schema.py              shared TypedDicts
│   ├── gate1_extractor.py     PII strip + structural signal extraction (no AI)
│   ├── gate2_model.py         Granite via Ollama or watsonx.ai + cache
│   ├── gate3_scorer.py        weighted scoring + policy + audit log (no AI)
│   ├── pipeline.py            Gate 1 → Gate 2 → Gate 3 orchestrator
│   ├── check_granite.py       one-call Granite proof (Ollama or watsonx)
│   └── populate_cache.py      one-time cache pre-population (watsonx)
├── data/
│   ├── demo_inputs.json       10 fixture items with lat/lon (4 scam, 3 legit, 3 coord)
│   ├── sites.json             6 fictional help sites in Fort Myers, FL
│   ├── verified_orgs.json     registered legitimate relief organisations
│   ├── scam_patterns.json     signal pattern library from public advisories
│   ├── audit_log.jsonl        append-only audit log (no PII)
│   ├── flood_zones/           GeoJSON flood zones (Lee Co FL, Harris Co TX, Buncombe Co NC)
│   └── cache/
│       └── gate2_cache.json   pre-scored Granite outputs
├── ui/
│   ├── app.py                 Gradio entry point (3 tabs)
│   ├── resident_view.py       Resident Scanner tab
│   ├── coordinator_view.py    Coordinator Inbox tab
│   ├── site_updates_view.py   Site updates tab (permission gate demo)
│   ├── site_manager.py        freshness logic + apply_status_change gate
│   ├── map_builder.py         Folium map builder (OpenStreetMap tiles)
│   ├── flood_zones.py         GeoJSON flood zone loader
│   └── geocoder.py            pgeocode + Nominatim fallback
├── tests/
│   ├── test_gate1.py          24 tests
│   ├── test_gate2.py          12 tests
│   ├── test_gate3.py          30 tests
│   ├── test_pipeline.py       19 tests (smoke + fail-closed)
│   ├── test_submittable.py    16 tests (verdicts, PII, network)
│   ├── test_m0_scan_all.py    1 test  (5 FLAGGED / 3 PASS / 2 SUSPICIOUS)
│   └── test_m4_permission_gate.py  5 tests (3 scenarios + edge cases)
├── demo_runner.py             CLI demo (3 scenarios, no Gradio needed)
├── requirements.txt
└── .env.example
```

---

## Key Constraints

| Constraint | Enforcement |
|---|---|
| Fail-closed | Any gate error → `unverified=True`, `score=0` |
| PII never leaves Gate 1 | Only `clean_text` is passed to Gate 2 and beyond |
| Model cannot upgrade a pin | Hard floor is computed from code signals, not Granite |
| Freshness is code-only | `checkin_minutes_ago` threshold enforced in `site_manager.py` |
| Permission gate is single-choke | Only `apply_status_change()` writes site status |
| Demo runs without a key | All 10 demo items are pre-cached; Ollama is the default backend |
| No real personal data in fixtures | All demo items paraphrased from public advisories |

---

## Technology Stack

| Layer | Technology | Licence |
|---|---|---|
| Language | Python 3.11+ | PSF (open source) |
| AI / LLM | IBM Granite (`granite4:tiny-h`) via Ollama | Apache 2.0 (open source) |
| AI / LLM (optional) | IBM Granite (`ibm/granite-4-h-small`) via watsonx.ai | IBM commercial |
| UI | Gradio 4.x | Apache 2.0 (open source) |
| Maps | Folium + OpenStreetMap tiles | MIT / ODbL (open source) |
| PII stripping | presidio-anonymizer (regex fallback) | MIT (open source) |
| URL analysis | requests + python-whois + tldextract | Various (open source) |
| Geocoding | pgeocode (offline) + Nominatim (fallback) | BSD / ODbL (open source) |
| Testing | pytest | MIT (open source) |
| Env secrets | python-dotenv | BSD (open source) |

---

## Limits

- **Simulated data.** The six aid sites and their check-in times are fictional, set in Fort Myers, FL, as a scenario for Ian-scale flooding.
- **Fictional site list.** `data/sites.json` is not a real shelter registry. Never use it for actual emergency decisions.
- **Curated registry.** `verified_orgs.json` contains a small hand-picked set of well-known relief organisations.
- **Not an emergency service.** This is a research prototype. In a real emergency, call 911 or the local emergency management office.

---

> Demo messages are simulated. Real organisations appear only as verified examples.
