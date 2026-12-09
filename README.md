# ReliefGuard

**Verified aid map and scam threat intelligence for disaster relief: find trusted food, shelter, and live weather alerts first — keep scams off the map**

> Track: AI for Good · IBM SkillsBuild AI Builders Challenge – North America
>
> **Live demo:** https://relief-guard-app.2i526jq0pirj.us-south.codeengine.appdomain.cloud/ (demo data is simulated)

---

## The Problem

Within hours of a flood, hurricane, or tornado, scammers flood social media and messaging apps with fake donation links, impersonated charities, fraudulent FEMA payouts, and storm-repair deposit schemes. Residents searching for urgent help cannot tell which links or shelters are real, donors risk sending funds to impostors, and shelter coordinators waste critical time manually vetting incoming offers and requests.

---

## What It Does

ReliefGuard combines **immediate ZIP-first aid coordination** with a **Three-Gate AI trust verification pipeline**:

1. **ZIP-First Aid & Live Weather Triage (`Get Help First`)**
   - Enter any US ZIP code to view live **National Weather Service (`api.weather.gov`)** alerts and active warning polygons, nearest open shelters and food centers ranked in **miles**, site capability badges (`Storm Shelter`, `Backup Power`, `Accessible`, `Water`, `Hot Meals`), one-click external **Google Maps Directions** and tap-to-call `tel:` links, and an automatic **>30-mile out-of-area safety net** linking directly to **211 (`211.org`)**, **FEMA**, and **Red Cross**.
2. **Expandable Multi-Hazard Layered Map**
   - Interactive Folium/OpenStreetMap canvas with toggleable **`Verified Shelters & Food`** (colour-coded by check-in freshness), **`Flood Risk Zones`**, **`Tornado & Wind Swath Zones`**, **`Active NWS Alert Zones`** (event-coloured for tornado, hurricane/surge, and flood alerts), **`Community Report Heatmap`**, and **`Scanned Claims`**, plus a **Full-Width Tall (`780px`)** toggle, native **`[⛶]` Fullscreen** control, and vertical drag-resize handle.
3. **urlscan / Scamadviser-Style Threat Inspector**
   - Paste any suspicious message, payment ask, or URL (even embedded inside message text). Gate 1 extracts links, strips personal data, and runs deterministic checks; **IBM Granite** scores semantic fraud risk and writes a 1–2 sentence explanation; Gate 3 enforces hard policy caps and routes flagged users to the nearest verified aid site.
4. **Threat Feed & Shelter Permission Gate (Tab 2)**
   - Coordinators and shelter managers get a unified triage feed (KPI summary, 10-claim batch scan onto the map, clickable Claim Inspector, and Approve/Block log) alongside a single-choke **`apply_status_change()`** permission gate shared live with Tab 1 so impostors cannot hijack shelter status. Scan results for the 10 demo claims are preloaded, so scores and reasons show on first load.
5. **Contributor Suggestions That Cannot Hijack a Listing**
   - Anyone can suggest a food, shelter or water site from Tab 1. A suggestion stays **pending** in the coordinator's moderation queue and is never shown on the public map until a coordinator approves it. A suggestion that matches a verified site but changes its contact or address is **flagged as a possible hijack** and cannot overwrite the verified site. The verification contact is shown only to coordinators, never on the map.
6. **Last Check-In on Every Site**
   - Every map popup, site card and status row shows "Last check-in: 35m ago (time)". Fresh is under 2 hours, ageing 2–6 hours, stale over 6 hours. Stale sites carry a warning not to travel there until you re-verify by phone, repeated next to the directions link. Only an approved check-in resets a site to fresh.
7. **"What Do I Do Now?" Safety Advisory**
   - A panel under the map: pick flood, hurricane, tornado, wildfire, extreme heat, winter storm, earthquake or power outage to see official steps for right now and after, condensed from the **Ready.gov** pages, plus links to weather.gov, DisasterAssistance.gov, the Red Cross, 211 and the fraud-reporting sites. Ask a question in your own words and **IBM Granite** answers in up to 5 plain sentences, using only those steps. The question has personal details removed before the model sees it and is never stored. Code filters the answer so it can link only to official sites and mention only 911 or 211. If the model is down, the official steps are shown alone.
8. **Scam Types and What to Do Next**
   - The verdict card names the scam types it found (risky payment, bank or ID request, impersonation, fake charity, storm contractor, shelter redirect, risky link, callback number, pressure tactics). It gives one plain next step for each, plus links to report to the **FTC** (ReportFraud.ftc.gov) and the **DOJ National Center for Disaster Fraud**. A copy box under the card gives the result as plain text to send to family or friends.
9. **More Deterministic Checks**
   - **Callback numbers:** a number that is not a verified site's number gets a caution (never "scam" on its own).
   - **"Is the sender in your contacts?"** (Yes / No / Not sure, not stored): the answer adjusts the advice.
   - **Look-alike and risky links:** look-alikes of official sites (`redcr0ss-help.org`, `fema-grants.info`), bare IP addresses and disguised (punycode) addresses are hard red flags. Uncommon endings such as `.xyz` or `.top` get a caution.
   - **Reported-scam archive:** a match against reported numbers, sites or payment handles is a hard red flag. The archive in `data/scam_archive.json` is **simulated demo data**.
   - **Input checks:** empty, gibberish or off-topic text is marked "not assessed" instead of being scored. Link checks refuse private and internal network addresses.
10. **Add-On API**
   - Other sites, chatbots or an SMS gateway can call one JSON endpoint, `/check_message`, for the same verdict, scam types and next steps. See [docs/ADD_ONS.md](docs/ADD_ONS.md).

---

## Who It Serves

| Persona | What they see |
|---|---|
| **Resident / evacuee** | Enters a ZIP code for immediate active alerts and nearest open shelters/food centers (with Google Maps directions), and checks suspicious donation/relief messages before engaging. |
| **Donor / volunteer** | Verifies whether a relief solicitation matches a registered domain in `verified_orgs.json` before donating funds or supplies. |
| **Shelter manager / coordinator** | Reviews incoming claims and offers in the Threat Feed, approves or blocks items, and updates official shelter status (`open` / `full` / `closed`) through the permission gate. |

---

## How It Works (Three-Gate Pipeline)

```
RAW INPUT (text, optional URL, ZIP/location, live_lookup toggle)
     │
     ▼
[Gate 1 — core/gate1_extractor.py]  Deterministic code · No AI · No secrets
  Extract embedded URL → strip PII (Presidio NER + regex fallback)
  → optional live WHOIS domain age + redirect trace (4–4.5s timeout, note on fail)
  → match org name + strict domain verification against verified_orgs.json
  → detect red flags: personal payment (Zelle/CashApp/Venmo/Gmail), +1-900,
    credential harvest / fake adjuster fee, storm contractor upfront deposit,
    new domain (<30d), URL shorteners/malformed hosts, org/domain mismatch
  → output: SignalBundle + structured checks[]
     │
     ▼
[Gate 2 — core/gate2_model.py]  IBM Granite (Ollama default or watsonx.ai)
  Cache-first lookup (data/cache/gate2_cache.json)
  Receives ONLY PII-stripped text + domain + org_verified + ZIP hint + nearby sites
  → outputs ConfidenceVector (4 floats 0.0–1.0) + concise explanation
     │
     ▼
[Gate 3 — core/gate3_scorer.py]  Deterministic policy · No AI
  Weighted score (0–100):
    (1 − urgency_pressure)  × 20
    (1 − impersonation)     × 25
    (1 − geo_implausible)   × 15
    (1 − template_match)    × 20
    org_verified            × 20
  Hard floor: ANY Gate 1 red flag OR Granite signal > 0.85 (urgency floor skipped if org_verified)
    → score capped at 30 ("Code can downgrade a pin; the model can never upgrade one")
  Write PII-free JSON line to data/audit_log.jsonl
  → output: TrustResult (score, checks, explanation, recommendation, audit_ref)
```

- **Fail-closed rule:** Any unhandled gate error returns `unverified=True`, `score=0`, recommendation `"Could not verify — treat with caution."`
- **Freshness rule (`ui/site_manager.py`):** `checkin_minutes_ago < 120` → fresh (green); `< 360` → ageing (amber); `≥ 360` → stale (grey dashed, `"Call before going"`).

---

## How IBM Bob & IBM Granite Were Used

- **IBM Bob** scaffolded the initial Three-Gate pipeline (`core/gate1_extractor.py`, `core/gate2_model.py`, `core/gate3_scorer.py`), built the dual Ollama / `watsonx.ai` backend wiring, implemented `apply_status_change()` in `ui/site_manager.py`, configured OpenStreetMap rendering in `ui/map_builder.py`, created `core/check_granite.py`, and built the core `pytest` suite.
- **IBM Granite** (`granite4:tiny-h` locally via Ollama; `ibm/granite-4-h-small` in cloud via `watsonx.ai`) acts strictly as Gate 2's semantic risk evaluator and explainer—never seeing raw PII and never able to override deterministic Gate 1 / Gate 3 blocks.
- **Final fixes with IBM Granite:** after Bob's tokens ran out, the challenge mentors approved IBM Granite for the last fixes. The contributor suggestion queue, the last check-in display, the preloaded demo scores and the first-screen clean-up were made with IBM Granite (`granite4:tiny-h` and `granite4:small-h`, run locally) from written prompts, with an AI assistant writing the prompts and checking each result. A few small repairs and the acceptance tests were written by that assistant. The overnight feature stages (items 7–9 above) were built the same way, with `granite4:small-h` writing the code. The assistant wrote the acceptance tests, the Ready.gov summary text, the scam-advice wording and the simulated archive. Each change is logged by tool in the pull requests.

---

## Technology Stack Explainer

| Layer | Technology | Role & Why Chosen | Licence |
|---|---|---|---|
| **Runtime** | Python 3.11+ | Fast prototyping across data, NLP, HTTP, and web UI | PSF (open source) |
| **Local AI / LLM** | IBM Granite (`granite4:tiny-h`) via Ollama | Runs locally at zero API cost with JSON mode | Apache 2.0 (open source) |
| **Cloud AI / LLM** | IBM Granite (`ibm/granite-4-h-small`) via `watsonx.ai` | Drop-in enterprise cloud inference (`RG_BACKEND=watsonx`) | IBM commercial |
| **Web UI & Theme** | Gradio 4+/6 + IBM Carbon Dark CSS | Interactive Python web UI styled in `#161616` Carbon dark palette & IBM Plex fonts | Apache 2.0 (open source) |
| **Interactive Mapping** | Folium + OpenStreetMap + `HeatMap` + `Fullscreen` | Keyless map tiles, toggleable hazard/heatmap layers, and fullscreen expansion | MIT / ODbL (open source) |
| **Weather & Alerts** | National Weather Service API (`api.weather.gov`) | Free, keyless live alerts and alert polygons with offline fallback links | Public domain (US Gov) |
| **PII Anonymization** | Microsoft Presidio (`presidio-analyzer` / `presidio-anonymizer`) | Strips emails, phones, SSNs, and names locally before any LLM call (with regex fallback) | MIT (open source) |
| **Domain & URL Intel** | `requests` + `python-whois` + `tldextract` | Redirect tracing, domain age checks, and offline PSL hostname parsing | Various (open source) |
| **Geocoding** | `pgeocode` + Nominatim fallback | Offline US ZIP-to-coordinate lookup across all US ZIP codes | BSD / ODbL (open source) |
| **Testing & Config** | `pytest` + `python-dotenv` | Automated regression suite and `.env` secret management | MIT / BSD (open source) |

---

## Demo Steps and Expected Results

| Step | Tab & Action | Expected Result |
|---|---|---|
| 1 | **Tab 1 (`🗺️ Aid Map & Scam Scanner`)** on load | Map shows verified sites (green/amber/grey), Flood & Hurricane Swath overlays, Report Heatmap, NWS status, and proximity cards in miles |
| 2 | Enter ZIP `73102` → **`📍 Find Help & Alerts`** | Auto-selects **Oklahoma (OKC/Moore/Tulsa Flood + Tornado Track)**, centers map on OKC, shows local OK shelters with capability tags & Google Maps links |
| 3 | Enter ZIP `77002` → **`📍 Find Help & Alerts`** | Auto-selects **Harris County, TX**, triggers **Out-of-Area Safety Net (`> 30 mi`)** with `211.org`, FEMA, and Red Cross links |
| 4 | Click **`Scam: Fake Second Harvest`** or **`Scam: Storm Roofer Deposit`** → **`🔍 Scan & Verify`** | Score ≤ 30 · `SCAM` · check matrix + Granite explanation + `"Verified help nearby"` routing |
| 5 | Click **`Legit: Second Harvest`** → **`🔍 Scan & Verify`** | Score ≥ 61 · `LIKELY LEGITIMATE` · verified org & domain match `PASS` |
| 6 | **Tab 2 (`🛡️ Threat Feed & Shelter Gate`)** → **`🔍 Scan All & Update Map`** | 10 claim squares plotted, KPI strip (`5 Flagged / 2 Suspicious / 3 Pass`), clickable Claim Inspector + Approve/Block |
| 7 | **Tab 2 → Shelter Status & Permission Gate** (Buttons 1, 2, 3) | Button 1 & 2 `BLOCKED`; Button 3 (`mgr_b` on `shelter_b`) `ALLOWED` → resets check-in to `0m` and updates Tab 1 map live |
| 8 | **Tab 1 → `➕ Suggest an aid site`**: name `Riverside Church Pantry`, ZIP `33901` → Submit | `Received as sug_1: pending coordinator review`; the site is not on the map |
| 9 | Suggest again with name `Eastbank Community Shelter` and a different phone | Tab 2 moderation queue shows `⚠️ Possible hijack`; **Approve** is refused in red |
| 10 | **Tab 2 → Moderation Queue**: ID `sug_1` → **Approve** | `Approved: Riverside Church Pantry published with fresh check-in`; it appears on the next map search |

---

## Quick Start (Local Machine, No API Key Required)

### 1. Start Ollama with IBM Granite
```bash
ollama pull granite4:tiny-h
ollama serve          # skip if Ollama Desktop is already running
```

### 2. Install Dependencies
```bash
pip install -r requirements.txt
# Optional full NER model for Presidio (falls back to regex if omitted):
python -m spacy download en_core_web_lg
```

### 3. Launch the App
```bash
python -m ui.app
```
Open `http://127.0.0.1:7860` (set `GRADIO_SERVER_PORT=7865` if port `7860` is busy, and set `NO_PROXY=127.0.0.1,localhost` if your shell uses an `http_proxy`).

### 4. Run Tests & Verify Granite Connection
```bash
pytest tests/ -v
# Expected: 265 passed, 10 skipped (live watsonx.ai score-range checks)

RG_BACKEND=ollama python core/check_granite.py
python demo_runner.py   # optional CLI walkthrough
```

---

## Deploying Online (IBM Cloud Code Engine + watsonx.ai)

This repository includes a [Dockerfile](Dockerfile) and [.dockerignore](.dockerignore), and [ui/app.py](ui/app.py) honours `GRADIO_SERVER_NAME` and `PORT` / `GRADIO_SERVER_PORT`.

1. **Create a watsonx.ai project** in IBM Cloud and generate an IAM API key (`WATSONX_API_KEY`, `WATSONX_PROJECT_ID`).
2. **In IBM Cloud → Containers → Serverless (Code Engine):**
   - Create a Serverless Project, then create an **Application** (`reliefguard`).
   - Under **Code**, choose **Build a container image from source code** pointing to your GitHub repo and branch.
   - Under **Resources & scaling**, set **Listening port = `8080`**, **Min instances = `0`** (or `1` for zero cold start), **Max instances = `1`**, **Memory = `2G`** (or `1G` if removing `en_core_web_lg` from `Dockerfile`).
   - Add environment variables / secrets:
     - `GRADIO_SERVER_NAME=0.0.0.0`
     - `GRADIO_SERVER_PORT=8080`
     - `RG_BACKEND=watsonx`
     - `WATSONX_URL=https://us-south.ml.cloud.ibm.com`
     - `WATSONX_API_KEY=<your_key>`
     - `WATSONX_PROJECT_ID=<your_project_id>`

*(Optional local `.env` testing: copy `.env.example` to `.env`, set `WATSONX_API_KEY` + `WATSONX_PROJECT_ID`, and run `RG_BACKEND=watsonx python core/check_granite.py`.)*

---

## Repository Structure

```
reliefguard/
├── core/
│   ├── schema.py                    shared TypedDicts (RawInput, SignalBundle, ConfidenceVector, TrustResult)
│   ├── gate1_extractor.py           PII strip, URL extraction, WHOIS/redirect, org & red-flag checks
│   ├── gate2_model.py               IBM Granite (Ollama / watsonx.ai) + contextual prompt + cache
│   ├── gate3_scorer.py              weighted scoring, hard floor policy, PII-free audit log
│   ├── pipeline.py                  Gate 1 → Gate 2 → Gate 3 fail-closed orchestrator
│   ├── check_granite.py             single-call Granite connectivity check
│   └── populate_cache.py            cache pre-population utility
├── data/
│   ├── demo_inputs.json             10 demo items with lat/lon (4 scam, 3 legit, 3 coord)
│   ├── sites.json                   10 prototype aid sites (6 Fort Myers FL + 4 OKC/Moore/Tulsa OK)
│   ├── report_clusters.json         area report-density clusters for map HeatMap layer
│   ├── verified_orgs.json           curated registry of verified relief organisations
│   ├── scam_patterns.json           advisory pattern library (flood, hurricane, tornado contractor/adjuster)
│   ├── audit_log.jsonl              append-only audit log (no PII)
│   ├── flood_zones/                 4 illustrative GeoJSON overlays (Lee Co FL, Harris Co TX, Buncombe Co NC, Oklahoma)
│   └── cache/
│       └── gate2_cache.json         pre-scored Granite outputs
├── ui/
│   ├── app.py                       Gradio entry point (2 tabs, Carbon theme, PORT/0.0.0.0 aware)
│   ├── resident_view.py             Tab 1: ZIP-first help triage, expandable map, threat inspector
│   ├── coordinator_view.py          Tab 2: Threat Feed + Claim Inspector + Shelter Permission Gate
│   ├── site_manager.py              freshness, last check-in text, proximity ranking (miles), live report store, apply_status_change()
│   ├── suggestions.py               contributor suggestions: pending queue, hijack flag, approve/block
│   ├── suggest_view.py              Tab 1 suggestion form + Tab 2 moderation queue
│   ├── map_builder.py               Folium map (layers, HeatMap, Fullscreen, NWS alert polygons, directions)
│   ├── weather_feed.py              live NWS alerts/polygons (api.weather.gov) + official fallback links
│   ├── flood_zones.py               GeoJSON hazard overlay loader
│   ├── geocoder.py                  pgeocode (offline US ZIP) + Nominatim fallback
│   ├── theme.css                    IBM Carbon dark palette, check matrix, expandable map CSS
│   └── site_updates_view.py         legacy permission-gate view kept import-safe
├── tests/
│   ├── test_gate1.py                Gate 1 PII, URL, org impersonation & check-matrix tests
│   ├── test_gate2.py                Gate 2 Granite prompt, clamping, explanation & cache tests
│   ├── test_gate3.py                Gate 3 scoring, hard floor, audit log & inspection tests
│   ├── test_geo_weather.py          miles proximity, NWS alerts/polygons, Oklahoma & expandable map tests
│   ├── test_p0_suggestions.py       suggestions stay pending, hijack flagged, approve publishes fresh
│   ├── test_pipeline.py             end-to-end smoke + fail-closed tests
│   ├── test_scam_types.py, test_callback_check.py, test_sender_check.py, test_link_check.py,
│   │   test_fallback_signals.py, test_advisory.py, test_next_steps.py, test_copy_result.py,
│   │   test_scam_archive.py, test_more_examples.py   overnight feature stages
│   ├── test_submittable.py          demo verdicts, unique live IDs, PII prompt safety & offline checks
│   ├── test_m0_scan_all.py          batch scan distribution (5 FLAGGED / 3 PASS / 2 SUSPICIOUS)
│   └── test_m4_permission_gate.py   permission gate allow/block & map popup reflection tests
├── Dockerfile                       container build for IBM Cloud Code Engine
├── .dockerignore                    excludes local logs, git metadata, and planning notes
├── demo_runner.py                   CLI demo (3 scenarios, no Gradio needed)
├── requirements.txt
└── .env.example
```

---

## Key Constraints & Limits

- **Fail-closed & PII-safe:** Any gate error returns `unverified=True` (`score=0`); raw PII never leaves Gate 1.
- **Model cannot upgrade a pin:** Hard policy caps (`<= 30`) and site freshness (`checkin_minutes_ago`) are enforced deterministically in Python code.
- **Simulated prototype data:** The 10 aid sites in `data/sites.json`, report density clusters, and static flood/wind/tornado GeoJSONs are illustrative prototype data (separate from live `api.weather.gov` alerts). Live session reports and site status changes are held in memory.
- **Simulated scam archive:** `data/scam_archive.json` uses fictional 555 numbers and made-up sites. A real deployment would load verified, moderated reports.
- **Safety steps are a summary:** the advisory condenses Ready.gov and links to each source page. Local officials' instructions come first.
- **Not an emergency service:** In an active emergency, call **911**, **211**, or your local emergency management office.

> Demo messages are simulated. Real organisations appear only as verified examples.
