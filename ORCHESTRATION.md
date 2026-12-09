# ReliefGuard — Orchestration Guide

> Read this before starting ANY task.
> Full technical spec is in PLAN.md. This file covers execution order only.

---

## If You Are Starting Fresh

1. Check CHECKPOINT.md — find the last completed wave/task.
2. If a checkpoint says FAILED, read the failure note and resume from that task.
3. Never re-run a task marked ✅ DONE unless CHECKPOINT.md says to retry it.

---

## Execution Order (strict)

```
WAVE 0  →  WAVE 1 (parallel)  →  WAVE 2 (integration)
```

**Wave 0 must be fully complete before Wave 1 starts.**
**Wave 1 tracks A/C/D are fully independent of each other.**
**Wave 1 Track B task B3 depends on Track A task A4 being complete.**
**Wave 2 cannot start until all Wave 1 tracks are done.**

---

## Wave 0 — Foundation (do manually, ~1 hour)

These produce the shared files every other task depends on.
Mark each done in CHECKPOINT.md when complete.

| Task | What to produce | File(s) |
|---|---|---|
| W0-1 | Repo scaffold + requirements.txt + .env.example | see PLAN.md §Repository Structure |
| W0-2 | Shared schema TypedDicts | `core/schema.py` |
| W0-3 | 10 demo fixture items (4 scam, 3 legit, 3 coordinator-batch) | `data/demo_inputs.json` |
| W0-4 | Verified orgs + scam patterns | `data/verified_orgs.json`, `data/scam_patterns.json` |

**W0-3 guidance:** Base scam items on documented patterns from Hurricane Ian (2022),
Valencia floods (2024), FEMA post-disaster fraud advisories. Paraphrase — do not copy verbatim.
Each item needs: `id`, `text`, `url` (optional), `expected_score_range` [min, max], `expected_signals[]`.

---

## Wave 1 — Parallel Tracks

### How to spawn (in one orchestrator session)

Open a new Bob Agent task and say:

> "Read `reliefguard/ORCHESTRATION.md` and `reliefguard/PLAN.md`.
> Spawn four subagents in parallel:
> - Track A: build `core/gate1_extractor.py` and `tests/test_gate1.py` (tasks A1–A5)
> - Track B: build `core/gate2_model.py` tasks B1 and B2 ONLY — stop before B3
> - Track C: build `core/gate3_scorer.py` and `tests/test_gate3.py` (tasks C1–C6)
> - Track D: build `ui/app.py`, `ui/resident_view.py`, `ui/coordinator_view.py` (tasks D1–D4)
> Each subagent must update CHECKPOINT.md when it finishes its last task."

Enable **Subagent** permission before sending.

---

### Track A — Gate 1 (no AI, no external secrets needed)

| Task | Description | Depends on |
|---|---|---|
| A1 | PII stripper using presidio-anonymizer | W0-2 |
| A2 | Domain age (python-whois) + URL redirect tracer (requests) | W0-2 |
| A3 | Org name lookup against `verified_orgs.json` | W0-2, W0-4 |
| A4 ⚡ | Assemble `gate1_extractor.py`: RawInput → SignalBundle, gate1_error on exception | A1–A3 |
| A5 | `tests/test_gate1.py` against `demo_inputs.json` | A4, W0-3 |

> ⚡ A4 is a dependency gate. Update CHECKPOINT.md when A4 is done.
> The orchestrator must then trigger Track B task B3.

---

### Track B — Gate 2 (Granite — ONLY Granite calls in the entire project)

| Task | Description | Depends on |
|---|---|---|
| B1 | Granite prompt template: SignalBundle → ConfidenceVector JSON | W0-2 |
| B2 | Cache loader: check `gate2_cache.json` by id, return hit or None | W0-2 |
| B3 🔒 | Run Granite on all 10 demo items, write `data/cache/gate2_cache.json` | **A4 must be done first** |
| B4 | Assemble `gate2_model.py`: cache-first, live Granite fallback | B2, B3 |
| B5 | `tests/test_gate2.py`: verify cache hits, schema compliance | B4 |

> 🔒 B3 is locked until Track A reports A4 complete in CHECKPOINT.md.
> B3 is the ONLY place in the project that calls Granite at build time.
> Target: ~10–15 total Granite calls for the whole project.

**Granite prompt (from PLAN.md):**
```
You are a trust signal analyser for disaster relief content.
Given a cleaned message (no PII), score the following signals 0.0–1.0.
Return JSON only. No explanation.

Message: {clean_text}
Org name mentioned: {org_name}
Domain: {redirects_to}

Output:
{
  "urgency_pressure": <float>,
  "impersonation": <float>,
  "geo_implausible": <float>,
  "template_match": <float>
}
```

---

### Track C — Gate 3 (pure arithmetic + policy, no AI, no network)

| Task | Description | Depends on |
|---|---|---|
| C1 | Weighted scoring formula (see PLAN.md §Three-Gate Pipeline) | W0-2 |
| C2 | Hard floor: any single signal > 0.85 → score capped at max 30 | C1 |
| C3 | Audit log writer: append JSON lines, no PII | W0-2 |
| C4 | Action recommendation by score band: 0–30 scam / 31–60 suspicious / 61–100 legit | C1 |
| C5 | Assemble `gate3_scorer.py`: ConfidenceVector → TrustResult | C1–C4 |
| C6 | `tests/test_gate3.py` with mocked ConfidenceVectors | C5 |

---

### Track D — UI (Gradio, no pipeline dependency until Wave 2)

| Task | Description | Depends on |
|---|---|---|
| D1 | Gradio skeleton: two tabs, layout only | None |
| D2 | Resident tab: text input + score card (score, signals, recommendation) | D1, W0-2 |
| D3 | Coordinator tab: load `demo_inputs.json` as table with flag colours | D1, W0-3 |
| D4 | Coordinator tab: approve/block buttons update row state | D3 |
| D5 | Geocoder utility: zip/postcode → `{lat, lon}` using `pgeocode` (US offline DB); Nominatim fallback for non-zip addresses | W0-2 |
| D6 | FEMA flood zone loader: pre-download 3 static GeoJSON files (Harris Co TX / Harvey, Lee Co FL / Ian, Buncombe Co NC / Helene) into `data/flood_zones/`; loader returns a list of polygon feature dicts | None |
| D7 | Folium map builder (`ui/map_builder.py`): dark CartoDB tiles + claimed location pin (red pulsing) + verified org pins (green) + flood zone polygon overlay (blue). Accepts `{lat, lon, label, trust_score}[]` + org list + flood zone list → returns HTML string | D5, D6 |
| D8 | Resident tab: embed map panel to the right of score card via `gr.HTML`; map plots claimed location extracted from SignalBundle | D7, I2 |
| D9 | Coordinator tab: embed batch map below table; pins colour-coded red/amber/green by trust score band | D7, I3 |
| D10 | CSS theme: Carbon dark palette (`#161616` bg, `#262626` panels, `#F4F4F4` text) + IBM Plex fonts + segmented score bar + signal chips (pill shape, icon + label, colour-matched). Inject via `gr.HTML` in app.py | D1 |

> Use a mocked `pipeline.run()` returning a hardcoded TrustResult until Wave 2 wires the real one.
> D8 and D9 depend on Wave 2 integration (I2, I3) being complete — build D5–D7 and D10 in parallel with Wave 2, wire D8/D9 after I2/I3 land.

**Map tool stack (zero API keys, zero sign-ups):**
- Tiles: CartoDB Dark Matter — `https://{s}.basemaps.cartocdn.com/dark_all/{z}/{x}/{y}{r}.png` (no key)
- Geocoding: `pgeocode` pip package — fully offline US zip DB (no network call, no rate limit)
- Flood zones: pre-downloaded FEMA GeoJSON committed to `data/flood_zones/` (no live API)
- Rendering: `folium` pip package — outputs HTML string, embed via `gr.HTML`

**New pip deps:** `pgeocode>=0.4`, `folium>=0.15`

---

## Wave 2 — Integration (one session, sequential)

Start only when all Wave 1 tracks are complete (check CHECKPOINT.md).

| Task | Description | Depends on |
|---|---|---|
| I1 | `core/pipeline.py`: chain Gate1 → Gate2 → Gate3, fail-closed on any error | A4, B4, C5 |
| I2 | Wire resident tab to `pipeline.run()` (remove mock) | I1, D2 |
| I3 | Wire coordinator tab to `pipeline.run()` over batch | I1, D3, D4 |
| I4 | Full smoke test: run all 10 demo items, verify scores match `expected_score_range` | I2, I3 |
| I5 | Fail-closed test: force gate1_error=True, confirm unverified=True output | I1 |
| I6 | `README.md`: setup, run instructions, architecture summary | I4 |

---

## Wave 3 — UI/Map Upgrade + Presentation (can run in parallel with Wave 2 for D5–D7, D10)

> **MINIMUM VIABLE SUBMISSION** is reached at end of Wave 2 (I1–I6 all ✅).
> Wave 3 upgrades the demo quality and produces all submission assets.
> Start D5–D7 and D10 as soon as Wave 1 is done. Wire D8/D9 after I2/I3 complete.

### Track D continued — Map & Theme

| Task | Description | Depends on |
|---|---|---|
| D5 | `ui/geocoder.py`: zip → `{lat, lon}` via pgeocode; Nominatim fallback | W0-2 |
| D6 | `data/flood_zones/` — download 3 FEMA GeoJSON files; `ui/flood_zones.py` loader | None |
| D7 | `ui/map_builder.py` — Folium dark map: claimed pin (red) + verified org pins (green) + flood zone polygon (blue) | D5, D6 |
| D8 | Resident tab: `gr.HTML` map panel right of score card; claimed location from SignalBundle zip field | D7, I2 |
| D9 | Coordinator tab: batch map below table, score-coloured pins | D7, I3 |
| D10 | `ui/theme.css` + Carbon dark palette injected via `gr.HTML` in app.py; IBM Plex fonts; segmented score bar; signal chips | D1 |

### Track P — Presentation Assets

| Task | Description | Depends on |
|---|---|---|
| P1 | Screenshot working demo: score card + map side by side (after D8 complete) | D8 |
| P2 | Record Bob-usage clips during build (Bob writing gate1, tuning prompt, building map) | Ongoing |
| P3 | Build slides (7 slides — see PRESENTATION.md) | I4, P1 |
| P4 | Write project page copy: problem statement + AI approach + impact (see PRESENTATION.md) | I4 |
| P5 | Record demo video — 3 inputs, ~3 minutes (see demo script below) | D8, D9, P3 |
| P6 | Final submission: upload video + slides + project page on BeMyApp platform | P3, P4, P5 |

### Minimum Viable Submission (MVS) — what to upload if time runs out

If Wave 3 is incomplete at deadline, submit with Wave 2 complete:
- Working pipeline + tests ✅
- Basic Gradio UI (no map, no dark theme) ✅
- README with architecture diagram ✅
- Record the demo video against the basic UI — the pipeline logic is the story, not the map

The map and dark theme are **demo polish**, not core functionality. Submit the core; polish if time allows.

---

## Fail-Closed Rule (must be enforced by pipeline.py)

```python
# Any gate returning an error → TrustResult with:
#   unverified = True
#   score = 0
#   recommendation = "Could not verify — treat with caution."
# The model (Gate 2) CANNOT override a Gate 3 hard floor.
# PII NEVER passes Gate 1 — only clean_text goes to Gate 2 and beyond.
```

---

## Demo Script (for video — 3 inputs, ~30 seconds)

1. **Resident tab** — paste scam item id `scam_001` (fake flood donation QR)
   → expect score ≤ 30, signals include urgency pressure + unregistered domain
   → recommendation: "Do not donate. Report to consumer protection agency."

2. **Resident tab** — paste legit item id `legit_001` (university food bank, pre-verified)
   → expect score ≥ 85, signal: verified organisation token matched
   → recommendation: "Organisation is pre-verified. Proceed with confidence."

3. **Coordinator tab** — batch of 5 requests, items `coord_002` and `coord_004` share identical phrasing
   → rows 2 and 4 flagged red, dispatch blocked pending human approval
   → remaining 3 rows show approve/block buttons active

---

## Environment Variables (.env)

```
WATSONX_API_KEY=your_key_here
WATSONX_PROJECT_ID=your_project_id_here
WATSONX_URL=https://us-south.ml.cloud.ibm.com
```

Gate 2 reads these. All other gates require no secrets.

---

## If Something Fails

1. Note the failed task ID and error in CHECKPOINT.md.
2. Fix only the failed task — do not re-run upstream tasks unless CHECKPOINT.md instructs.
3. For Gate 2 failures: check API key, check cache file exists, check prompt output is valid JSON.
4. For Gate 1 failures: most likely a missing pip dependency — check requirements.txt is installed.
5. For integration failures: check schema.py TypedDicts match what each gate is producing.
