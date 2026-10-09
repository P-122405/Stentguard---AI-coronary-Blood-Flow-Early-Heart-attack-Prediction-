# StentGuard Simulation Methodology

> **Not a medical device.** See the disclaimer at the top of
> `docs/mathematical_model.md` and the root `README.md` for the project-wide
> non-clinical disclaimer. This
> document does not repeat the physics equations — see
> `docs/mathematical_model.md` for those. This document covers how the
> simulator is *wired into the running system*: session lifecycle, streaming,
> and its relationship to the ML inference path.

## 1. Scope of this document

`docs/mathematical_model.md` is the authoritative specification for the
physics itself (Hagen–Poiseuille resistance, the stenosis/stent parameter
model, unit conversions, validation plan). This document instead describes
the **engineering methodology** around that model: how a scenario becomes a
running session, how state is streamed to a client, and how the simulator's
output feeds the ML inference path. Source of truth throughout is the code
under `simulation/stentguard_sim/`, `backend/app/services/simulation_session.py`,
and `backend/app/services/simulation_stream.py`.

## 2. Simulation lifecycle

`simulation.stentguard_sim.solver.run_simulation(scenario: ScenarioParams)` is
a **synchronous, one-shot, purely algebraic** function: given a validated
`ScenarioParams`, it builds a fixed time grid (`duration_s / timestep_s`
steps) and evaluates flow/pressure/velocity at every grid point in a single
call — there is no ODE integration, no adaptive step control, and no
incremental solver state to advance. A full 10-second run at the default
0.01 s timestep takes on the order of a few milliseconds.

This has a direct consequence for how "starting a simulation" behaves at the
API layer (see §4): there is nothing to advance in the background, because
the entire trajectory already exists the instant `run_simulation` returns.

Entry points (`simulation.stentguard_sim.scenarios.presets`):

| Function | Behavior |
|---|---|
| `simulate_scenario(name, **overrides)` | Runs one of the four named presets (`healthy`/`mild`/`moderate`/`severe`) at that class's representative `stenosis_percentage`. |
| `simulate(stenosis_percentage, ...)` | Runs any continuous stenosis percentage in `[0, 100)`. |
| `simulate_before_stent(...)` | Alias of `simulate` for a pre-stent run in a pair. |
| `simulate_after_stent(stenosis_percentage, stent_effectiveness, ...)` | Applies `physics.stent.apply_stent` to compute a residual stenosis percentage, then calls the identical simulator on that residual — stenting is a different parameter set, never a different code path. |

## 3. Scenario configuration pipeline

```
config/scenarios/*.yaml
        │  loaded + validated once (backend.app.services.scenario_registry)
        ▼
backend.app.schemas.scenario.ScenarioConfig  (pydantic, extra="forbid")
        │  backend.app.services.simulation_session._run_scenario
        ▼
simulate(...) / simulate_after_stent(...)  →  ScenarioParams  →  run_simulation
```

The registry loads every `config/scenarios/*.yaml` file at process startup
(FastAPI `lifespan` hook) and again lazily on first access if the app wasn't
started through the lifespan context (e.g. in tests); a malformed file raises
`ScenarioRegistryError` immediately rather than surfacing on some later
request. Registration key is the YAML's own `id:` field, not the filename.

`ScenarioConfig` covers `vessel`, `stenosis`, `stent`, `heart_rate_bpm`,
`duration_s`, and `tags`. Two fields present in the architecture draft's
illustrative example have no analog in the schema, by design, not oversight:

- **`stenosis.location_frac`** — the implemented model has no
  position-along-vessel concept (one lumped narrowed region, not a spatially
  resolved geometry); omitted.
- **`stent.recovery_factor` / `stent.compliance_factor`** — never
  implemented. The real stent effect is the single scalar
  `stent.effectiveness` (`physics.stent.apply_stent`'s
  `stent_effectiveness` parameter), which the schema exposes directly.

Any `ScenarioParams` field not covered by `ScenarioConfig` (e.g.
`mean_flow_ml_s`, `waveform_amplitude`, `timestep_s`, `blood_viscosity_pa_s`,
`reference_pressure_mmhg`) takes `ScenarioParams`'s own default — the same
defaults `config/scenarios/*.yaml`'s covered fields were themselves derived
from.

## 4. Session model: why "start" runs the whole simulation immediately

`backend.app.services.simulation_session.SimulationSessionStore.start()` runs
the real simulator synchronously and caches the **complete** `SimulationResult`
on the returned `SimulationSession`. This is a direct consequence of §2: since
the engine has no incremental/streamable state, "starting a session" means
computing the whole trajectory up front and keeping it in memory for later
replay. Sessions live in a plain in-memory `dict` (`SimulationSessionStore`),
keyed by a UUID `session_id`; there is no persistence across a process
restart, and no database (Section 29 scopes that to Core, not MVP).

Session status is one of exactly two REST-visible values: `running` or
`stopped` (`SessionStatus`). Stopping is idempotent — stopping an
already-stopped session is a no-op that returns its current state rather than
erroring.

## 5. Streaming: replay, not live computation

`backend.app.services.simulation_stream.stream_session` does **not** compute
anything new — it replays the already-cached trajectory from §4 over the
connected WebSocket, paced at a fixed rate:

- **Backend emit rate**: 25 Hz (`BACKEND_EMIT_HZ`), the midpoint of the
  architecture's own documented ~20–30 Hz range. Frames go out on a fixed
  schedule (one deadline every 40 ms from the start of the stream), not
  "wait 40 ms after the previous frame's work" -- the latter delivered
  ~19 Hz because each frame's own work and OS timer rounding were added to
  every interval. A deadline that lands on the same 10 ms sample as the
  previous frame sends nothing; after a stall the schedule restarts from
  the current time rather than bursting. Scoring a new ML window
  (~130–220 ms) runs in a worker thread so it does not hold up frames; the
  previous prediction is sent until the new one is ready.
- **Pacing ratio**: 1:1 sim-time-to-wall-clock — one simulated second is
  streamed over one real second, so the animation stays physiologically
  meaningful relative to the scenario's own `heart_rate_bpm`.
- **Sample selection**: each tick computes "which cached trajectory index
  corresponds to right now" via binary search over the elapsed wall-clock
  time, rather than iterating one stored point at a time. This is also what
  gives backpressure-avoidance for free: a slow send loop simply skips
  interior samples on its next tick instead of building a queue.
- **Continuous streaming (monitoring redesign)**: the stream does not end
  with the cached trajectory. After the first pass it repeats the largest
  whole number of cardiac cycles that follow Phase 3's 2-cycle warm-up (at
  75 bpm and 10 s: `[1.6 s, 9.6 s)`, 10 cycles). Because every value is a
  function of the periodic flow waveform, the sample after the wrap is the
  periodic continuation of the one before it, so pressure and flow have no
  jump at the boundary, and `t` keeps increasing (`time[idx] + loops *
  loop_length`). The stream runs until a `stop` (WS or REST) or a
  disconnect. Only a trajectory shorter than one cardiac cycle still ends
  once it has been played out.

Each `StreamFrame` push carries: `t`, `pressure` (proximal = the model's
time-varying inlet pressure; distal = the fixed reference/outlet pressure —
not a second simulated trace), `flow` (proximal and distal are identical
values, since this is a single non-branching, non-compliant lumped segment —
flow is conserved along its length at every instant), `geometry` (lumped
scalars: baseline/effective radius, vessel/stenosis length — not a spatial
node mesh, since the model has none), `ml_prediction` (see §6), and, since
the monitoring redesign, `velocity`, a `reference` block (the same vessel
simulated with 0% stenosis and no stent, at the same `t`), a `comparison`
block (differences, pressure-drop ratio, overall status) and
`ml_window_index` — see `docs/api.md`.

### Pause / resume / stop

Three client→server control actions are accepted on the same WebSocket
connection (`StreamControlMessage`, `extra="forbid"` — nothing else is
accepted): `pause` (freezes playback, tracked by an `asyncio.Event` and an
accumulated `paused_duration` so resuming doesn't jump the trajectory
forward), `resume`, and `stop` (idempotent, reuses the same
`SimulationSessionStore.stop()` the REST endpoint uses). Pause/resume state is
per-connection runtime state (`_ConnectionState`), deliberately kept separate
from the REST-visible `SessionStatus` — pausing a stream never changes a
session's `running`/`stopped` status.

### Disconnect

A client disconnect stops the session immediately — and, for a
monitoring-linked session, its `MonitoringSession` — because a continuous
stream would otherwise leave a session `running` with nobody watching. A
reconnect afterwards is refused with `4409`. A stop issued externally (a
different connection's `POST /simulation/{session_id}/stop`) is noticed at the top of the
next ~40 ms tick — at most one already-in-flight frame may still be delivered
after such an external stop; a `stop` sent on the *same* connection is
handled inline with no such delay.

## 6. Interaction with ML inference

The streaming loop reuses, and never duplicates, two pieces of existing
pipeline: `datasets.stentguard_datasets.features.extract_features_from_result`
(the same warm-up-removal + fixed-window feature extraction the offline
dataset pipeline uses — see `docs/ml_methodology.md` §2) and the process-wide
`InferenceService` singleton (`backend.app.services.inference`) that also
backs `POST /ml/predict`.

Feature windows are computed **once per session**, at connection time, over
the already-complete cached trajectory (idempotent, pure, deterministic). At
each tick, the most recently *completed* window at or before the current
elapsed time is scored; `ml_prediction` is `null` until the first complete
post-warmup window exists (a session shorter than one warm-up-plus-window
span simply never gets a prediction — not a bug). This means the same
warm-up/window policy that defines an offline feature row
(`DEFAULT_WARMUP_CYCLES=2`, `DEFAULT_WINDOW_CYCLES=2`,
`DEFAULT_STEP_CYCLES=1`, all derived from the scenario's own
`heart_rate_bpm`) governs when a live session first shows a prediction, with
no separate streaming-specific tuning.

Monitoring redesign: the prediction is scored once per newly completed
window rather than on every tick, and keeps being re-scored for the whole
continuous session. Past the cached trajectory, the window index keeps
counting one per cardiac cycle (`ml_window_index` on each frame), and
window *k* is scored with cached window *k* mod *n* — every window starts at
a whole-cycle offset and spans whole cycles of a periodic signal, so they
all carry the same features up to sample-grid alignment. The prediction is
therefore genuinely re-scored but, for a steady-state vessel, does not
change.

## 7. Session isolation and concurrency

Each session's cached `SimulationResult` and per-connection `_ConnectionState`
are independent — no state is shared across sessions. The in-memory store is
not hardened with explicit locking beyond Python's GIL guarantees for dict
operations; this is an accepted MVP-scope simplification (single-process, no
concurrent WebSocket writers to the same session in practice), not a
production-concurrency guarantee.

## 8. What this system does not simulate

Restated from `docs/mathematical_model.md` §5 in operational terms: there is
no incremental/adaptive solver to "step" in real time (§2), no branching
vessel network, no compliance/Windkessel element, and no spatial node mesh —
`geometry` in a `StreamFrame` is always the same four lumped scalars,
regardless of how visually detailed the frontend's rendering of them is. Every
simulated value is a deterministic function of scenario configuration and
elapsed time; there is no randomness anywhere in the simulation engine itself
(randomness exists only in the offline dataset *sampling* layer — see
`docs/ml_methodology.md` §1).
