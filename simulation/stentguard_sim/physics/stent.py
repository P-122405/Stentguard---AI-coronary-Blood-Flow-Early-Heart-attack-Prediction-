"""Reduced-order stent-effect model.

This is NOT a mechanical simulation of a real stent: no strut geometry,
no deployment/expansion mechanics, no tissue interaction, no thrombosis,
no endothelialization. The only thing modeled is the net conceptual
effect of a successful stenting procedure: a lower residual effective
stenosis percentage feeding into the same geometry/resistance/pressure
equations used everywhere else in this simulator. Stenting is a
different parameter, never a different code path.
"""
from __future__ import annotations

DEFAULT_STENT_EFFECTIVENESS = 0.85
"""MODEL ASSUMPTION: fraction of pre-stent severity removed. Chosen only
because it reproduces the illustrative example of ~75% -> ~11% residual
stenosis; not derived from any specific device."""


def apply_stent(pre_stent_stenosis_percentage: float, stent_effectiveness: float = DEFAULT_STENT_EFFECTIVENESS) -> float:
    """residual_stenosis% = pre_stent_stenosis% * (1 - stent_effectiveness)

    stent_effectiveness in [0, 1]: 0 = no effect, 1 = complete removal
    of the stenosis (residual = 0%).
    """
    if not (0.0 <= stent_effectiveness <= 1.0):
        raise ValueError("stent_effectiveness must satisfy 0 <= stent_effectiveness <= 1")
    if not (0.0 <= pre_stent_stenosis_percentage < 100.0):
        raise ValueError("pre_stent_stenosis_percentage must satisfy 0 <= value < 100")
    return pre_stent_stenosis_percentage * (1.0 - stent_effectiveness)
