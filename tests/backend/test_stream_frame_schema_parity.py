"""Frame schema parity between backend and frontend (monitoring redesign).

Two checks, together covering the Pydantic schemas, the TypeScript
types, and the frontend's runtime frame validation:

1. Every StreamFrame-related Pydantic model has exactly the same field
   names as the TypeScript interface of the same name in
   frontend/src/api/types.ts.
2. frontend/src/testUtils/sampleStreamFrame.json -- a real frame
   produced by the backend, which the frontend test suite
   (useSimulationStream.test.ts) runs through `isStreamFrame` -- has
   exactly the key structure a freshly built backend frame has. If this
   fails after a deliberate schema change, regenerate the fixture with
   `STENTGUARD_WRITE_FRAME_FIXTURE=1 pytest tests/backend/test_stream_frame_schema_parity.py`.
"""
from __future__ import annotations

import json
import os
import re
from pathlib import Path

import pytest

import backend.app.schemas.simulation as schemas
import backend.app.services.simulation_stream as stream_module
from backend.app.schemas.scenario import ScenarioConfig, StenosisConfig, StentConfig, VesselConfig
from backend.app.services.simulation_session import SimulationSessionStore
from backend.app.services.vessel_geometry_payload import (
    build_reference_vessel_geometry_payload,
    build_vessel_geometry_payload,
)

_REPO_ROOT = Path(__file__).resolve().parents[2]
TYPES_TS = _REPO_ROOT / "frontend" / "src" / "api" / "types.ts"
FRAME_FIXTURE = _REPO_ROOT / "frontend" / "src" / "testUtils" / "sampleStreamFrame.json"

PARITY_MODELS = [
    "StreamFrame",
    "PressureReading",
    "FlowReading",
    "GeometrySummary",
    "MLPredictionFrame",
    "VesselGeometryPoint",
    "VesselGeometryPayload",
    "VelocityReading",
    "ReferenceFrame",
    "ComparisonFrame",
    "ComparisonSummary",
]


def _ts_interface_fields(source: str, name: str) -> set[str]:
    match = re.search(rf"export interface {name} \{{(.*?)\n\}}", source, re.DOTALL)
    assert match, f"interface {name} not found in {TYPES_TS}"
    return set(re.findall(r"^  (\w+)\??:", match.group(1), re.MULTILINE))


@pytest.mark.parametrize("name", PARITY_MODELS)
def test_pydantic_and_typescript_fields_match(name):
    source = TYPES_TS.read_text(encoding="utf-8")
    model = getattr(schemas, name)
    assert _ts_interface_fields(source, name) == set(model.model_fields)


def test_comparison_status_literal_matches_typescript():
    source = TYPES_TS.read_text(encoding="utf-8")
    match = re.search(r"export type ComparisonStatus = ([^;]+);", source)
    assert match
    ts_values = set(re.findall(r'"([^"]+)"', match.group(1)))
    assert ts_values == set(schemas.ComparisonStatus.__args__)


def _real_frame() -> dict:
    config = ScenarioConfig(
        id="parity-fixture",
        label="Parity fixture",
        vessel=VesselConfig(radius_mm=2.0, length_mm=40.0),
        stenosis=StenosisConfig(severity_pct=80.0, length_mm=6.0),
        stent=StentConfig(present=True, effectiveness=0.6),
        heart_rate_bpm=75.0,
        duration_s=10.0,
    )
    session = SimulationSessionStore().start(config)
    prediction = schemas.MLPredictionFrame(flow_state="mild", confidence=0.9)
    frame = stream_module._build_frame(
        session,
        500,
        5.0,
        (prediction, True),
        build_vessel_geometry_payload(session),
        build_reference_vessel_geometry_payload(session.reference_result),
        2,
    )
    return frame.model_dump(mode="json")


def _structure(value):
    """Key structure only (values differ run to run in nothing but
    floating-point formatting, but only shape matters for parity)."""
    if isinstance(value, dict):
        return {k: _structure(v) for k, v in sorted(value.items())}
    if isinstance(value, list):
        return [_structure(value[0])] if value else []
    return type(value).__name__


def test_frontend_fixture_has_the_real_backend_frame_structure():
    frame = _real_frame()
    if os.environ.get("STENTGUARD_WRITE_FRAME_FIXTURE") == "1":
        FRAME_FIXTURE.write_text(json.dumps(frame, indent=2) + "\n", encoding="utf-8")
    fixture = json.loads(FRAME_FIXTURE.read_text(encoding="utf-8"))
    assert _structure(fixture) == _structure(frame)
