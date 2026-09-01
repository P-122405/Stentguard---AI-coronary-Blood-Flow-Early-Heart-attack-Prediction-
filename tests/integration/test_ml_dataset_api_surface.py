"""Cross-cutting integration tests, Phase 7 Step 3 (Section 35:
"Integration | pytest | Full scenario run through the real API, not
mocks"). Builds on Step 1's `test_full_scenario_flow.py` and Step 2's
`test_contract_and_lifecycle_boundaries.py`.

The gap this file closes: Section 26 documents nine backend endpoints.
Steps 1-2's own docstrings enumerate exactly what they exercise --
health, scenarios (list + detail), simulation start/stop, the WS
stream, and metrics are all touched by at least one integration test;
`GET /ml/models` is touched once (Step 1). Two of the nine documented
endpoints are never called anywhere under `tests/integration/`:

    - `POST /ml/predict` -- never called directly by any integration
      test. It IS unit-tested exhaustively in `tests/backend/test_ml_predict.py`,
      and it IS typed on the frontend contract
      (`frontend/src/api/types.ts` deliberately does NOT type it,
      noting "nothing in the frontend calls that endpoint directly" --
      but the real *backend* streaming loop does call it internally,
      via `simulation_stream._latest_ml_prediction`, which is exactly
      the untested seam below).
    - `GET /datasets` -- never called anywhere under `tests/integration/`.
      It IS typed on the frontend contract (`DatasetInfo`/`DatasetsResponse`
      in `frontend/src/api/types.ts`), so a silent backend/frontend
      contract drift here would go uncaught by every existing test,
      exactly the failure mode Step 2's own contract tests were written
      to catch for `/simulation/start`, `/scenarios/{id}`, and
      `/metrics/{id}` -- this extends that same check to the one
      contract Step 2 left uncovered.

Beyond simply calling these two endpoints, this file's main addition is
a genuine cross-router consistency check neither Step 1 nor Step 2 nor
any `tests/backend/` unit test performs: `backend/app/services/inference.py`'s
`InferenceService` is a single process-wide singleton
(`get_inference_service`) invoked from two distinct call sites --
`backend/app/api/ml.py`'s public `POST /ml/predict` route, and
`backend/app/services/simulation_stream.py`'s internal
`_latest_ml_prediction` (used only inside the WS stream loop). Every
existing test exercises exactly one of those two call sites in
isolation. `test_streaming_ml_prediction_matches_a_direct_predict_call_for_the_same_feature_window`
below is the first integration test to prove the two call sites agree:
that feeding the *same* feature window to the public endpoint that the
stream computed internally for its `ml_prediction` field reproduces
the exact same `flow_state`/`confidence`, through the real API, the
real streaming path, and the real frozen model, with zero mocking.

Reuses Step 1/2's own established conventions throughout: the same
"fast scenario injected directly into the real in-memory registry"
technique (a distinct scenario id, `fast-integration-scenario-3`, so
none of the three files' fixtures can ever collide), the same
self-contained per-module fixtures (no shared `conftest.py`, matching
this repository's existing pattern), and the same frozen-artifact
hash-snapshot technique to prove none of `POST /ml/predict`/
`GET /datasets` -- both of which force-load the real frozen model --
ever mutates it.
"""
from __future__ import annotations

import hashlib
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.app.main import app
from backend.app.schemas.scenario import ScenarioConfig, StenosisConfig, StentConfig, VesselConfig
from backend.app.services.inference import reset_inference_service_cache
from backend.app.services.scenario_registry import get_scenario_registry, reset_scenario_registry_cache
from backend.app.services.simulation_session import reset_session_store
from backend.app.services.simulation_stream import reset_stream_state
from datasets.stentguard_datasets.features import extract_features_from_result
from ml.stentguard_ml.features.loader import MODEL_FEATURE_COLUMNS
from simulation.stentguard_sim.scenarios.presets import simulate

_REPO_ROOT = Path(__file__).resolve().parents[2]

FAST_SCENARIO_ID = "fast-integration-scenario-3"

FROZEN_ARTIFACTS = [
    _REPO_ROOT / "models" / "random_forest_v1" / "model.joblib",
    _REPO_ROOT / "models" / "random_forest_v1" / "manifest.json",
    _REPO_ROOT / "experiments" / "exp_0.1.0_random_forest_v1" / "manifest.json",
    _REPO_ROOT / "experiments" / "exp_0.1.0_random_forest_v1" / "metrics.json",
    _REPO_ROOT / "data" / "generated" / "0.1.0" / "medium_seed20260823" / "raw.parquet",
    _REPO_ROOT / "data" / "processed" / "0.1.0" / "medium_seed20260823" / "features.parquet",
    _REPO_ROOT / "data" / "processed" / "0.1.0" / "medium_seed20260823" / "metadata.json",
]

# The exact scenario shape used below -- kept as plain constants (not
# just baked into the fixture) so the independent, direct-simulator
# cross-check in `test_streaming_ml_prediction_matches_a_direct_predict_call...`
# can reproduce the identical scenario without importing the fixture's
# ScenarioConfig object itself.
_VESSEL_RADIUS_MM = 2.0
_VESSEL_LENGTH_MM = 40.0
_STENOSIS_SEVERITY_PCT = 55.0
_STENOSIS_LENGTH_MM = 6.0
_HEART_RATE_BPM = 600.0
_DURATION_S = 1.0


@pytest.fixture(autouse=True)
def _clear_caches():
    reset_scenario_registry_cache()
    reset_session_store()
    reset_inference_service_cache()
    reset_stream_state()
    yield
    reset_scenario_registry_cache()
    reset_session_store()
    reset_inference_service_cache()
    reset_stream_state()


@pytest.fixture()
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture()
def fast_scenario(client) -> ScenarioConfig:
    """Same technique as Steps 1 and 2's own fixtures: a short,
    high-heart-rate scenario injected directly into the real registry,
    test-only, never written to `config/scenarios/*.yaml`. A distinct
    id from both prior files' fast scenarios purely so all three
    files' fixtures can never collide if ever imported together."""
    config = ScenarioConfig(
        id=FAST_SCENARIO_ID,
        label="Fast integration-test scenario 3",
        vessel=VesselConfig(radius_mm=_VESSEL_RADIUS_MM, length_mm=_VESSEL_LENGTH_MM),
        stenosis=StenosisConfig(severity_pct=_STENOSIS_SEVERITY_PCT, length_mm=_STENOSIS_LENGTH_MM),
        stent=StentConfig(present=False),
        heart_rate_bpm=_HEART_RATE_BPM,
        duration_s=_DURATION_S,
    )
    registry = get_scenario_registry()
    registry[config.id] = config
    return config


def _sha256_of(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _snapshot_frozen_artifacts() -> dict[Path, str]:
    return {path: _sha256_of(path) for path in FROZEN_ARTIFACTS if path.exists()}


def _start(client, scenario_id: str = FAST_SCENARIO_ID) -> str:
    return client.post("/simulation/start", json={"scenario_id": scenario_id}).json()["session_id"]


# --------------------------------------------------------------------------
# 1. The two documented endpoints Steps 1-2 never touched.
# --------------------------------------------------------------------------


def test_datasets_endpoint_keys_match_the_documented_frontend_contract(client):
    """`frontend/src/api/types.ts`'s `DatasetInfo`/`DatasetsResponse`
    interfaces mirror exactly this shape -- never checked by any
    integration test before now (Steps 1-2's own contract checks cover
    `SimulationStartResponse`, `ScenarioConfig`, and `SessionMetrics`
    only). A silent drift here would break the frontend without any
    frontend test catching it, the same failure mode Step 2 guarded
    against for the other three contracts.
    """
    artifacts_before = _snapshot_frozen_artifacts()

    response = client.get("/datasets")
    assert response.status_code == 200
    body = response.json()

    assert set(body.keys()) == {"datasets"}
    assert len(body["datasets"]) == 1
    entry = body["datasets"][0]
    assert set(entry.keys()) == {
        "dataset_version",
        "size",
        "class_balance",
        "total_runs",
        "feature_rows",
        "split_case_counts",
        "sim_engine_version",
        "generator_version",
        "created_at",
    }
    assert set(entry["class_balance"]) == {"healthy", "mild", "moderate", "severe"}

    assert _snapshot_frozen_artifacts() == artifacts_before, "GET /datasets modified a frozen artifact"


def test_ml_predict_endpoint_reachable_through_the_full_api_and_matches_ml_models_version(
    client, fast_scenario
):
    """`POST /ml/predict` is never called by Step 1 or Step 2 (Step 1
    only ever calls `GET /ml/models`). Uses a real feature window (from
    the real simulator + the real Phase 3 feature pipeline, not a
    synthetic hand-built payload like `tests/backend/test_ml_predict.py`
    already exercises) purely to prove the full real stack -- simulator
    -> feature extraction -> HTTP boundary -> frozen model -> response
    -- works end to end, and that the version it reports agrees with
    what `GET /ml/models` reports for the same singleton.
    """
    artifacts_before = _snapshot_frozen_artifacts()

    result = simulate(
        _STENOSIS_SEVERITY_PCT,
        name=FAST_SCENARIO_ID,
        baseline_radius_mm=_VESSEL_RADIUS_MM,
        vessel_length_mm=_VESSEL_LENGTH_MM,
        stenosis_length_mm=_STENOSIS_LENGTH_MM,
        heart_rate_bpm=_HEART_RATE_BPM,
        duration_s=_DURATION_S,
    )
    windows = extract_features_from_result(result, run_id="direct-predict-check")
    assert len(windows) > 0, "the fast scenario produced no complete feature window to score"
    payload = {name: float(windows[0][name]) for name in MODEL_FEATURE_COLUMNS}

    predict_response = client.post("/ml/predict", json=payload)
    assert predict_response.status_code == 200
    predict_body = predict_response.json()
    assert set(predict_body.keys()) == {"flow_state", "confidence", "model_version", "disclaimer"}
    assert predict_body["flow_state"] in {"healthy", "mild", "moderate", "severe"}
    assert 0.0 <= predict_body["confidence"] <= 1.0

    models_body = client.get("/ml/models").json()["models"]
    assert len(models_body) == 1
    assert predict_body["model_version"] == models_body[0]["model_version"]
    assert predict_body["flow_state"] in models_body[0]["class_labels"]

    assert _snapshot_frozen_artifacts() == artifacts_before, "POST /ml/predict modified a frozen artifact"


# --------------------------------------------------------------------------
# 2. Cross-router consistency: the internal streaming ML call site vs.
#    the public REST ML call site, never checked by any prior test.
# --------------------------------------------------------------------------


def test_streaming_ml_prediction_matches_a_direct_predict_call_for_the_same_feature_window(
    client, fast_scenario
):
    """`backend/app/services/simulation_stream.py`'s `_latest_ml_prediction`
    and `backend/app/api/ml.py`'s `POST /ml/predict` are two distinct
    call sites into the exact same process-wide `InferenceService`
    singleton (`get_inference_service`) -- one internal (the WS stream
    loop), one public (the REST route). Every existing test (Steps 1-2,
    and every `tests/backend/` unit test) exercises exactly one of
    these in isolation. This is the first test to prove they agree: the
    stream's first non-null `ml_prediction` must be scored from the
    scenario's first completed feature window (`heart_rate_bpm=600` ->
    a 0.1s cardiac cycle -> windows step 0.1s apart, far larger than
    the backend's own ~40ms emit tick, so no backend-pacing skip can
    ever cause the stream's *first* non-null prediction to correspond
    to anything but that first window) -- feeding that same window
    directly to `POST /ml/predict` must reproduce the exact same
    `flow_state`/`confidence`, since the frozen `RandomForestClassifier`
    is deterministic at inference time (`predict_proba`, no randomness,
    no refitting -- see `InferenceService.predict`).
    """
    artifacts_before = _snapshot_frozen_artifacts()

    session_id = _start(client)
    observed_ml_prediction = None
    with client.websocket_connect(f"/simulation/{session_id}/stream") as ws:
        for _ in range(60):
            frame = ws.receive_json()
            if frame["ml_prediction"] is not None:
                observed_ml_prediction = frame["ml_prediction"]
                break
        ws.send_json({"action": "stop"})

    assert observed_ml_prediction is not None, "ml_prediction never appeared during the real stream"

    # Independently recompute the identical scenario via the real
    # simulator (never reading the session's internal state) and score
    # its first completed feature window directly through the public
    # REST endpoint.
    result = simulate(
        _STENOSIS_SEVERITY_PCT,
        name=FAST_SCENARIO_ID,
        baseline_radius_mm=_VESSEL_RADIUS_MM,
        vessel_length_mm=_VESSEL_LENGTH_MM,
        stenosis_length_mm=_STENOSIS_LENGTH_MM,
        heart_rate_bpm=_HEART_RATE_BPM,
        duration_s=_DURATION_S,
    )
    windows = extract_features_from_result(result, run_id="cross-check")
    assert len(windows) > 0
    payload = {name: float(windows[0][name]) for name in MODEL_FEATURE_COLUMNS}

    direct_response = client.post("/ml/predict", json=payload)
    assert direct_response.status_code == 200
    direct_body = direct_response.json()

    assert direct_body["flow_state"] == observed_ml_prediction["flow_state"]
    assert direct_body["confidence"] == pytest.approx(observed_ml_prediction["confidence"], rel=1e-9)

    assert _snapshot_frozen_artifacts() == artifacts_before, "the cross-check path modified a frozen artifact"


# --------------------------------------------------------------------------
# 3. Sanitization on the one remaining untested error boundary:
#    POST /ml/predict, exercised through the real HTTP boundary.
# --------------------------------------------------------------------------


def test_malformed_ml_predict_request_returns_sanitized_422_through_the_full_api(client):
    """`backend/app/main.py`'s `InferenceRequestError` -> 422 handler is
    unit-tested extensively in `tests/backend/test_ml_predict.py`, but
    never through an integration test exercising the full real app the
    way Steps 1-2 did for `/simulation/start`'s malformed-body case.
    Two distinct violations of `backend/app/schemas/inference.py`'s
    contract (missing feature, unknown/leakage feature), both real
    Pydantic/service-level validation -- no hand-rolled duplicate check.
    """
    missing_feature_response = client.post("/ml/predict", json={})
    assert missing_feature_response.status_code == 422
    assert "/home/" not in missing_feature_response.text
    assert "Traceback" not in missing_feature_response.text

    unknown_feature_payload = {name: 1.0 for name in MODEL_FEATURE_COLUMNS}
    unknown_feature_payload["not_a_real_feature"] = 1.0
    unknown_feature_response = client.post("/ml/predict", json=unknown_feature_payload)
    assert unknown_feature_response.status_code == 422
    assert "/home/" not in unknown_feature_response.text
    assert "Traceback" not in unknown_feature_response.text
