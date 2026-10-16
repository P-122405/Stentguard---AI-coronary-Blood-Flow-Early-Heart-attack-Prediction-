"""Batched ward ML scoring: backend/app/services/ml_batch.py, and the ward runners that use it.

The real production model is used throughout, scoring real feature windows from the
simulator (fast, short scenarios at several stenosis severities).
"""

from __future__ import annotations

import asyncio
import importlib.util
import sys
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import backend.app.core.db as db_module
import backend.app.services.simulation_stream as stream_module
from backend.app.main import app
from backend.app.schemas.inference import InferenceRequest
from backend.app.schemas.scenario import ScenarioConfig, StenosisConfig, StentConfig, VesselConfig
from backend.app.services import ml_batch
from backend.app.services.inference import InferenceService, get_inference_service
from backend.app.services.ml_batch import MLBatcher
from backend.app.services.monitoring_repository import reset_monitoring_repository
from backend.app.services.patient_repository import reset_patient_repository
from backend.app.services.procedure_repository import reset_procedure_repository
from backend.app.services.simulation_session import _run_scenario
from backend.app.services.vessel_repository import reset_vessel_repository
from backend.app.services.ward import get_ward_monitor, reset_ward_monitor
from datasets.stentguard_datasets.features import extract_features_from_result
from ml.stentguard_ml.features.loader import MODEL_FEATURE_COLUMNS

_SEED_SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "seed_demo_patients.py"
_spec = importlib.util.spec_from_file_location("seed_demo_patients", _SEED_SCRIPT)
seed = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = seed
_spec.loader.exec_module(seed)

SEVERITIES = (30.0, 55.0, 70.0)


def _wait_for(predicate, timeout_s: float = 20.0) -> None:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        if predicate():
            return
        time.sleep(0.1)
    raise AssertionError("condition not reached in time")


def _requests_for_severity(severity_pct: float) -> list[InferenceRequest]:
    config = ScenarioConfig(
        id=f"batch-test-{severity_pct:g}",
        label="Batch test scenario",
        vessel=VesselConfig(radius_mm=2.0, length_mm=40.0),
        stenosis=StenosisConfig(severity_pct=severity_pct, length_mm=6.0),
        stent=StentConfig(present=False),
        heart_rate_bpm=600.0,
        duration_s=1.0,
    )
    windows = extract_features_from_result(_run_scenario(config), run_id=config.id)
    assert windows, "the test scenario must produce at least one feature window"
    return [InferenceRequest(features=tuple(float(w[name]) for name in MODEL_FEATURE_COLUMNS)) for w in windows]


@pytest.fixture(scope="module")
def service() -> InferenceService:
    return get_inference_service()


@pytest.fixture(scope="module")
def requests() -> list[InferenceRequest]:
    """Real windows from several severities: different feature rows, so a batch mixes classes."""
    rows: list[InferenceRequest] = []
    for severity in SEVERITIES:
        rows.extend(_requests_for_severity(severity))
    return rows


class _CountingService:
    """Wraps the real service, recording how each scoring call was made."""

    def __init__(self, inner: InferenceService) -> None:
        self._inner = inner
        self.batch_sizes: list[int] = []

    @property
    def model_version(self) -> str:
        return self._inner.model_version

    def predict(self, request):
        return self._inner.predict(request)

    def predict_many(self, requests):
        self.batch_sizes.append(len(requests))
        return self._inner.predict_many(requests)


# --------------------------------------------------------------------------
# Batched results equal unbatched results, row for row.
# --------------------------------------------------------------------------


def test_predict_many_equals_predict_for_the_same_windows(service, requests):
    batched = service.predict_many(requests)
    unbatched = [service.predict(request) for request in requests]
    assert batched == unbatched
    assert len({r.flow_state for r in batched}) > 1, "the windows should cover more than one severity class"


def test_batched_scoring_through_the_batcher_equals_unbatched(service, requests):
    counting = _CountingService(service)
    batcher = MLBatcher()

    async def _run():
        return await asyncio.gather(*(batcher.score(counting, request) for request in requests))

    batched = asyncio.run(_run())
    assert batched == [service.predict(request) for request in requests]
    assert counting.batch_sizes == [len(requests)], "all windows of one tick must share one predict_proba call"


# --------------------------------------------------------------------------
# A patient joining or leaving mid-run.
# --------------------------------------------------------------------------


def test_a_patient_joining_mid_run_is_scored_on_a_later_tick(service, requests):
    counting = _CountingService(service)
    batcher = MLBatcher(tick_s=0.02)

    async def _run():
        first = asyncio.ensure_future(batcher.score(counting, requests[0]))
        await asyncio.sleep(0.2)  # the first patient's tick has passed
        second = await batcher.score(counting, requests[1])
        return await first, second

    first, second = asyncio.run(_run())
    assert first == service.predict(requests[0])
    assert second == service.predict(requests[1])
    assert counting.batch_sizes == [1, 1]


def test_a_patient_leaving_mid_run_does_not_disturb_the_others(service, requests):
    counting = _CountingService(service)
    batcher = MLBatcher(tick_s=0.05)

    async def _run():
        leaving = asyncio.ensure_future(batcher.score(counting, requests[0]))
        staying = [asyncio.ensure_future(batcher.score(counting, r)) for r in requests[1:4]]
        await asyncio.sleep(0)  # all four are queued
        leaving.cancel()  # the session ends before its tick
        results = await asyncio.gather(*staying)
        with pytest.raises(asyncio.CancelledError):
            await leaving
        return results

    results = asyncio.run(_run())
    assert results == [service.predict(r) for r in requests[1:4]]
    assert counting.batch_sizes == [3], "the leaving patient's window is not scored"


# --------------------------------------------------------------------------
# One failing window does not drop the others.
# --------------------------------------------------------------------------


class _FlakyService:
    """Fails for the requests in `bad` (by identity), both in a batch and alone."""

    def __init__(self, inner: InferenceService, bad: list[InferenceRequest]) -> None:
        self._inner = inner
        self._bad = {id(r) for r in bad}

    @property
    def model_version(self) -> str:
        return self._inner.model_version

    def predict(self, request):
        if id(request) in self._bad:
            raise RuntimeError("simulated failure for this window")
        return self._inner.predict(request)

    def predict_many(self, requests):
        if any(id(r) in self._bad for r in requests):
            raise RuntimeError("simulated failure in the batch")
        return self._inner.predict_many(requests)


def test_one_failing_window_does_not_drop_the_others(service, requests):
    chosen = requests[:4]
    flaky = _FlakyService(service, bad=[chosen[1]])
    batcher = MLBatcher()

    async def _run():
        return await asyncio.gather(*(batcher.score(flaky, r) for r in chosen), return_exceptions=True)

    results = asyncio.run(_run())
    assert isinstance(results[1], RuntimeError)
    for index in (0, 2, 3):
        assert results[index] == service.predict(chosen[index])


# --------------------------------------------------------------------------
# The ward itself: its patients' windows really are scored together.
# --------------------------------------------------------------------------


@pytest.fixture()
def seeded_client(monkeypatch):
    monkeypatch.setattr(db_module, "DB_PATH", Path(":memory:"))
    for reset in (
        db_module.reset_connection,
        reset_patient_repository,
        reset_procedure_repository,
        reset_vessel_repository,
        reset_monitoring_repository,
        reset_ward_monitor,
    ):
        reset()
    seed.seed_demo_patients(db_module.get_connection())
    with TestClient(app) as client:
        yield client
    reset_ward_monitor()


def test_ward_patients_are_scored_in_shared_batches(seeded_client, monkeypatch):
    batch_sizes: list[int] = []
    real_score_rows = ml_batch._score_rows

    def _recording(service, requests):
        batch_sizes.append(len(requests))
        return real_score_rows(service, requests)

    monkeypatch.setattr(ml_batch, "_score_rows", _recording)
    response = seeded_client.post("/ward/start")
    assert response.status_code == 200
    ward = get_ward_monitor()

    def _every_patient_has_a_prediction():
        return all(
            stream_module.runner_for(m.simulation_session_id, ward._store).latest
            and stream_module.runner_for(m.simulation_session_id, ward._store).latest.get("ml_window_index") is not None
            for m in ward._members
        )

    _wait_for(_every_patient_has_a_prediction, timeout_s=60.0)
    seeded_client.post("/ward/stop")
    assert max(batch_sizes, default=0) >= 2, f"ward windows were scored one at a time: {batch_sizes}"
