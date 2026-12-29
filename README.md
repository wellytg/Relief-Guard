<p align="center">
  <img src="assets/logo-192.png" width="96" alt="ReliefGuard shield logo" />
</p>

<h1 align="center">ReliefGuard</h1>

<p align="center"><b>The friend you can ask in a disaster: is this message a scam, and where is real help?</b></p>

<p align="center">
  <a href="https://relief-guard-app.2i526jq0pirj.us-south.codeengine.appdomain.cloud/"><img src="https://img.shields.io/badge/live_demo-IBM_Cloud_Code_Engine-0f62fe?style=flat-square" alt="Live demo" /></a>
  <a href="https://youtu.be/hi6GXil3gSs"><img src="https://img.shields.io/badge/demo_video-YouTube_3%3A46-ff0000?style=flat-square" alt="Demo video" /></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/licence-MIT-17130C?style=flat-square" alt="Licence: MIT" /></a>
  <img src="https://img.shields.io/badge/python-3.11%2B-2F6F9E?style=flat-square" alt="Python 3.11+" />
  <img src="https://img.shields.io/badge/Gradio-6-F97316?style=flat-square" alt="Gradio 6" />
  <img src="https://img.shields.io/badge/IBM_Granite-4.0-0f62fe?style=flat-square" alt="IBM Granite 4.0" />
  <img src="https://img.shields.io/badge/watsonx.ai-runtime-8a3ffc?style=flat-square" alt="watsonx.ai" />
  <img src="https://img.shields.io/badge/IBM_Cloud-Code_Engine-1192e8?style=flat-square" alt="IBM Cloud Code Engine" />
  <img src="https://img.shields.io/badge/Presidio-PII_removal-24a148?style=flat-square" alt="Microsoft Presidio" />
  <img src="https://img.shields.io/badge/Ollama-local_Granite-525252?style=flat-square" alt="Ollama" />
  <img src="https://img.shields.io/badge/tests-333_passed-24a148?style=flat-square" alt="333 tests passed" />
</p>

<p align="center">
  <img src="assets/hero-map.webp" width="420" alt="Illustration: a verified aid map with alert zones, verified shelters and a trust score" />
</p>

## Submission

| | |
|---|---|
| **Live app** | https://relief-guard-app.2i526jq0pirj.us-south.codeengine.appdomain.cloud/ |
| **Deck (PDF)** | [docs/deck/ReliefGuard_Deck.pdf](docs/deck/ReliefGuard_Deck.pdf) |
| **Demo video** | https://youtu.be/hi6GXil3gSs (3:46) |

## See it in action

| Verified help near ZIP 33901 | Coordinator feed |
|---|---|
| ![Aid map of Fort Myers for ZIP 33901: illustrative flood and wind zones, verified shelters and food sites coloured by how recently they were checked, and a community report heatmap](docs/images/map_zip_33901.png) | ![Coordinator view: counts of flagged, suspicious and legitimate messages, the threat inbox, a claim inspector showing a scam scored 30 out of 100, and scanned claims on the map](docs/images/coordinator_feed.png) |
| *The aid map for ZIP 33901. Green sites were checked in the last 2 hours.* | *Coordinators see every scanned message, its score and its place on the map.* |

| A scam message | A verified organisation |
|---|---|
| ![Scam verdict: a red banner says don't reply or pay and names the nearest verified shelter, then the result card shows SCAM, score 30 out of 100](docs/images/verdict_scam.png) | ![Legitimate verdict: a green banner says the message matches a verified organisation and names the nearest verified shelter, then the result card shows LIKELY LEGITIMATE, score 100 out of 100](docs/images/verdict_legit.png) |
| *A scam scores 30. The verified help is shown first.* | *A verified organisation scores 100, with the same help in the same place.* |

![IBM Bob in VS Code with the ReliefGuard orchestration guide open: build order in waves, with each task checked off in CHECKPOINT.md](docs/images/ibm_bob_plan.png)

*IBM Bob planned the build. This is the orchestration guide it worked from.*

*All data in these images is simulated. Phone numbers are fictional 555 numbers.*

## Submission overview

- **Challenge:** IBM SkillsBuild AI Builders Challenge, North America · Track: **AI for Good**.
- **Result:** submitted December 2026; did not place.
- **Demo video (3:46):** https://youtu.be/hi6GXil3gSs
- **Live demo:** https://relief-guard-app.2i526jq0pirj.us-south.codeengine.appdomain.cloud/
  - All demo messages, sites and reported scams are **simulated**, and phone numbers are fictional 555 numbers.
  - The first visit after a quiet spell can take up to a minute while the app wakes up.
- **IBM AI at runtime:** IBM Granite `ibm/granite-4-h-small` on **watsonx.ai** (online); `granite4:tiny-h` on Ollama (local, no key).
- **Built with:** IBM Bob (plan and first build), IBM Granite (later code changes), and Claude (prompts, review, tests, text). Claude and ChatGPT helped draft the presentation slides. See [Built with IBM Bob and Granite](#built-with-ibm-bob-and-granite).
- **Health check:** `GET /health` returns which PII model and which Granite backend are live, for example `PII: large model | Granite: watsonx OK, checked 22:42`. The time is UTC.

## The problem

When a flood, hurricane or tornado hits, the scam texts arrive with it:
- a "FEMA help line" asking you to confirm payment details;
- a Red Cross link that is one letter off;
- a roofer who wants a deposit by Zelle;
- a "shelter is full, pay to register elsewhere" message.

People who are scared and rushed can't tell which messages and shelters are real. Most of them have no one to ask.

**ReliefGuard is that someone.** Paste the message and it tells you, in plain words, whether it looks like a scam and why, and what to do next. It also shows the verified help nearest you.

## Screenshots

| Find verified help by ZIP | Check a message |
|---|---|
| ![Aid map: ZIP search, weather status, nearest shelter and food centre, layered map](docs/screenshots/aid-map.png) | ![Scam check: verified help nearby, SCAM 30, scam types, what to do next, check matrix](docs/screenshots/scam-check.png) |

![Footer status line: PII large model, Granite watsonx OK, with a Re-check button](docs/screenshots/status-footer.png)

*Screenshots are from the live app on IBM Cloud Code Engine, with Granite on watsonx. The data is simulated.*

## What it does

- **Find help first:** enter a US ZIP code to see:
  - live National Weather Service alerts;
  - the nearest open shelters and food centres, in miles, with directions;
  - how long ago each site last checked in.

  Sites more than 30 miles away fall back to 211, FEMA and the Red Cross.
- **Check a message or link:** you get:
  - a verdict: **SCAM**, **SUSPICIOUS** or **LIKELY LEGITIMATE**;
  - the scam types found, each with one plain next step;
  - links to report it to the FTC and the DOJ National Center for Disaster Fraud;
  - one-click copy to send to family.
- **Point to verified help:** a flagged message points you to the nearest verified site, so you're never left with only "don't".
- **"What do I do now?":** official Ready.gov steps for eight disaster types. Ask in your own words, and Granite answers in up to five plain sentences using only those steps. Code filters its links to official sites.
- **Coordinator tools:**
  - a threat feed;
  - Approve and Block;
  - a permission gate for shelter status, so an impostor can't mark a real shelter "closed";
  - a moderation queue for suggested sites that flags hijack attempts.
- **API for other services:** one JSON endpoint, `/check_message`, gives the same verdict to chatbots, other sites or an SMS gateway. See [docs/ADD_ONS.md](docs/ADD_ONS.md).

## How it works

Every message passes through three gates. Code decides; the model only advises.

```mermaid
%%{init: {"flowchart": {"htmlLabels": false}} }%%
flowchart TD
    A["Message + optional link and ZIP"] --> G1
    G1["GATE 1 · code<br/>Strips personal details<br/>Checks links and phone numbers<br/>Checks the organisation<br/>Flags risky payments"]
    G1 -->|"personal details removed"| G2
    G2["GATE 2 · IBM Granite<br/>Reads the message for<br/>pressure and impersonation<br/>Explains why"]
    G2 --> G3
    G3["GATE 3 · code<br/>Scores it 0 to 100<br/>Red flag = capped at 30<br/>Model can't override<br/>the safety floor"]
    G3 --> V["Verdict + next steps<br/>+ verified help nearby"]
    G1 -.->|any error| U["UNVERIFIED<br/>fail closed"]
    G2 -.->|any error| U
    G3 -.->|any error| U
```

<details>
<summary>Original plan from the IBM Bob planning phase (PLAN.md)</summary>

This is the pipeline as first planned, copied from [PLAN.md](PLAN.md). The shipped version differs in two ways:
- Gate 1's code red flags also trigger the score cap.
- Live messages are cached by a hash of their cleaned text.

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

</details>

### Gate 3 scoring

Gate 3 starts from a weighted score:

| Signal | Weight |
|---|---|
| Urgency pressure (reversed) | 20 |
| Impersonation (reversed) | 25 |
| Location doesn't fit (reversed) | 15 |
| Matches a scam template (reversed) | 20 |
| Verified organisation | 20 |

Then it applies the safety floor. The score is capped at 30 if either of these is true:
- **Gate 1 found a red flag:**
  - a personal or untraceable payment (Zelle, Cash App, gift cards, crypto, wire);
  - a +1-900 number;
  - a request for bank or ID details;
  - a look-alike or bare-IP link;
  - a match in the reported-scam archive.
- **Granite rates any one signal above 0.85.** The urgency signal is skipped when the organisation is verified.

The verdict bands are 0–30 SCAM, 31–60 SUSPICIOUS and 61–100 LIKELY LEGITIMATE. Each check is written to a PII-free audit log.

## Tech stack

| Layer | Technology | Role |
|---|---|---|
| AI model, online | **IBM Granite** `ibm/granite-4-h-small` on **watsonx.ai** | Gate 2 risk reading and explanation; "What do I do now?" answers |
| AI model, local | **IBM Granite** `granite4:tiny-h` on **Ollama** | The same role with no key or cost; the default for local runs |
| Hosting | **IBM Cloud Code Engine** | Runs the container built from this repo's `Dockerfile` |
| Web app | **Gradio 6** on FastAPI and uvicorn, IBM Carbon dark theme | The UI, `/check_message` API and `/health` |
| Personal data removal | **Microsoft Presidio** with spaCy `en_core_web_lg` (falls back to `sm`, then regex) | Strips names, emails and phone numbers before any model call |
| Map | Folium and OpenStreetMap | Verified sites, hazard overlays and report heatmap |
| Weather | National Weather Service API (`api.weather.gov`) | Live alerts and alert areas, with no key |
| Link checks | `requests`, `python-whois`, `tldextract` | Redirects, domain age, look-alike hosts; refuses private network addresses |
| ZIP lookup | `pgeocode`, with Nominatim as fallback | Offline ZIP-to-location |
| Tests | `pytest` | 333 tests. 3 need Granite running (Ollama or watsonx.ai); the rest run offline |

## Quick start

### Local (no API key)

```bash
ollama pull granite4:tiny-h
pip install -r requirements-dev.txt
python -m spacy download en_core_web_lg     # optional; otherwise sm, then regex
python -m ui.app                            # http://127.0.0.1:7860
```

Set `GRADIO_SERVER_PORT=7865` if port 7860 is busy. To run the tests:

```bash
pytest -q                                   # 333 passed, 10 skipped (live watsonx checks), with Ollama running
```

### IBM Cloud Code Engine with watsonx.ai

1. **In watsonx.ai:**
   - Create a project and associate a watsonx.ai Runtime service with it.
   - Copy the project ID from Manage → General.
   - Create an IBM Cloud API key.
2. **In Code Engine,** create an application from this repository. It builds the `Dockerfile`. Then set:
   - **Port** `8080`.
   - **Memory:** at least **2 GB**, because the large PII model uses about 1–1.2 GB; 4 GB gives headroom.
   - **Min instances:** `1` avoids cold starts; `0` saves cost.
3. **Environment variables:**

   | Name | Value |
   |---|---|
   | `RG_BACKEND` | `watsonx` |
   | `WATSONX_URL` | `https://us-south.ml.cloud.ibm.com` (match your project's region) |
   | `WATSONX_PROJECT_ID` | your project ID |
   | `WATSONX_API_KEY` | your API key, **stored as a Code Engine secret**, never in the repo |
   | `GRADIO_SERVER_NAME` | `0.0.0.0` |

4. **Check it:** open `/health` after deploying. It should read `Granite: watsonx OK`. If it says `FAILED`, it gives the reason: key missing, key invalid, project or model not found, unreachable, or quota. The **Re-check** button in the footer runs the check again.

## Privacy

- **Personal details are removed before the model sees anything.** Presidio and regex strip names, emails and phone numbers. Granite only gets the cleaned text, the link's domain and, if given, a ZIP code.
- **Your message text isn't stored.** Your question and your "is the sender in your contacts?" answer aren't stored either. What is kept:
  - the audit log: an ID, the score and the signal labels;
  - the Granite cache: the scores and Granite's one-line explanation, keyed by a hash of the cleaned text, so a repeat check doesn't call the model again.
- **Location stays at ZIP level.** There are no accounts, no tracking and no GPS.
- **The watsonx key is never shown or logged.** The `/health` check reports only the outcome.
- **The data is simulated.** Demo messages, aid sites and the reported-scam archive are fictional. Real organisations appear only as verified examples.
- **It isn't an emergency service.** In an emergency, call **911**. For local help, call **211**.

## What's next

ReliefGuard is live today on IBM Cloud Code Engine, with IBM Granite on watsonx checking messages and no personal data kept. Next, we'll make it reach more people and know more about where they are:
- text and WhatsApp access for people without data;
- Spanish, then Haitian Creole and Vietnamese;
- area-aware advice built from county alerts and the nearest open shelter;
- live shelter data from partner agencies;
- a live map that updates as you pan and zoom;
- a moderated, shared scam-report database that helps coordinators see which scams are hitting their county.

## Built with IBM Bob and Granite

The table says which tool did what. Each pull request logs this per change.

| Tool | What it did |
|---|---|
| **IBM Bob** | **Planned the project:** the brainstorm, the pivot from a food-bank finder to disaster scams, and the build plan in `PLAN.md`, including the three-gate pipeline above.<br>**Built the first version:** the three gates (`core/gate1_extractor.py`, `core/gate2_model.py`, `core/gate3_scorer.py`), the Ollama and watsonx.ai backends, the permission gate (`apply_status_change()`), the map, `core/check_granite.py` and the core `pytest` suite. |
| **IBM Granite** (`granite4:small-h` and `granite4:tiny-h`, run locally through Ollama) | After Bob's tokens ran out, the challenge mentors approved IBM Granite for the remaining work. Granite wrote the code for every later change from written prompts:<br>• the suggestion queue and last check-in display;<br>• scam types and next steps, callback and link checks, the scam archive and "What do I do now?";<br>• the example picker, the smaller and full model images, the watsonx self-check and `/health`;<br>• the accessibility changes. |
| **Claude** (Anthropic, via Claude Code) | **Granite's prompts:** wrote them and reviewed each result, sending Granite back when it was wrong.<br>**Tests:** wrote the acceptance tests.<br>**Text:** wrote the Ready.gov summary, the scam-advice wording, the simulated archive, the example messages and **the prose of this README**.<br>**By hand:** made the Dockerfile and requirements edits, plus a few small repairs, each logged as Claude's. |
| **ChatGPT** (OpenAI) | Helped draft the presentation slides, alongside Claude. |
| **Wellington (Will) Gwavava** | Chose the problem, made every product decision, tested the app, and deployed it on IBM Cloud. |

## Repository structure

```
core/        gate1_extractor, gate2_model, gate3_scorer, pipeline (the three gates)
             scam_types, callback_check, link_check, sender_check, scam_archive, input_check
             advisory ("What do I do now?"), public_api (/check_message)
             watsonx_check, runtime_status (/health and footer), check_granite, populate_cache
ui/          app (entry point, /health), resident_view, coordinator_view, suggest_view,
             site_manager, suggestions, map_builder, weather_feed, flood_zones, geocoder, theme.css
data/        demo inputs, simulated sites and archive, verified_orgs, flood-zone overlays, Granite cache
tests/       333 tests (gates, pipeline, UI rendering, checks, deployment image)
docs/        ADD_ONS.md (API and embedding), screenshots/
PLAN.md      original build plan from the IBM Bob planning phase
Dockerfile   container for IBM Cloud Code Engine
```

## Known limits

- **Prototype data:** the 10 aid sites, report clusters and flood, wind and tornado overlays are illustrative. Live NWS alerts are real.
- **Scores are a guide:** a real message can be marked SUSPICIOUS, and a new scam pattern can slip past. The advice always says to check through official channels.
- **Rules and wording are English only.**
- **Phone layout:** on a 375 px phone screen the page currently scrolls sideways; a mobile layout pass is planned.
- **Cold starts:** with min instances at 0, the first visit can take up to a minute.

---

Licence: [MIT](LICENSE) © 2026 Wellington Gwavava. Map data © OpenStreetMap contributors. Weather data from the US National Weather Service (public domain).
