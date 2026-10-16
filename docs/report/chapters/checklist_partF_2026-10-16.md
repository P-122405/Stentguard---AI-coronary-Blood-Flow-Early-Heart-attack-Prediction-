# Checklist — Part F update (16 October 2026)

Every number that is new or changed in the report on 16 October 2026, with its source. Numbers that did not change are in the earlier checklists, which were corrected in place where they were stale (routes, seeded patients, Fig. 4.4, the 0.0223 trend rate, the 24.60 s banner).

| Where | Value | Source |
|---|---|---|
| Ch. 1, 3, 10, abstract | 1,739 Python tests, all passed | Table 7.1: per-folder pytest runs on 16 October 2026 (171, 387, 304, 824, 50, 2) |
| Ch. 1, 3, 9, 10, abstract | 466 frontend tests in 34 files, all passed | Vitest run, 16 October 2026 |
| Ch. 3, 4 | 39 routes: 37 HTTP, 2 WebSocket | OpenAPI schema (37 HTTP operations) and `@router.websocket` in `backend/app/api/` (simulation, ward) |
| Ch. 3, 4 | Seven seeded patients, A to G | `scripts/seed_demo_patients.py` (`DEMO_PATIENTS`) |
| Ch. 3 | NFR11 accessibility; WCAG AA | axe scans of `capture.ts` and `ward-capture.ts` (0 serious, 0 critical); the WCAG level named is the one the brief sets |
| Ch. 4 | 12 router modules | `backend/app/api/*.py` (12 files, excluding `__init__.py`) |
| Ch. 4, 6 | Ward tick 0.25 s; viewer timeout 60 s; sparkline 60 s | `backend/app/services/ward.py` (`WARD_TICK_S`, `WARD_IDLE_TIMEOUT_S`, `SPARKLINE_WINDOW_S`) |
| Ch. 5 | Blood-flow time factor 10; 160 particles; lateral limit 0.8 | `frontend/src/viz/bloodFlow.ts` (`FLOW_TIME_SCALE`, `PARTICLE_COUNT`, `MAX_LATERAL`) |
| Ch. 5 | Silence 120 s; repeat tone 1.5 s | `frontend/src/alarms/alarmRules.ts` (`SILENCE_DURATION_MS`); `alarmSound.ts` (`URGENT_REPEAT_MS`) |
| Ch. 5 | Batch tick 50 ms | `backend/app/services/ml_batch.py` (`WARD_ML_TICK_S`) |
| Ch. 6 | Listings 6.12–6.14 | excerpts from `ml_batch.py`, `simulation_stream.py` (`SessionRunner`), `ward.py` (`AlarmEngine.update`) |
| Ch. 8 | Patient A companion: 92.2 % lumen, 1.03×, healthy 89.0 % | `fig_02b` (16 October 2026) |
| Ch. 8 | Patient D companion at 5 s: 4.85×, lumen 19.4 %, velocity 5.17×, moderate 100 % | `fig_03b` (16 October 2026) |
| Ch. 8 | Patient E 00:11: 8.5 %, healthy 71.3 %, lumen 83.7 % | `fig_04b` |
| Ch. 8 | Patient E 00:31: 12.0 %, healthy 67.7 % | `fig_05b` |
| Ch. 8 | Banner at 00:30 capture: 24.60 s (reference 24.65 s) | `fig_05` banner text |
| Ch. 8 | Patient E 01:21: 52.3 %, lumen 22.7 %, ratio 3.75, moderate 99.7 %, trend +0.1228/s | `fig_06b` |
| Ch. 8 | Second banner: 77.40 s | `fig_06` banner text |
| Ch. 8 | Patient E 02:02: 60.0 %, ratio 6.71, lumen 16.0 %, moderate 100 %, trend +0.0223/s | `fig_07b` |
| Ch. 8, 10 | Ward timeline, 300 s reference run: B 0.39, C 0.40, D 0.41 (critical); G warning 8.98; E warning 24.79; F warning 46.35; G critical 57.61 (warning cleared 57.60); D critical acknowledged 61.44; E critical 77.59 (warning cleared 77.58); all cleared 300.86 to 300.90 s | `docs/report/measurements/ward_reference_300s.json` (`alarm_timeline`), written by `ward_reference_run.py` on 16 October 2026 |
| Ch. 8, 10 | Ward timeline (measured, 120 s run 16 October): D 0.49; B 0.48; C 0.49; G 8.93; E 25.02; F 46.62; G critical 57.79; E critical 77.75; all cleared 120.8–120.9 s | events table, `ward_alarm_*` rows, measured from `started_at` of the run |
| Ch. 8 | Load before batching: CPU 121.1 % and 107.3 %; windows 97–103 and 145; mean gap 1.12–1.20 s and 0.80–0.81 s; longest 2.11 s and 1.52 s | `ward_measure_120s_baseline.json`, `ward_measure_120s_baseline_run2.json` |
| Ch. 8, 10 | Load after batching: CPU 66.0 % and 43.3 %; windows 146; mean gap 0.80 s; longest 1.18 s and 1.20 s | `ward_measure_120s_batched.json`, `ward_measure_120s_batched_run2.json` |
| Ch. 8 | Patient E reference times 24.65 s and 77.40 s; live runs differ by about one 0.04 s frame (the capture read 24.60 s, 0.05 s away) | Table 8.6 (13 October run); banner text of the 16 October capture |
| Ch. 7 | Layout check and axe: 7 single-patient screens, 0 violations; ward 4 screens, 0 violations | `scripts/ui/capture.ts --axe true` and `ward-capture.ts`, 16 October 2026 |
| Ch. 7 | Tests named in Table 7.3 (W1–W3, M2–M5, F2) | test files, run 16 October 2026 |
| Ch. 9 | Ward load measured for seven patients only | Section 8.4.3 |
| App. D | Measurement files `docs/report/measurements/ward_measure_120s*.{py,json}` | copied from the runs of 16 October 2026 |

Open items:

- The reference ward timeline is now the saved 300 s run (`ward_reference_300s.json`); the brief's values are no longer used.
- The batching before-and-after comparison rests on two runs per version. The before runs disagree on skipped windows (97–103 against 145 per patient), so the gap comparison holds only for run 1 and is stated that way in the report.
