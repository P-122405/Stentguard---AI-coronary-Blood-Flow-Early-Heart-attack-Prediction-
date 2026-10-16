# Chapter 7 — Testing

This chapter describes how the system was tested, how many tests there are and what each one covers, and what was observed in the verification runs made for this report. The counts in Section 7.2 come from the final run of every test folder on 16 October 2026. The results in Section 7.3 come from runs made on that day and, where marked, on 13 October 2026. Each run is described with what was measured.

## 7.1 Testing strategy

The tests follow the layers of the system. The simulation, dataset and machine-learning packages each have their own test directory, and the backend has a directory of contract tests for its routes and services, which exercise the application through the same in-process client that a browser would use. A further directory holds integration tests, which send a full scenario through the real application without mocks: start, stream, classify, read metrics and stop. The frontend tests sit beside the components and hooks they test.

The tools are standard for each layer. Backend tests use pytest, with pytest-asyncio for asynchronous code, the HTTP client from httpx in test mode, and hypothesis for property-based checks. Frontend tests use Vitest with Testing Library, which renders each component as a user would meet it, and jsdom as the simulated browser environment.

The frontend tests use helper modules that stand in for the browser's WebSocket and drawing surface. A mock socket replays recorded messages, and a mock drawing context records the calls made to it, so that the vessel view can be tested without a real canvas. A sample frame is shared by the parity tests, so that the frontend's types are checked against one complete message. The machine-learning tests share one medium-sized dataset through a common fixture, so the selection and refit tests run against the same records. The ward tests start the ward through the same in-process client, and the batching tests score real feature windows with the frozen production model.

Some properties are enforced by tests that check the code's structure rather than its output. Four of these are worth naming, because each protects a rule that the report depends on.

- **Schema parity.** The fields and literal values of the stream frame are checked against the frontend's types. A backend change that the frontend does not know about fails a test, rather than appearing as a blank panel. The relevant checks are `test_pydantic_and_typescript_fields_match`, `test_trend_direction_literal_matches_typescript` and `test_comparison_status_literal_matches_typescript`. The ward summary has the same kind of check, in `test_ward_schema_parity.py`.
- **The client never calls the prediction endpoint.** The classifier's output reaches the dashboard only through the live stream. A frontend test asserts that the API client does not call the one-off prediction route, which is `test_the_api_client_never_calls_post_ml_predict` in the frontend security tests.
- **No leakage of the label into the features.** The dataset tests confirm that the ground-truth columns never appear in a feature record, with `test_leakage_columns_never_appear_in_feature_records` and `test_no_leakage_columns_present` as the main checks, and that the classifier's input schema rejects a leakage column by name.
- **The test split is not read during selection.** The model-selection tests replace the test split with a poisoned object that fails on access, and check that selection completes without touching it.

Errors must not leak internal detail. Two backend tests check that an unexpected internal error returns a generic response without a traceback, so that the interface never shows a stack trace.

The browser appearance of the interface is not checked by the test suites. It is checked by two scripts in `scripts/ui/`, which drive a headless Chromium browser at 1920 × 1080. The first, `capture.ts`, opens each screen and checks its layout, and it runs an accessibility scan on each screen with axe. The second, `ward-capture.ts`, does the same for the ward screens. They produce the screenshots of Chapter 8 and fail a run on any serious or critical accessibility violation. They are separate from pytest and Vitest, and they need the backend running.

## 7.2 Test counts by area

Table 7.1 gives the number of tests in each area. The Python counts are the numbers of passing tests in the final run of each folder on 16 October 2026, run one folder at a time. The frontend count is the number of passing tests in the final Vitest run of the same day.

*Table 7.1 Automated test counts by area, final run on 16 October 2026.*

| Area | Tests | Result |
|---|---|---|
| Simulation (`tests/simulation`) | 171 | All passed |
| Datasets (`tests/datasets`) | 387 | All passed |
| Machine learning (`tests/ml`) | 304 | All passed |
| Backend (`tests/backend`) | 824 | All passed |
| Integration (`tests/integration`) | 50 | All passed |
| Scaffold (`tests/test_scaffold.py`) | 2 | All passed |
| Python total | 1,738 | All passed |
| Frontend (Vitest, 34 test files) | 466 | All passed |
| Frontend type check (`tsc -b`) | — | Clean |

The Python total of 1,738 is the sum of the six lines above it, and it is the figure that the README and the report use. The backend count of 824 includes the six batching tests of Section 7.4 and the ward tests, which are in the same folder. The frontend count includes the tests of the ward view and of the alarm rules and tones. The count of frontend test files rose from 27 to 34 with the redesign, and the count of backend tests from 794 to 824 with the ward and the batching.

## 7.3 Verification runs

Table 7.2 lists the verification runs made for this report, each with what was run, what was measured and the result. Runs of 16 October 2026 are listed first, and the runs of 13 October 2026 that the report still relies on follow them.

*Table 7.2 Verification runs.*

| Run | What was run | What was measured | Result |
|---|---|---|---|
| Python suites, 16 October | Each test folder run on its own: simulation, datasets, ML, backend, integration and scaffold | 1,738 passed, in the folder counts of Table 7.1 | Pass |
| Frontend suite, 16 October | Ran the Vitest suite on Node.js 24.11.1 | 466 passed in 34 files | Pass |
| Frontend type check, 16 October | Ran the TypeScript project check | No errors | Clean |
| Layout and accessibility, 16 October | `capture.ts` on the patient list, Patient A, Patient D, Patient E at 00:30 (light and dark), the error state and the empty state, at 1920 × 1080 | No screen scrolled sideways or drew past the edge of the viewport; axe found 0 violations (0 serious or critical) | Pass |
| Ward accessibility, 16 October | `ward-capture.ts` on the ward at stop, at start, after acknowledging and attached to a patient | axe found 0 violations | Pass |
| Ward alarm timeline, 16 October | A 300 s ward run with seven patients and an acknowledgement at 60 s, reading the alarm events from the events table (`ward_reference_run.py`) | Alarms, escalations, acknowledgement and clearing in the order and with the causes of Table 8.7 | Pass |
| Ward load before and after batching, 16 October | Four 120 s runs with seven patients and a ward viewer: two before the batching change, two after | Processor time, windows scored per patient, gaps between predictions (Table 8.8) | Processor load lower after batching in both comparable runs |
| Patient E live capture, 16 October | Monitoring of Patient E in the light theme at 00:10, 00:30, 01:20 and 02:00, and in the dark theme at 01:20 | Banners at 24.60 s and 77.40 s; statuses and classifier values as in Section 8.3 | Pass; the captures are the figures of Chapter 8 |
| Equation check, 13 October | Ran the Chapter 5 equations against the code | 76 checks passed, none failed | Pass; no equation mismatch (Chapter 5) |
| Dataset regeneration, 13 October | Regenerated the medium dataset in memory with the committed seed | 280 runs; 280,280 raw rows; 2,758 feature rows; case split 167/37/36; run split 196/43/41 | Matches the recorded manifest and the persisted metadata |
| Patient E live stream, 13 October | Streamed Patient E for 150 s through the real application | 3,730 frames; trend warning 20.60 s; status changes 24.65 s and 77.40 s; second trend warning 63.81 s; final value at about 120 s | Agrees with the recorded demonstration to about 0.05 s (Section 8.3) |
| Patients A to D, 13 October | Streamed each stented patient for 10 s | 249 to 250 frames each; first classifier prediction at 3.25 to 3.32 s | Statuses and classes in Section 8.2 |
| Switch jump, 13 October | Sampled Patient E's stream at 25 Hz | Switch jump 0.041 mmHg against 0.276 mmHg in-beat; velocity 0.019 m/s against 0.123 m/s | Switch adds about 15 % of the in-beat jump |
| Load and timing, 13 October | Measured the simulator call, the plan build and the streaming load, twice | Reported in Section 3.1.2 | Reported in Section 3.1.2 |

The verification runs confirm the software, not the model. They establish that the code computes the equations as written, that the stream replays the simulation at the stated rate and emits the stated events, that the ward raises the stated alarms, and that the classifier reproduces its recorded metrics. They do not establish clinical accuracy, which the report does not claim.

The browser checks cover the screens listed in Table 7.2 and no others. They cover one browser, Chromium, and one viewport size, 1920 × 1080. The phone-width layout and the other browsers were not checked, and the report does not claim them.

The Patient E run is the one that the report relies on for the live timeline. The times are a little different from the recorded demonstration because the stream is paced against the wall clock, and each run shifts the frame times by a few hundredths of a second. The events are the same, in the same order and at the same simulated times to that precision.

The ward load runs in Table 7.2 are not identical to one another. The two runs before the batching change differ in how many windows they scored, because the earlier code skipped a window when its scoring thread was still busy, and the skipping depended on the load on the machine. Section 8.4.3 gives the four runs and what they do and do not show.

## 7.4 Sample test cases

Table 7.3 lists sample tests, chosen to cover each layer of the system, and the ward and batching tests added for this report. Each name is the name of the test function in the code. The table gives what the test checks, its input, the expected result, and the result of running it on 16 October 2026 unless the row is marked 13 October. Every name was confirmed by searching the test files.

*Table 7.3 Sample test cases, with expected and actual results.*

| Test (ID) | What it checks (input) | Expected and result |
|----------------|----------------|----------------|
| test_zero_stenosis_has_exactly_zero_extra_resistance (S1) | Lesion resistance vanishes exactly at zero narrowing (simulation; input: 0 % stenosis, default vessel) | Extra resistance equal to zero: Pass |
| test_apply_stent_reduces_stenosis_percentage (S2) | Stent substitution (simulation; input: 75 % pre-stent narrowing, effectiveness 0.85) | Residual 11.25 %, below the input: Pass |
| test_no_case_or_run_overlap_across_splits (D1) | No case or pair in two splits (datasets; input: seeded synthetic standalone runs and pairs) | No overlap: Pass |
| test_select_best_candidate_never_accesses_test_split (M1) | Selection never reads the test split (machine learning; input: medium dataset; test split fails when read) | Selection completes: Pass |
| test_status_thresholds (six parametrised cases) (B1) | Status bands at and either side of each threshold (backend; input: ratios 1.0, 1.08, 1.080001, 3.25, 3.250001, 50.0) | Within, within, deviating, deviating, significantly deviating, significantly deviating: Pass, all six |
| test_overview_reports_the_physics_status_for_each_seeded_patient (B2) | Physics status and ratio of the seeded patients (backend; input: seeded database) | Ratios 1.0266, 1.1001, 1.5515, 4.8520, 1.0594 with matching statuses: Pass |
| test_patient_e_starts_within_range_and_crosses_both_thresholds_live (B3) | Patient E starts within range and crosses both thresholds live (backend; input: live stream of Patient E) | Statuses within, deviating, significantly deviating; one warning and one critical event: Pass |
| test_jump_at_a_step_switch_is_no_larger_than_the_largest_jump_inside_a_heartbeat (B4) | A switch never adds a larger jump than the in-beat jump (backend, two cases; input: patient E progression; pressure and velocity) | Switch jump no larger than the in-beat jump: Pass, both cases |
| test_connect_to_unknown_session_closes_with_4404 (B5) | Close code for an unknown session (backend; input: session identifier that does not exist) | Close with code 4404: Pass |
| test_worsening_raises_a_new_critical_even_after_the_warning_was_acknowledged (W1) | A warning that is acknowledged and then worsens raises a new critical alarm (ward; input: ward with a patient moving from deviating to significantly deviating) | The warning clears as escalated and a new critical alarm is raised: Pass |
| test_acknowledged_alarm_stays_visible_while_the_condition_lasts (W2) | An acknowledged alarm stays active until its condition clears (ward; input: acknowledgement while the condition persists) | Alarm still active and marked acknowledged: Pass |
| test_ward_patients_are_scored_in_shared_batches (W3) | Ward windows are scored in shared batches, not one at a time (ward and batching; input: ward of seven patients, scoring recorded) | At least one batch with two or more windows: Pass |
| test_predict_many_equals_predict_for_the_same_windows (M2) | A batched call returns exactly the values of single calls (inference; input: real feature windows at three severities) | Identical responses, row for row: Pass |
| test_batched_scoring_through_the_batcher_equals_unbatched (M3) | Windows of one tick share one scoring call and return the same values as unbatched scoring (seven windows submitted in one tick) | One call, identical results: Pass |
| test_a_patient_leaving_mid_run_does_not_disturb_the_others (M4) | A patient who leaves before its tick is not scored and does not affect the others (batching; input: three windows queued, one cancelled) | Two results equal to unbatched; one call with three rows: Pass |
| test_one_failing_window_does_not_drop_the_others (M5) | A failing window carries its own error and the other windows still get their results (batching; input: four windows, one that fails in the batch and alone) | One error; the other three equal to unbatched: Pass |
| shows the old and new status and when it happened, announced to screen readers (F1) | Alert banner states the change and is announced (frontend; input: one status change) | Text with both statuses and the time; alert role: Pass |
| repeats the urgent tone only while a critical is unacknowledged and sound is not silenced (`alarmRules.test.ts`) (F2) | The sound rules of the ward view (frontend; input: sample alarms, silence state and time) | Tone runs only for an unacknowledged critical with sound not silenced: Pass |

The tests named in W1 and W2 are in `tests/backend/test_ward.py`. The tests named in W3 and M2 to M5 are in `tests/backend/test_ml_batch.py`.
