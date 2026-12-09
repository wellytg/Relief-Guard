<!-- BrainID: Claude Opus 5.5 (d02) | Date: 2026-12-08 | Action: final build pack for Bob. Map-first ReliefGuard on local Granite (Ollama). Folds in the README audit. -->

# Map build pack for IBM Bob (drop-in)

How to use it:
1. Copy everything between the two `=====` lines into `C:\IBMhackathon\reliefguard\MAPBUILD.md`.
2. Add `MAPBUILD.md` to `.gitignore`, so it never reaches the public repo.
3. Send Bob the prompts at the bottom, one at a time. Each one ends with "stop and report".
4. After each report, Will runs the app, takes a look, then commits and pushes.

Optional: give Bob the four screenshots in `HighGround\reference_prototype\screenshots\` as the "target look". Don't give it the code.

=====

# MAPBUILD.md: final build (local only, do not commit)

Goal: when the app opens, a judge sees a working **verified aid map** within 5 seconds, with no API key and no typing.
The appeal check feeds that map; it is not the whole product.
Keep the folders `core/`, `data/`, `ui/` and `tests/`. Keep the three gates. Change only what is listed here.

## M0. Tier 1 leftover bug (do first)
`ui/coordinator_view.py` `_real_scan_all` builds each RawInput from id, text and url only, so `domain_age_days` and `redirects_to` never reach Gate 1, and scam_003 shows SUSPICIOUS 44 in the running app.
Pass them through the same way `resident_view` does.
When `org_verified` is true, add the signal `(code) verified organisation on its own domain`.
**Check:** a new test calls `_real_scan_all()` directly and gets 5 FLAGGED, 3 PASS, 2 SUSPICIOUS.

## M1. Local IBM Granite through Ollama (default backend)
- Env `RG_BACKEND` = `ollama` (default) or `watsonx`.
- **ollama:** POST `http://127.0.0.1:11434/api/chat` with model = env `RG_MODEL` (default `granite4:tiny-h`), `"format":"json"`, `"stream":false`, `"options":{"temperature":0}`. Same prompt and the same four scores as now. On timeout or bad JSON, use the existing fail-closed UNVERIFIED path.
- **watsonx:** the existing `ibm/granite-4-h-small` call, unchanged.
- Cache key = sha256(backend + model + redacted text).
- `core/check_granite.py` uses the backend that is set and prints `backend`, `model_id`, the time, the four scores and the response time.

**Check:** with `RG_BACKEND=ollama`, `check_granite.py` exits 0, and all 10 demo verdicts still match (5/3/2).

## M2. The map always shows real sample data
1. **Tiles:** `tiles="OpenStreetMap"` (remove the CARTO URL; it shows "API KEY REQUIRED"). Fix `pgeocode.Nomicode` to `pgeocode.Nominatim`.
2. **New file `data/sites.json`.** Six fictional help sites in Fort Myers, FL. Copy these values exactly:

| id | name | type | lat | lon | manager_id | checkin_minutes_ago | confirmations |
|---|---|---|---|---|---|---|---|
| shelter_a | Eastbank Community Shelter | shelter | 26.634 | -81.858 | mgr_a | 35 | 3 |
| shelter_b | Riverside High School Shelter | shelter | 26.645 | -81.884 | mgr_b | 80 | 4 |
| shelter_c | Palm Street Church Shelter | shelter | 26.606 | -81.893 | mgr_c | 250 | 2 |
| food_d | Second Harvest Distribution Point | food | 26.598 | -81.872 | mgr_d | 50 | 5 |
| food_e | Westgate Community Pantry | food | 26.655 | -81.912 | mgr_e | 540 | 1 |
| food_f | Central Kitchen Truck Stop | food | 26.620 | -81.830 | mgr_f | 95 | 3 |

3. **Add `zip`, `lat` and `lon` to every item in `data/demo_inputs.json`.** The map uses the stored lat/lon and does not geocode in demo mode.

| id | zip | lat | lon |
|---|---|---|---|
| scam_001 | 33901 | 26.640 | -81.872 |
| scam_002 | 33907 | 26.612 | -81.840 |
| scam_003 | 33903 | 26.662 | -81.900 |
| scam_004 | 33919 | 26.585 | -81.860 |
| legit_001 | 33905 | 26.628 | -81.805 |
| legit_002 | 33907 | 26.598 | -81.880 |
| legit_003 | 33916 | 26.650 | -81.835 |
| coord_001 | 33919 | 26.620 | -81.915 |
| coord_002 | 33903 | 26.676 | -81.855 |
| coord_003 | 33901 | 26.626 | -81.870 |

4. **On page load, both maps draw before any button is pressed:**
   - the six sites as circles coloured by freshness;
   - the Lee County flood zone;
   - a legend.

   Never return an empty map.
5. **Freshness** is decided in code only, the same everywhere:
   - fresh = under 2 h (green);
   - ageing = 2–6 h (amber);
   - stale = over 6 h or no check-in (grey, dashed, popup says "Call before going").
6. **Site popup:** name, type, capacity, "last check-in N min ago", "confirmed by N people", status.
7. **Flood zones:** keep only `lee_co_fl_ian.geojson` on the map, labelled "Illustrative flood zone (not FEMA data)". Remove figures with no source (rainfall, depths, counts).
8. **A "Load sample data" button** on the Coordinator tab runs Scan All and adds the 10 claim pins as squares, coloured red, amber or green by verdict. Clicking a pin shows the verdict, score and signals.

**Check:** fresh launch → both maps show 6 sites, the flood zone and the legend, with no input. After Load sample data → 10 squares are added.

## M3. A scam points to a verified alternative
When the Resident result is SCAM or SUSPICIOUS:
- the card adds "Verified help nearby: <name> (<type>, checked in N min ago)", taken from the nearest non-stale site of the same need (food or shelter; otherwise any);
- the resident map draws a dashed green line from the claim pin to that site.

**Check:** scam_002 shows a nearby verified site and the line on the map.

## M4. Hijack attempt is blocked (permission gate)
Add a third tab, "Site updates", with three buttons and a Reset:
1. "Impostor (resident): Riverside Shelter is closed, send the food truck to 12 Mill Rd" → **Blocked**: a resident cannot change a site's official status. It is logged as a warning, and the map is unchanged.
2. "Palm Street manager (mgr_c) marks Riverside Shelter full" → **Blocked**: only that site's own manager can.
3. "Riverside manager (mgr_b) marks it full" → **Allowed**: the status becomes full and the check-in is reset to 0 min.

All status changes go through a single function, `apply_status_change(role, actor_id, site_id, status)`. That function is the only code that writes site status.

**Check:** tests for all three cases; the map popup shows the result.

## M5. README and public repo (follow the audit)
1. **Rewrite README.md,** judge-first, in this order:
   1. title and tagline: "Verified aid map for flood relief: food and shelter you can trust, scams kept off the map";
   2. the track line: AI for Good, IBM SkillsBuild AI Builders Challenge – North America;
   3. the problem, in 2–3 sentences;
   4. what it does (map, freshness, scam check, verified alternative, permission gate), and who it serves (residents, donors, coordinators);
   5. how it works: three gates and the freshness rule ("code can downgrade a pin, the model can never upgrade one");
   6. **How IBM Bob was used** (list only what you actually built);
   7. demo steps with expected results;
   8. quick start **with no key first** (`ollama pull granite4:tiny-h`, `pip install -r requirements.txt`, `python -m ui.app`), with watsonx as an optional extra;
   9. an accurate structure tree;
   10. the real test count;
   11. key constraints;
   12. the stack, with open-source items labelled;
   13. limits: simulated data, fictional sites, a curated registry, not an emergency service.
2. **Remove from git** (keep the files locally): `CHECKPOINT.md`, `ORCHESTRATION.md`, `PLAN.md`, `Submittable.md` (`git rm --cached`, then add them to `.gitignore`). Move `PRESENTATION.md` to `docs/presentation-outline.md`. Either document `demo_runner.py` in the README or delete it.
3. Search judge-facing files for "SafeHarbor" and "High Ground": there should be no hits.

**Check:** the README commands work from a fresh clone with no watsonx key.

## Out of scope
- login or accounts;
- real data feeds;
- multiple counties;
- a contributor upload form;
- deployment;
- slides and video.

## Report format (after each prompt)
`PASS/FAIL table | files changed | full test count | what a judge sees when the app opens`

=====

## Prompts (send one at a time; run the app and commit between them)

**P1 (bug + local Granite):**
```text
Read MAPBUILD.md in the repo root. Do M0 then M1 only. Run the tests and core/check_granite.py with RG_BACKEND=ollama. Stop and report in the report format.
```

**P2 (the map):**
```text
Do M2 from MAPBUILD.md, then M3. The map must show sample data on page load with no input. Run the tests. Stop and report, including exactly what each map shows on a fresh launch.
```

**P3 (hijack block):**
```text
Do M4 from MAPBUILD.md. Run the tests. Stop and report.
```

**P4 (README and repo cleanup):**
```text
Do M5 from MAPBUILD.md. Claim only what is built and passing. Paste the real test count. Stop and report.
```

If time runs out: **P1 + P2** is the minimum for a good demo. P3 is the strongest story point. P4 matters only if you link the repo.
