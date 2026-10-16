"""Cross-cutting integration tests, Phase 7 Step 5 (Section 35:
"Integration | pytest | Full scenario run through the real API, not
mocks"). Builds on Steps 1-4's own `tests/integration/*.py` files.

The gap this file closes: `backend/app/services/inference.py`'s
`InferenceService` is a single process-wide singleton
(`get_inference_service`), read from by four distinct call sites:
`POST /ml/predict`, `GET /ml/models`, `GET /datasets`
(`backend/app/services/dataset_info.py` -- reads
`service.manifest.dataset_provenance`), and the WS stream's own
internal `_latest_ml_prediction`
(`backend/app/services/simulation_stream.py`, added by Phase 5 Step 7
-- see Phase 7 Step 3's own report for the first three call sites'
cross-check). `tests/backend/test_health.py` proves `GET /health`'s
`model_service_loaded` flag flips true after each of exactly three of
those four call sites (`test_model_service_loaded_becomes_true_after_a_{predict,models,datasets}_request`)
-- it never exercises the fourth, the WS stream. Grepping every
`tests/backend/test_simulation_stream.py` test confirms the same: its
own `test_ml_predict_scenarios_datasets_health_still_work` only checks
that those four routes still return 200 after the streaming router was
added -- it never connects a WS stream and then reads `GET /health`.
No test anywhere -- backend or integration -- proves that *opening a
WS stream alone*, with no `/ml/*` or `/datasets` route ever touched
directly, is enough to flip `model_service_loaded` to `True`.

A second, related gap: `GET /datasets`' `dataset_version` field and
`GET /ml/models`' `dataset_version` field are both derived from the
exact same live singleton's `manifest.dataset_provenance["dataset_version"]`
(`backend/app/services/dataset_info.py`'s own module docstring: "The
dataset experiment id is derived from the SAME model manifest
`InferenceService` already has loaded in memory"). Every existing test
(`tests/backend/test_ml_models.py:107`, `tests/backend/test_datasets.py:102`)
only asserts each field independently equals the literal `"0.1.0"` --
a hardcoded-value check, not a cross-endpoint consistency check. No
test anywhere directly compares the two endpoints' own live responses
against each other.

Both gaps share one theme this file is scoped to and nothing else:
proving two independently-tested subsystems that both read the *same*
underlying singleton actually agree with each other when the real
application is running -- exactly what Steps 1-4 already established
as the integration suite's own reason to exist for other pairs
(Step 3's WS-vs-`/ml/predict` cross-check; Step 4's `/scenarios`
list-vs-detail cross-check), extended here to the two pairs neither
covers.

Reuses Steps 1-4's own established conventions: self-contained
per-module fixtures (no shared `conftest.py`), the same "fast scenario
injected directly into the real registry" technique (a distinct id,
`fast-integration-scenario-5`, so no fixture in any of the five files
can ever collide), and the same frozen-artifact hash-snapshot technique
for every test that forces the ML singleton to load.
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

_REPO_ROOT = Path(__file__).resolve().parents[2]

FAST_SCENARIO_ID = "fast-integration-scenario-5"

FROZEN_ARTIFACTS = [
    _REPO_ROOT / "models" / "random_forest_v1" / "model.joblib",
    _REPO_ROOT / "models" / "random_forest_v1" / "manifest.json",
    _REPO_ROOT / "experiments" / "exp_0.1.0_random_forest_v1" / "manifest.json",
    _REPO_ROOT / "experiments" / "exp_0.1.0_random_forest_v1" / "metrics.json",
    _REPO_ROOT / "data" / "generated" / "0.1.0" / "medium_seed20260823" / "raw.parquet",
    _REPO_ROOT / "data" / "processed" / "0.1.0" / "medium_seed20260823" / "features.parquet",
    _REPO_ROOT / "data" / "processed" / "0.1.0" / "medium_seed20260823" / "metadata.json",
]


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
    """Same technique as every prior Phase 7 step's own fixture: a
    short, high-heart-rate scenario injected directly into the real
    registry, test-only, never written to `config/scenarios/*.yaml`. A
    distinct id from all four prior files' own fast scenarios purely so
    none of the five files' fixtures can ever collide if ever imported
    together."""
    config = ScenarioConfig(
        id=FAST_SCENARIO_ID,
        label="Fast integration-test scenario 5",
        vessel=VesselConfig(radius_mm=2.0, length_mm=40.0),
        stenosis=StenosisConfig(severity_pct=55.0, length_mm=6.0),
        stent=StentConfig(present=False),
        heart_rate_bpm=600.0,
        duration_s=1.0,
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
# 1. GET /health vs. the WS stream's own internal, never-directly-tested
#    call site into the shared inference singleton.
# --------------------------------------------------------------------------


def test_opening_the_ws_stream_alone_loads_the_model_and_health_reflects_it(client, fast_scenario):
    """`backend/app/services/simulation_stream.py`'s `stream_session`
    calls `get_inference_service()` unconditionally right after
    accepting the connection -- a fourth, distinct call site into the
    same singleton beyond the three (`/ml/predict`, `/ml/models`,
    `/datasets`) `tests/backend/test_health.py` already checks. Proves
    `GET /health` accurately reflects this side effect too: starting a
    session alone (Step 6B's synchronous physics-only trajectory
    computation, per `backend/app/services/simulation_session.py`'s own
    docstring) must NOT load the model, but merely connecting to its WS
    stream -- with no `/ml/*` or `/datasets` route ever touched
    directly -- must.
    """
    artifacts_before = _snapshot_frozen_artifacts()
    reset_inference_service_cache()  # the startup load is not part of this test

    session_id = _start(client)
    assert client.get("/health").json()["model_service_loaded"] is False, (
        "starting a session (physics only) must not load the ML model"
    )

    with client.websocket_connect(f"/simulation/{session_id}/stream") as ws:
        ws.receive_json()
        ws.send_json({"action": "stop"})

    assert client.get("/health").json()["model_service_loaded"] is True, (
        "opening the WS stream must load the ML model via its own internal call site"
    )

    assert _snapshot_frozen_artifacts() == artifacts_before, "the streaming path modified a frozen artifact"


# --------------------------------------------------------------------------
# 2. GET /datasets vs. GET /ml/models: same singleton, same manifest
#    field, never cross-checked against each other directly.
# --------------------------------------------------------------------------


def test_datasets_and_ml_models_report_the_same_dataset_version_for_the_served_model(client):
    """`backend/app/services/dataset_info.py`'s own module docstring:
    the dataset record `GET /datasets` reports is looked up using "the
    SAME model manifest `InferenceService` already has loaded in
    memory". Every existing test checks each endpoint's
    `dataset_version` against the literal `"0.1.0"` independently --
    none compares the two live responses to each other. A future
    change that let the two derivations drift (e.g. a second model
    version served against a different dataset) would go uncaught by
    every existing test despite both endpoints still individually
    reporting a valid-looking version string.
    """
    artifacts_before = _snapshot_frozen_artifacts()

    datasets_body = client.get("/datasets").json()
    models_body = client.get("/ml/models").json()

    assert datasets_body["datasets"][0]["dataset_version"] == models_body["models"][0]["dataset_version"]

    assert _snapshot_frozen_artifacts() == artifacts_before, "cross-checking dataset_version modified a frozen artifact"
