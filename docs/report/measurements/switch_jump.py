"""Largest frame-to-frame jump at a progression switch vs inside one beat,
for Patient E (80 % lesion, stent effectiveness 0.90 -> 0.25 over 120 s,
sigmoid), sampled at the stream's 25 Hz. Uses the same sample mapping the
stream uses (progression_sample), so the numbers are the streamed values.

Run from the repository root:
    python docs/report/measurements/switch_jump.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from backend.app.schemas.scenario import ScenarioConfig, VesselConfig, StenosisConfig, StentConfig
from backend.app.services import progression as P
from backend.app.services.simulation_session import _run_scenario

cfg = ScenarioConfig(
    id="switch-jump", label="switch jump", vessel=VesselConfig(radius_mm=2.0, length_mm=40.0),
    stenosis=StenosisConfig(severity_pct=80.0, length_mm=6.0),
    stent=StentConfig(present=True, effectiveness=0.90), heart_rate_bpm=75.0, duration_s=10.0, tags=[],
)
spec = P.ProgressionSpec(0.90, 0.25, 120.0, "sigmoid")
plan = P.build_progression_plan(cfg, spec, _run_scenario)

FRAME_S = 0.04
frames = []
t = 0.0
while t < 120.0:
    k, idx, t_wire = P.progression_sample(plan, t)
    res = plan.steps[k].result
    frames.append((k, t_wire, res.pressure_drop.total[idx], res.velocity.stenosis[idx]))
    t += FRAME_S

in_beat = {"dp": 0.0, "v": 0.0}
switch = {"dp": 0.0, "v": 0.0}
n_switch = 0
for a, b in zip(frames, frames[1:]):
    dp = abs(b[2] - a[2])
    dv = abs(b[3] - a[3])
    if b[0] == a[0]:
        in_beat["dp"] = max(in_beat["dp"], dp)
        in_beat["v"] = max(in_beat["v"], dv)
    else:
        n_switch += 1
        switch["dp"] = max(switch["dp"], dp)
        switch["v"] = max(switch["v"], dv)

print(f"frames {len(frames)}, steps {len(plan.steps)}, switches seen by frames {n_switch}")
print(f"pressure drop: largest in-beat jump {in_beat['dp']:.3f} mmHg, largest switch jump {switch['dp']:.3f} mmHg, "
      f"ratio {switch['dp'] / in_beat['dp']:.3f}")
print(f"stenosis velocity: largest in-beat jump {in_beat['v']:.3f} m/s, largest switch jump {switch['v']:.3f} m/s, "
      f"ratio {switch['v'] / in_beat['v']:.3f}")
