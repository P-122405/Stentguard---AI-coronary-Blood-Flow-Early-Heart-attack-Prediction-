"""The ward TypeScript types (frontend/src/api/wardTypes.ts) match the Pydantic ward schemas.

Each interface must have exactly the fields of its Pydantic model, with the same names,
and the alarm level values must match the Literal in the backend."""

from __future__ import annotations

import re
from pathlib import Path
from typing import get_args

from backend.app.schemas import ward as schemas

TS_PATH = Path(__file__).resolve().parents[2] / "frontend" / "src" / "api" / "wardTypes.ts"

MODELS = {
    "WardRatioPoint": schemas.WardRatioPoint,
    "WardMLClass": schemas.WardMLClass,
    "WardTrend": schemas.WardTrend,
    "WardAlarmView": schemas.WardAlarmView,
    "WardPatient": schemas.WardPatient,
    "WardSnapshot": schemas.WardSnapshot,
    "WardStatus": schemas.WardStatus,
    "WardAcknowledgeResponse": schemas.WardAcknowledgeResponse,
    "WardNotifyDoctorResponse": schemas.WardNotifyDoctorResponse,
    "WardThresholds": schemas.WardThresholds,
}


def _ts_interfaces() -> dict[str, set[str]]:
    text = TS_PATH.read_text(encoding="utf-8")
    interfaces: dict[str, set[str]] = {}
    for name, body in re.findall(r"export interface (\w+) \{(.*?)\n\}", text, flags=re.S):
        interfaces[name] = set(re.findall(r"^\s+(\w+)\??:", body, flags=re.M))
    return interfaces


def test_every_ward_interface_has_the_same_fields_as_its_pydantic_model():
    interfaces = _ts_interfaces()
    assert set(interfaces) == set(MODELS), "the TypeScript file and the schemas must define the same types"
    for name, model in MODELS.items():
        assert interfaces[name] == set(model.model_fields), f"{name} fields differ"


def test_alarm_levels_match_the_backend_literal():
    text = TS_PATH.read_text(encoding="utf-8")
    ts_levels = set(re.findall(r'"(warning|critical)"', re.search(r"WardAlarmLevel = ([^;]+);", text).group(1)))
    assert ts_levels == set(get_args(schemas.AlarmLevel))
