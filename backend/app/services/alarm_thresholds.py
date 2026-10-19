"""The one place the synthetic alarm thresholds come from: config/alarm_thresholds.json.

The status thresholds (`comparison.py`) and the ward alarm engine both read this file, so a
change here moves the status, the alarms and the hysteresis together. The file is validated
once, at import: a bad file stops the backend from starting rather than alarming wrongly.

These are synthetic, non-clinical thresholds. They are not clinical thresholds.
"""

from __future__ import annotations

import json
from pathlib import Path

from pydantic import BaseModel, Field, model_validator

_REPO_ROOT = Path(__file__).resolve().parents[3]
ALARM_THRESHOLDS_PATH = _REPO_ROOT / "config" / "alarm_thresholds.json"


class AlarmThresholds(BaseModel):
    warning_deviation_pct: float = Field(gt=0)
    critical_deviation_pct: float = Field(gt=0)
    # What the thresholds mean in narrowing terms, for labels only (the simulator's synthetic severity bins).
    warning_narrowing_pct: float = Field(gt=0)
    critical_narrowing_pct: float = Field(gt=0)
    clear_after_s: float = Field(ge=0)

    @model_validator(mode="after")
    def _critical_is_above_warning(self) -> "AlarmThresholds":
        if self.critical_deviation_pct <= self.warning_deviation_pct:
            raise ValueError("critical_deviation_pct must be greater than warning_deviation_pct")
        return self

    @property
    def within_healthy_range_max_ratio(self) -> float:
        """The pressure-drop ratio at the warning threshold (deviation 8% is ratio 1.08)."""
        return 1 + self.warning_deviation_pct / 100

    @property
    def deviating_max_ratio(self) -> float:
        """The pressure-drop ratio at the critical threshold (deviation 225% is ratio 3.25)."""
        return 1 + self.critical_deviation_pct / 100


def load_alarm_thresholds(path: Path = ALARM_THRESHOLDS_PATH) -> AlarmThresholds:
    data = json.loads(path.read_text(encoding="utf-8"))
    data.pop("_comment", None)
    return AlarmThresholds.model_validate(data)


ALARM_THRESHOLDS = load_alarm_thresholds()
