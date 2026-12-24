# Dynamic risk rule (rule-v1): a documented rule, not a trained forecast

File: `config/risk_rule.json` (all numbers are configurable). Code: `api/app/risk.py`. Tests: `tests/test_risk_rule.py`.

## Why a rule and not a forecast
A rainfall-triggered forecast has to be validated against **dated** landslides. Murree has 0 human-verified
dated sites so far, and the dated news reports give only settlement-level places (n = 5).
That is not enough to fit or validate anything. So the app combines a static susceptibility class
with a simple, transparent rain rule, and says so on the map ("Experimental, not validated for Murree").

## The rule
1. **Static class** of each ≤100 m road segment, from its susceptibility *s* (0–1):
   green < 0.25 ≤ yellow < 0.50 ≤ orange < 0.75 ≤ red.
   *s* = the 90th percentile, within a 60 m-wide corridor, of the XGBoost regional susceptibility score
   (or of the slope rule `clip((slope_p90 − 15)/30, 0, 1)` when no model is installed).
2. **Rain bump**, from Open-Meteo at the nearest 0.05° cell. The window is the past 72 h plus the next 24 h:
   * +2 if total ≥ 100 mm or any hour ≥ 20 mm
   * +1 if total ≥ 50 mm or any hour ≥ 10 mm
3. **Combine:** level = static + bump, capped at red. A green segment gets at most +1 (yellow), so gentle
   ground is never raised to orange or red by rain alone.
4. **Closures** entered by an admin (with a source) override everything and are shown dashed black.
5. **Auto-alert proposal:** when ≥ 1 km of road reaches red, a *draft* alert is proposed.
   A human admin must approve it before it is sent.

## Sanity check against CHIRPS v3 (n = 5, not a validation)
`ml/scripts/chirps_event_rain.py` → `results/chirps_event_rain.csv`

| Report | Date (accuracy) | 3-day mm | 7-day mm | 14-day mm | Bump the rule would give |
|---|---|---|---|---|---|
| N03 Salgran | 2025-07-17 (day) | 145.2 | 167.1 | 332.8 | +2 |
| N07 Jhika Gali | 2026-07-22 (week) | 94.3 | 155.2 | 218.6 | +1 |
| N04 Aliot | 2024-04-30 (week) | 47.3 | 88.6 | n/a | 0 |
| N08 Jhika Gali | 2026-04-09 (month) | 1.9 | 89.0 | 208.0 | 0 |
| N01 Dariyagali Rd | 2026-04-12 (day) | 0.0 | 2.0 | n/a | 0 |

What this suggests (for the team to decide, **not** applied automatically):
- The two monsoon events would have been raised. Both spring events (N04, N08) had little rain in the
  last 3 days but about 89 mm in the last 7 days. A longer **antecedent-rain** term (for example 7-day total)
  may matter in Murree. With 5 events, picking a threshold would be fitting noise, so rule-v1 is unchanged.
- N01 had almost no rain in the 7 days before the report date, although the news report mentions rain. Either the
  failure came later after the late-March/early-April rain (N08's 14-day total is 208 mm), or the date or rain
  attribution in the report is loose. News dates are approximate.
- CHIRPS daily values are disaggregated from pentads, so 1–3-day totals are rough.

## How to change it
Edit `config/risk_rule.json`, bump `version`, restart the API, and record the reason in PROGRESS.md.
Once ≥ 30 verified, dated Murree sites exist, replace the thresholds with ones chosen on a training subset
and tested on held-out events.
