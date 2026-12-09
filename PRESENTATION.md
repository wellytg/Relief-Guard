# ReliefGuard — Presentation Assets Guide

> Reference for Track P tasks (P1–P6).
> Read ORCHESTRATION.md first for execution order.
> Deadline: Thursday Dec 10, 5:00 PM ET

---

## Minimum Viable Submission

**You can submit as soon as Wave 2 is complete** (I1–I6 all ✅ in CHECKPOINT.md).
Wave 3 map/theme and these presentation assets improve the demo — they are not blockers.

What the platform requires:
- [ ] Project page filled in (problem statement + AI approach + how Bob was used)
- [ ] ~3-minute video uploaded (YouTube or Vimeo link)
- [ ] Slides attached
- [ ] Working prototype demonstrated in the video

---

## Slide Deck (7 slides)

Use IBM Carbon design language: dark background `#161616`, Carbon colours, IBM Plex Sans font.
Keep text minimal — judges read fast. One idea per slide.

| # | Title | Content |
|---|---|---|
| 1 | **ReliefGuard** | Project name + your name + "AI for Good Challenge" + tagline: "Trust verification for disaster relief — protecting victims, surfacing legitimate aid" |
| 2 | **The Problem** | "Consumers lost $36 million to charity scams in 2025, up 64% from $22 million in 2024." (FTC, via Hearst Television, Nov 2026). One real headline screenshot. One sentence: "Nobody is building the defence from the victim's side." |
| 3 | **Three-Gate Architecture** | The pipeline diagram from PLAN.md, cleaned up. Gate 1 (code) → Gate 2 (Granite) → Gate 3 (code). Highlight: PII stripped at Gate 1, model cannot override policy floor at Gate 3. |
| 4 | **How IBM Bob Was Used** | 3–4 specific screenshots of Bob in action: scaffolding the pipeline, writing the PII stripper, tuning the Granite prompt, building the map. Not "I used Bob to help" — show the actual tool calls. |
| 5 | **Demo** | Two side-by-side screenshots: scam input → 12/100 red + map pin outside flood zone. Legit input → 91/100 green + verified badge. |
| 6 | **Ethics & Design Principles** | Three bullet points: Fail-closed (errors → unverified, never silent pass). PII stripped before AI. Human approval gate before resource dispatch. |
| 7 | **Impact & Next Steps** | Current: US disaster events, 10 demo items. Near-term: SMS input channel, NGO self-registration. Global: EU/global flood zone data. Zero runtime AI cost — deployable by any NGO. |

**Tools:** Google Slides (free) or Canva (free tier). Export as PDF for submission.

---

## Project Page Copy (BeMyApp platform)

Paste these directly into the submission form. Edit to match the final built state.

### Problem Statement (~100 words)

Post-disaster scams exploit the most vulnerable window — when people are displaced, frightened, and moving fast. Fake donation drives, impersonated NGOs, and fraudulent aid requests flood social media within hours of a disaster. The FTC documented hundreds of fraud reports within 72 hours of Hurricane Ian alone. Meanwhile, legitimate small relief operators — university food banks, local mutual aid networks — go unrecognised or are mistakenly flagged as suspicious. There is no tool that defends the victim's side of this problem or surfaces the legitimate operators who serve them.

### AI & Technical Approach (~150 words)

ReliefGuard uses a three-gate trust pipeline. Gate 1 (code only) strips all PII before anything leaves this layer, then extracts structural signals: domain age, URL redirect chains, organisation name matched against a verified relief org registry. Gate 2 (IBM Granite via watsonx.ai) scores semantic signals — urgency pressure language, impersonation patterns, geographic plausibility, and scam template similarity. Gate 3 (code only) assembles a weighted trust score with hard policy floors: any single high-confidence signal caps the score at 30, regardless of other signals. The model cannot override this floor. Gate 2 results are pre-cached for the demo dataset — zero runtime AI cost, zero latency for the user.

IBM Bob was used as the primary development tool throughout: scaffolding the full pipeline architecture, writing the PII anonymisation layer using Microsoft Presidio, tuning the Granite prompt to output structured JSON confidence vectors, and building the Gradio UI with Folium map integration showing claimed locations against FEMA flood zone overlays.

### Impact (~75 words)

ReliefGuard protects residents from scams and surfaces legitimate small relief operators who would otherwise be invisible or mistaken for fraud. The fail-closed design and human-approval gate keep coordinators in control. Built entirely on free, open-source tooling with no runtime API costs, it is deployable by any NGO or local authority with zero infrastructure investment. The architecture is disaster-agnostic — the same pipeline applies to hurricanes, wildfires, earthquakes, or any event that attracts relief fraud.

---

## Video Script (3 minutes)

Record with OBS Studio (free) or Loom. Narrate live. 1080p minimum.
Add auto-captions in YouTube/Loom before submitting.

### 0:00–0:20 — Who you are + the problem

> "I'm a PhD researcher in cyber studies and a former SOC analyst. My background is in how attackers abuse trust systems. Post-disaster scams are a textbook example — fake donation QR codes, impersonated NGOs, fraudulent aid requests. The FTC recorded hundreds of fraud reports within 72 hours of Hurricane Ian. Victims are overloaded and time-pressured. Nobody is building the defence from their side."

### 0:20–0:40 — The real-world need

> "Three people need this tool: a resident who just received a suspicious WhatsApp forward. A volunteer coordinator managing incoming aid requests. And a small food bank trying to prove they're legitimate so their posts don't get ignored. ReliefGuard serves all three."

### 0:40–1:10 — Solution + IBM Bob

> "I built ReliefGuard with IBM Bob as my primary development tool. The core is a three-gate trust pipeline — code strips PII, IBM Granite scores semantic signals, code enforces policy. The model cannot override a hard floor. Here's Bob writing the PII stripper — [show clip]. Here's Bob tuning the Granite prompt — [show clip]. Here's Bob building the map integration — [show clip]."

### 1:10–2:20 — Live demo (70 seconds, the core of the video)

**Input 1 — scam message (15 sec)**
Paste the scam_001 text into the Resident Scanner.
> "This is a fake Hurricane Ian donation drive, based on documented FTC scam patterns."
Score appears: 12/100, red. Signals fire: urgency pressure, unregistered domain, QR mismatch.
Map shows red beacon outside the FEMA flood zone boundary.
> "Score 12. The claimed location is outside the actual flood zone. Red beacon on the map."

**Input 2 — legitimate org (15 sec)**
Paste legit_001 text.
> "This is a university food bank that pre-registered their flood relief operation."
Score appears: 91/100, green. Verified token matched.
Map shows green pin inside flood zone.
> "Score 91. Verified token matched. Green beacon — inside the affected area."

**Input 3 — coordinator batch (40 sec)**
Switch to Coordinator Inbox tab.
> "Now the coordinator view. Five incoming aid requests."
Table loads. Two rows turn red — identical phrasing pattern flagged.
Dispatch blocked on those two. Approve buttons active on the other three.
Map shows all five pins, two red.
> "Two requests share identical phrasing — a known fraud pattern. Dispatch is blocked until a human approves. The other three proceed."

### 2:20–2:45 — Impact + ethics

> "Three design principles I won't compromise on. Fail-closed: any pipeline error returns unverified — never a silent pass. PII is stripped before anything reaches the AI. Human approval is required before any resource is dispatched for low-trust items. This keeps coordinators in control."

### 2:45–3:00 — Close

> "ReliefGuard. Zero runtime AI cost. Deployable by any NGO. Built with IBM Bob and IBM Granite. [Your name], AI for Good Challenge."

---

## Bob-Usage Evidence to Capture (P2 — ongoing)

Take a 10-second screen recording of the Bob chat panel during each of these moments:

| Moment | When it happens |
|---|---|
| Bob scaffolding the repo structure | Wave 0, W0-1 |
| Bob writing the PII stripper (gate1_extractor.py) | Wave 1, Track A |
| Bob writing the Granite prompt (gate2_model.py) | Wave 1, Track B |
| Bob building the Folium map builder (map_builder.py) | Wave 3, D7 |
| Bob fixing a failing test (any) | Whenever it happens |

These clips go in the video at 0:40–1:10. Even a static screenshot of the Bob chat with tool calls visible works.

---

## Submission Checklist

```
[ ] Video uploaded to YouTube/Vimeo (unlisted is fine), link ready
[ ] Slides exported as PDF
[ ] Project page copy pasted into BeMyApp form
[ ] GitHub repo URL ready (make it public before submitting)
[ ] All three sections on BeMyApp form filled: problem, approach, impact
[ ] Submit before 5:00 PM ET Thursday Dec 10 — give yourself 2 hours buffer
```
