# ReliefGuard: minimum submittable checklist (one file, one prompt)

<!-- BrainID: Claude Opus 5.5 (d02) | Date: 2026-12-08 | Action: Will's "submittable pattern": one checklist Bob reads and reports PASS/FAIL on (engine, interface, IBM connection, demo safety, tests). Folds in F1-F8 from proposed_ReliefGuard_Final_Fixes_2026-12-08.md. SafeHarbor brief features beyond this are tier 3 (out). -->

**Plan:** Bob reads `SUBMITTABLE.md`, fixes until every Tier 1 item passes, then reports a PASS/FAIL table. Whatever passes when Bob's tokens run out is what we submit. Then we make the presentation and video ourselves. I verify with `judge/judge_check.py` and by running the app.

**No cloud deploy needed.** The rules ask for a working prototype shown in the video, not a hosted app. The IBM part is the live watsonx.ai Granite call from your machine, which uses your IBM Cloud API key. Skip Cloud Run.

---

## Drop-in: save as `SUBMITTABLE.md` in the repo root
```markdown
# SUBMITTABLE — definition of done for the final checkpoint

Goal: a prototype a judge can watch work. Core only: no presentation, no new features, no refactors.
Work through Tier 1 in order. Fix only what fails. For each item, run its check and record PASS/FAIL with evidence.
Items already marked done in CHECKPOINT.md are reopened if their check fails here.
Tier 2 only after all of Tier 1 passes. Tier 3 is out of scope.

## Judge-owned expected verdicts (do not edit)
scam_001, scam_002, scam_003, scam_004, coord_002 = SCAM (<=30)
legit_001, legit_002, legit_003 = LIKELY LEGITIMATE (>=61)
coord_001, coord_003 = SUSPICIOUS (31-60)

## TIER 1 — must pass to submit

### A. Engine (core/)
A1 All 10 demo items give the verdict above when run through pipeline.run with DEMO_OFFLINE=1 from the cache.
    How: Gate 1 computes red_flags on the RAW text before strip_pii (personal/untraceable payment such as gmail address, CashApp, Zelle, Venmo, gift card, crypto, wire, "send cash"; +1-900 number; asks for bank details or identity to claim aid; domain_age_days < 30; a verified org's name with a URL that is not its verified domain). Any red flag caps the score at 30, whatever Granite says. The urgency hard floor does not apply when org_verified is true.
A2 Signals say where they came from: "(code) ..." or "(Granite) ...".
A3 Fail closed: any gate error gives UNVERIFIED, never a pass. (Already built; keep the test green.)
A4 Personal data is removed before Granite: the prompt sent to Granite contains no email, phone or name from the input.

### B. IBM connection (watsonx.ai Granite)
B1 New script core/check_granite.py makes ONE live call to ibm/granite-4-h-small on watsonx.ai and prints: model id, a UTC timestamp, the parsed four scores and the response time. Exit 0 on success, 1 on failure.
B2 data/cache/gate2_cache.json holds real Granite outputs for the 10 demo items (re-run core/populate_cache.py once if any entry has gate2_error true or 0.5 defaults). Remove the "live" key.
B3 README states plainly: Gate 2 is IBM Granite on watsonx.ai; the demo replays cached Granite outputs to save tokens; check_granite.py proves the live connection.

### C. Interface (ui/, Gradio)
C1 python -m ui.app starts with no errors.
C2 Resident tab: each different message gets its own result. If pasted text exactly matches a demo item, use that id; otherwise id = "live_" + first 12 hex of sha256(text+url). Never one shared "live" id.
C3 The result card is readable on the dark theme: use the .rg-card class from theme.css; no light #f7f8fa boxes.
C4 Coordinator tab: Scan All fills all 10 rows with score and flag; Approve/Block logs the decision.

### D. Demo safety
D1 DEMO_OFFLINE defaults to "1": no whois or requests.get calls to demo URLs. Fixture domain_age_days and redirects_to come from optional fields in demo_inputs.json (scam_003 domain_age_days 3).
D2 UI footer and README say: "Demo messages are simulated. Real organisations appear only as verified examples." Do not claim all data is fictional.

### E. Tests that check outcomes
E1 tests/test_submittable.py: asserts A1 (10 verdicts), C2 (two different inputs give different ids), A4 (no PII in the Granite prompt) and D1 (no network calls during a Scan All, by patching requests.get and whois to fail).
E2 Full suite passes. Report the count.

## TIER 2 — only after Tier 1 passes (each is independent; stop when tokens run low)
M1 Map always shows: fix pgeocode.Nomicode -> pgeocode.Nominatim; tiles="OpenStreetMap" (CARTO needs a key); add a "zip" field to each demo item; optional ZIP box on the Resident tab; never return an empty map.
M2 Green pins for verified help sites (add lat, lon, need type to verified_orgs.json; pass org_list to build_map). A flagged result names the nearest verified alternative.
M3 Flood zones labelled "Illustrative flood zone (not FEMA data)"; remove unsourced depth/crest figures.
M4 Stale pin: verified sites carry last_checkin; over 6 hours shows grey with "unconfirmed — call before going" (deterministic code).

## TIER 3 — out of scope for this checkpoint
Contributor layer and suggest-a-point form, verification chain replay, Cloud Run or any deploy, new theme work, slides, video, project page.

## Report format (end of session)
| Item | PASS/FAIL | Evidence (command + one line of output) |
Then: files changed, full test count, and the output of `python core/check_granite.py`.
Stop. Do not continue.
```

## The one prompt for Bob
```text
Final checkpoint. Read SUBMITTABLE.md in the repo root. Work through Tier 1 in order and fix only what fails its check. Items marked done in CHECKPOINT.md are reopened if they fail here. Do Tier 2 only after all of Tier 1 passes. No presentation work. At the end, give me the PASS/FAIL table in the report format, the files changed, the full test count and the output of core/check_granite.py. Stop.
```

## What you should see before submitting (your judge view)

| # | You check | Must see |
|---|---|---|
| 1 | `python core/check_granite.py` | Model id, timestamp and four scores: **IBM Granite on watsonx.ai is live** |
| 2 | `python -m ui.app`, Resident tab, paste the scam_002 text | SCAM, readable "(code) CashApp / +1-900" signals |
| 3 | Paste the legit_002 text | LIKELY LEGITIMATE |
| 4 | Paste any new message you make up | A fresh result, not a repeat of the last one |
| 5 | Coordinator tab, Scan All | 10 rows: 5 red, 3 green, 2 amber; Approve/Block logs |
| 6 | `pytest` | All pass, including test_submittable.py |
| 7 | Me: `judge/judge_check.py` | Engine, cache, IDs and offline checks pass |

Rows 1-7 passing = submittable. The map (Tier 2) is a bonus; if it isn't there, we submit without it.

## About the other agent's brief and mockup
- Its idea is the same as ours (ReliefGuard with a map). But it adds **more** features: contributor layer, freshness, the verification chain. With the engine still failing, that's the wrong direction tonight. I kept only the stale pin, as Tier 2 M4, because the brief rightly says it is the moment judges remember.
- **`safeharbor-flash-demo.html` is a static mockup with simulated data.** Use it only as a design reference or a clearly labelled concept slide. Never present it as the working prototype in the video.
- It notes you were **not yet registered on the challenge platform** as of Dec 8. Registration is required, and only you can do it. Do it tonight.
- Pick one name before the video. I suggest ReliefGuard, since Bob's code and the brief both use it.
