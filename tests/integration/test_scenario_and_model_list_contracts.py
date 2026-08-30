"""Cross-cutting integration tests, Phase 7 Step 4 (Section 35:
"Integration | pytest | Full scenario run through the real API, not
mocks"). Builds on Step 1's `test_full_scenario_flow.py`, Step 2's
`test_contract_and_lifecycle_boundaries.py`, and Step 3's
`test_ml_dataset_api_surface.py`.

The gap this file closes: Step 2's own docstring explains its "REST
response contract" category exists because "the frontend's own tests
mock these response bodies" -- a silent backend/frontend drift would
otherwise go uncaught. Step 2 applied that check to three contracts
(`SimulationStartResponse`, `ScenarioConfig` detail, `SessionMetrics`);
Step 3 extended it to a fourth (`DatasetsResponse`). Grepping every
file under `tests/integration/` for calls to `GET /scenarios` and
`GET /ml/models` shows both are only ever spot-checked, never given
the same full key-set treatment:

    - `GET /scenarios` (`ScenarioListResponse`/`ScenarioSummary`,
      typed in `frontend/src/api/types.ts`): Step 1 only asserts
      `any(s["id"] == FAST_SCENARIO_ID for s in scenarios)` -- it never
      checks the response's or an entry's full key set, and it only
      ever looks at one test-injected scenario, never the real
      registry loaded from `config/scenarios/*.yaml` at app startup.
    - `GET /ml/models` (`ModelsResponse`/`ModelInfo`, typed in
      `frontend/src/api/types.ts`): Step 1 checks `class_labels` only;
      Step 3 additionally checks `model_version`. Neither checks the
      other 8 of `ModelInfo`'s 10 documented fields
      (`model_type`, `dataset_version`, `feature_names`, `n_features`,
      `hyperparameters`, `final_test_metrics`, `software_versions`,
      `created_at`).

Also genuinely new: no existing test (Steps 1-3, or any `tests/backend/`
unit test) ever exercises `GET /scenarios` and `GET /scenarios/{id}`
*together, across every real canonical scenario* -- Steps 1-3 always
used one test-injected "fast scenario" in isolation (never touching the
real `config/scenarios/*.yaml`-loaded registry this way). A registry
bug where the list and detail views of the same scenario silently
diverge (e.g. a stale label, or an id present in one view but 404ing
on the other) would go uncaught by every existing test.

Finally, `backend/app/schemas/model.py`'s own module docstring states
an explicit contract: `ModelInfo` is "deliberately narrower than the
full internal manifest: excludes filesystem paths, content hashes...
per this step's explicit 'do not expose filesystem paths/absolute
artifact locations' rule." No integration test has verified that
promise holds through the real, full-stack response body -- only this
file's last test does.

Reuses Step 1-3's own established conventions: self-contained
per-module fixtures (no shared `conftest.py`), the same frozen-artifact
hash-snapshot technique for any test that forces the ML singleton to
load (`GET /ml/models`), and the real, already-loaded scenario registry
-- no scenario is injected here; these tests deliberately exercise only
the five real `config/scenarios/*.yaml` files already shipped with the
repository.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.app.main import app
from backend.app.services.inference import reset_inference_service_cache
from backend.app.services.scenario_registry import reset_scenario_registry_cache
from backend.app.services.simulation_session import reset_session_store
from backend.app.services.simulation_stream import reset_stream_state
from ml.stentguard_ml.features.loader import MODEL_FEATURE_COLUMNS

_REPO_ROOT = Path(__file__).resolve().parents[2]

# The five real, version-controlled canonical scenarios this repository
# ships (Section 12) -- not test-injected, unlike every prior Phase 7
# step's own "fast scenario" fixture.
CANONICAL_SCENARIO_IDS = {"healthy", "mild", "moderate", "severe", "stented"}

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


def _sha256_of(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _snapshot_frozen_artifacts() -> dict[Path, str]:
    return {path: _sha256_of(path) for path in FROZEN_ARTIFACTS if path.exists()}


# --------------------------------------------------------------------------
# 1. GET /scenarios: the one REST contract Steps 1-3 only ever
#    spot-checked, never fully verified.
# --------------------------------------------------------------------------


def test_scenario_list_response_keys_match_the_documented_frontend_contract(client):
    """`frontend/src/api/types.ts`'s `ScenarioListResponse`/`ScenarioSummary`
    interfaces mirror exactly this shape. Exercised here against the
    real, startup-loaded registry (all five canonical scenarios), not a
    single test-injected one -- a drift that only showed up on a
    non-default scenario would be invisible to Step 1's own
    single-entry check.
    """
    response = client.get("/scenarios")
    assert response.status_code == 200
    body = response.json()

    assert set(body.keys()) == {"scenarios"}
    listed_ids = {entry["id"] for entry in body["scenarios"]}
    assert CANONICAL_SCENARIO_IDS <= listed_ids, "a real config/scenarios/*.yaml entry is missing from the list"

    for entry in body["scenarios"]:
        assert set(entry.keys()) == {"id", "label", "tags"}
        assert isinstance(entry["label"], str) and entry["label"] != ""
        assert isinstance(entry["tags"], list)


def test_every_listed_scenario_resolves_via_the_detail_endpoint_with_a_consistent_label(client):
    """Cross-endpoint consistency between `GET /scenarios` and
    `GET /scenarios/{id}` -- never checked by any prior test, since
    Steps 1-3 only ever used one test-injected scenario per test and
    never iterated the full real registry both endpoints share. Proves
    the list and detail views can never silently diverge (stale label,
    an id that lists but 404s on detail, or a tags mismatch) for any of
    the five real canonical scenarios.
    """
    summaries = client.get("/scenarios").json()["scenarios"]
    canonical_summaries = [s for s in summaries if s["id"] in CANONICAL_SCENARIO_IDS]
    assert len(canonical_summaries) == len(CANONICAL_SCENARIO_IDS)

    for summary in canonical_summaries:
        detail_response = client.get(f"/scenarios/{summary['id']}")
        assert detail_response.status_code == 200
        detail = detail_response.json()

        assert detail["id"] == summary["id"]
        assert detail["label"] == summary["label"]
        assert detail["tags"] == summary["tags"]
        # Section 12's own schema: stent.effectiveness is present only
        # when stent.present is true (backend/app/schemas/scenario.py).
        if detail["stent"]["present"]:
            assert detail["stent"]["effectiveness"] is not None
        else:
            assert detail["stent"]["effectiveness"] is None


# --------------------------------------------------------------------------
# 2. GET /ml/models: the REST contract Steps 1 and 3 only partially
#    checked (2 of 10 documented ModelInfo fields).
# --------------------------------------------------------------------------


def test_ml_models_response_keys_match_the_documented_frontend_contract(client):
    """`frontend/src/api/types.ts`'s `ModelInfo`/`ModelsResponse`
    interfaces mirror exactly this shape -- all 10 `ModelInfo` fields,
    not just the `class_labels`/`model_version` pair Steps 1 and 3
    happened to check. `feature_names`/`n_features` are additionally
    cross-checked against the real, canonical
    `ml.stentguard_ml.features.loader.MODEL_FEATURE_COLUMNS` (never
    hand-duplicated), proving the served model's own advertised feature
    schema hasn't drifted from what `POST /ml/predict` actually expects.
    """
    artifacts_before = _snapshot_frozen_artifacts()

    response = client.get("/ml/models")
    assert response.status_code == 200
    body = response.json()

    assert set(body.keys()) == {"models"}
    assert len(body["models"]) == 1
    entry = body["models"][0]

    assert set(entry.keys()) == {
        "model_version",
        "model_type",
        "dataset_version",
        "class_labels",
        "feature_names",
        "n_features",
        "hyperparameters",
        "final_test_metrics",
        "software_versions",
        "created_at",
    }
    assert entry["class_labels"] == ["healthy", "mild", "moderate", "severe"]
    assert entry["feature_names"] == list(MODEL_FEATURE_COLUMNS)
    assert entry["n_features"] == len(MODEL_FEATURE_COLUMNS)
    assert isinstance(entry["hyperparameters"], dict)
    assert isinstance(entry["final_test_metrics"], dict)
    assert isinstance(entry["software_versions"], dict)
    assert all(isinstance(v, str) for v in entry["software_versions"].values())

    assert _snapshot_frozen_artifacts() == artifacts_before, "GET /ml/models modified a frozen artifact"


def test_ml_models_response_never_leaks_a_filesystem_path_or_traceback(client):
    """`backend/app/schemas/model.py`'s own module docstring states an
    explicit contract: `ModelInfo` "excludes filesystem paths, content
    hashes... per this step's explicit 'do not expose filesystem
    paths/absolute artifact locations' rule." That promise is unit-
    tested at the schema level already, but never verified end-to-end
    against the real, full-stack HTTP response body until now --
    `hyperparameters`/`final_test_metrics` are free-form dicts read
    straight from the persisted manifest, so a future manifest change
    accidentally embedding a path is exactly the kind of drift only a
    real, non-mocked response-body scan like this one would catch.
    """
    artifacts_before = _snapshot_frozen_artifacts()

    response = client.get("/ml/models")
    assert response.status_code == 200
    raw_text = json.dumps(response.json())

    for leak_indicator in ("/home/", str(_REPO_ROOT), "Traceback", ".joblib", ".parquet", "site-packages"):
        assert leak_indicator not in raw_text, f"GET /ml/models response leaked {leak_indicator!r}"

    assert _snapshot_frozen_artifacts() == artifacts_before, "GET /ml/models modified a frozen artifact"
