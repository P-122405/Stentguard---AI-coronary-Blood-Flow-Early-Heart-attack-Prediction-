"""The history TypeScript types (frontend/src/api/historyTypes.ts) match the Pydantic history schemas
(backend/app/schemas/history.py): same interfaces, same field names, and the status values match."""

from __future__ import annotations

import re
from pathlib import Path
from typing import get_args

from backend.app.schemas import history as schemas
from backend.app.schemas.simulation import ComparisonStatus

TS_PATH = Path(__file__).resolve().parents[2] / "frontend" / "src" / "api" / "historyTypes.ts"

MODELS = {
    "SeriesPoint": schemas.SimulationHistoryPoint,
    "SimulationHistoryResponse": schemas.SimulationHistoryResponse,
    "BeatPoint": schemas.SimulationBeatPoint,
}


def _ts_interfaces() -> dict[str, set[str]]:
    text = TS_PATH.read_text(encoding="utf-8")
    interfaces: dict[str, set[str]] = {}
    for name, body in re.findall(r"export interface (\w+) \{(.*?)\n\}", text, flags=re.S):
        interfaces[name] = set(re.findall(r"^\s+(\w+)\??:", body, flags=re.M))
    return interfaces


def test_every_history_interface_has_the_same_fields_as_its_pydantic_model():
    interfaces = _ts_interfaces()
    assert set(interfaces) == set(MODELS), "the TypeScript file and the schemas must define the same types"
    for name, model in MODELS.items():
        assert interfaces[name] == set(model.model_fields), f"{name} fields differ"


def test_status_values_match_the_backend_literal():
    text = TS_PATH.read_text(encoding="utf-8")
    assert 'import type { ComparisonStatus } from "./types";' in text
    types_text = (TS_PATH.parent / "types.ts").read_text(encoding="utf-8")
    ts_statuses = set(re.findall(r'"(within healthy range|deviating|significantly deviating)"', types_text))
    assert ts_statuses == set(get_args(ComparisonStatus))
