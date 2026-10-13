# Chapter 7 — Testing

This chapter describes how the system was tested, how many tests there are and what each one covers, and what was observed in the verification runs made for this report. The counts in Section 7.2 come from a fresh collection of the test suite. The results in Section 7.3 come from runs made on the same day, and each run is described with what was measured.

## 7.1 Testing strategy

The tests follow the layers of the system. The simulation, dataset and machine-learning packages each have their own test directory, and the backend has a directory of contract tests for its routes and services, which exercise the application through the same in-process client that a browser would use. A further directory holds integration tests, which send a full scenario through the real application without mocks: start, stream, classify, read metrics and stop. The frontend tests sit beside the components and hooks they test.

The tools are standard for each layer. Backend tests use pytest, with pytest-asyncio for asynchronous code, the HTTP client from httpx in test mode, and hypothesis for property-based checks. Frontend tests use Vitest with Testing Library, which renders each component as a user would meet it, and jsdom as the simulated browser environment.

The frontend tests use helper modules that stand in for the browser's WebSocket and drawing surface. A mock socket replays recorded messages, and a mock drawing context records the calls made to it, so that the vessel view can be tested without a real canvas. A sample frame is shared by the parity tests, so that the frontend's types are checked against one complete message. The machine-learning tests share one medium-sized dataset through a common fixture, so the selection and refit tests run against the same records.

Some properties are enforced by tests that check the code's structure rather than its output. Four of these are worth naming, because each protects a rule that the report depends on.

- **Schema parity.** The fields and literal values of the stream frame are checked against the frontend's types. A backend change that the frontend does not know about fails a test, rather than appearing as a blank panel. The relevant checks are `test_pydantic_and_typescript_fields_match`, `test_trend_direction_literal_matches_typescript` and `test_comparison_status_literal_matches_typescript`.
- **The client never calls the prediction endpoint.** The classifier's output reaches the dashboard only through the live stream. A frontend test asserts that the API client does not call the one-off prediction route, which is `test_the_api_client_never_calls_post_ml_predict` in the frontend security tests.
- **No leakage of the label into the features.** The dataset tests confirm that the ground-truth columns never appear in a feature record, with `test_leakage_columns_never_appear_in_feature_records` and `test_no_leakage_columns_present` as the main checks, and that the classifier's input schema rejects a leakage column by name.
- **The test split is not read during selection.** The model-selection tests replace the test split with a poisoned object that fails on access, and check that selection completes without touching it.

Errors must not leak internal detail. Two backend tests check that an unexpected internal error returns a generic response without a traceback, so that the interface never shows a stack trace.

## 7.2 Test counts by area

Table 7.1 gives the number of tests in each area. The Python counts were obtained by collecting the suite on 2026-10-13 without running it, and the frontend total is the count from the run described in Section 7.3.

*Table 7.1 Automated test counts by area, collected on 2026-10-13.*

| Area | Tests |
|---|---|
| Simulation | 171 |
| Datasets | 386 |
| Machine learning | 304 |
| Backend | 781 |
| Integration | 50 |
| Scaffold | 2 |
| Python total | 1,694 |
| Frontend (26 test files) | 395 |
| Frontend type check | clean |

The Python total of 1,694 is the sum of the five areas and the scaffold, and it is the figure that the README and the report use. Table 7.1 records the collection of 2026-10-13. At the single-command release (v1.1) the Python total is 1,707, because thirteen tests of the integrated app were added to the backend area (794 in total), and the frontend total is 399 in 27 test files, after four tests of the production base URL were added.

## 7.3 Verification runs

Table 7.3 lists the verification runs made for this report, each with what was run, what was measured and the result.

*Table 7.3 Verification runs, 2026-10-13.*

| Run | What was run | What was measured | Result |
|---|---|---|---|
| Full backend suite | Ran all Python tests | 1,694 passed with 2 warnings, in 277 s | Pass, after the Part A documentation fixes |
| Frontend suite | Ran the Vitest suite on Node.js 24.11.1 and npm 11.6.2 | 395 passed in 26 files | Pass |
| Frontend type check | Ran the TypeScript project check | No errors | Clean |
| Equation check | Ran the Chapter 5 equations against the code | 76 checks passed, none failed | Pass; no equation mismatch (Chapter 5) |
| Dataset regeneration | Regenerated the medium dataset in memory with the committed seed | 280 runs; 280,280 raw rows; 2,758 feature rows; case split 167/37/36; run split 196/43/41 | Matches the recorded manifest and the persisted metadata |
| Patient E live stream | Streamed Patient E for 150 s through the real application | 3,730 frames; trend warning 20.60 s; status changes 24.65 s and 77.40 s; second trend warning 63.81 s; final value at about 120 s | Agrees with the recorded demonstration to about 0.05 s (Section 8.3) |
| Patients A to D | Streamed each stented patient for 10 s | 249 to 250 frames each; first classifier prediction at 3.25 to 3.32 s | Statuses and classes in Section 8.2 |
| Switch jump | Sampled Patient E's stream at 25 Hz | Switch jump 0.041 mmHg against 0.276 mmHg in-beat; velocity 0.019 m/s against 0.123 m/s | Switch adds about 15 % of the in-beat jump |
| Load and timing | Measured the simulator call, the plan build and the streaming load, twice | Reported in Section 3.1.2 | Reported in Section 3.1.2 |

The verification runs confirm the software, not the model. They establish that the code computes the equations as written, that the stream replays the simulation at the stated rate and emits the stated events, and that the classifier reproduces its recorded metrics. They do not establish clinical accuracy, which the report does not claim. The screenshots in Chapter 8 were captured by hand, not by an automated test, and they were checked against their captions for that chapter. The suite contains no end-to-end browser test, so the appearance of the interface is checked by inspection rather than by the test suite.

The Patient E run is the one that the report relies on for the live timeline. The times are a little different from the recorded demonstration because the stream is paced against the wall clock, and each run shifts the frame times by a few hundredths of a second. The events are the same, in the same order and at the same simulated times to that precision.

## 7.4 Sample test cases

Table 7.2 lists ten sample tests, chosen to cover each layer of the system. Each name is the name of the test function in the code. The table gives what the test checks, its input, the expected result, and the result of running it on 2026-10-13. Every name was confirmed by searching the test files, and each test was run on its own before the table was written.

*Table 7.2 Sample test cases, with expected and actual results.*

| ID | Test name | What it checks | Input | Expected | Actual |
|---|---|---|---|---|---|
| S1 | test_zero_stenosis_has_exactly_zero_extra_resistance | Lesion resistance vanishes exactly at zero narrowing (simulation) | 0 % stenosis, default vessel | Extra resistance equal to zero | Pass |
| S2 | test_apply_stent_reduces_stenosis_percentage | Stent substitution (simulation) | 75 % pre-stent narrowing, effectiveness 0.85 | Residual 11.25 %, below the input | Pass |
| D1 | test_no_case_or_run_overlap_across_splits | No case or pair in two splits (datasets) | Seeded synthetic standalone runs and pairs | No overlap | Pass |
| M1 | test_select_best_candidate_never_accesses_test_split | Selection never reads the test split (machine learning) | Medium dataset; test split fails when read | Selection completes | Pass |
| B1 | test_status_thresholds (six parametrised cases) | Status bands at and either side of each threshold (backend) | Ratios 1.0, 1.08, 1.080001, 3.25, 3.250001, 50.0 | Within, within, deviating, deviating, significantly deviating, significantly deviating | Pass, all six |
| B2 | test_overview_reports_the_physics_status_for_each_seeded_patient | Physics status and ratio of the five seeded patients (backend) | Seeded database | Ratios 1.0266, 1.1001, 1.5515, 4.8520, 1.0594 with matching statuses | Pass |
| B3 | test_patient_e_starts_within_range_and_crosses_both_thresholds_live | Patient E starts within range and crosses both thresholds live (backend) | Live stream of Patient E | Statuses within, deviating, significantly deviating; one warning and one critical event | Pass |
| B4 | test_jump_at_a_step_switch_is_no_larger_than_the_largest_jump_inside_a_heartbeat | A switch never adds a larger jump than the in-beat jump (backend, two cases) | Patient E progression; pressure and velocity | Switch jump no larger than the in-beat jump | Pass, both cases |
| B5 | test_connect_to_unknown_session_closes_with_4404 | Close code for an unknown session (backend) | Session identifier that does not exist | Close with code 4404 | Pass |
| F1 | shows the old and new status and when it happened, announced to screen readers | Alert banner states the change and is announced (frontend) | One status change | Text with both statuses and the time; alert role | Pass |
