"""Simulation session store (Phase 5 Step 6B; Section 26:
``POST /simulation/start``, ``POST /simulation/{id}/stop``).

Reuses the real Phase 2 simulation engine exactly as it already exists
-- ``simulation.stentguard_sim.scenarios.presets.simulate``/
``simulate_after_stent`` (never ``run_simulation`` directly, and never
a hand-built ``ScenarioParams``: those two entry points already own
that construction correctly, including the real
``physics.stent.apply_stent`` transform for a stented scenario). No
physics logic, stent-effect formula, or parameter default is
duplicated or reimplemented here.

See ``backend.app.schemas.simulation``'s module docstring for the
architecture-vs-implementation gap this module's design responds to:
the real engine computes a scenario's complete trajectory synchronously
in one call (a few milliseconds), so "starting" a session here means
running it immediately and caching the result -- there is no
incremental solver state to advance in the background (yet).

Storage is a plain in-memory dict -- Section 29 scopes session/run
history persistence to Core (SQLite), not MVP, so no database or file
persistence belongs here. Singleton/dependency-injection pattern
mirrors ``backend.app.services.inference``/``scenario_registry``
exactly (``get_session_store``/``reset_session_store``) -- no second,
competing store or cache mechanism.
"""
from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime, timezone

from backend.app.schemas.scenario import ScenarioConfig
from backend.app.schemas.simulation import SessionStatus
from backend.app.services.healthy_reference import healthy_reference_config
from backend.app.services.progression import ProgressionPlan, ProgressionSpec, build_progression_plan
from simulation.stentguard_sim.dense_vessel_state import DEFAULT_DENSE_NODE_COUNT, dense_vessel_state_from_result
from simulation.stentguard_sim.results import SimulationResult
from simulation.stentguard_sim.scenarios.presets import simulate, simulate_after_stent
from simulation.stentguard_sim.vessel_state import VesselState


class SessionNotFoundError(KeyError):
    """Raised when a `session_id` does not exist in the store."""


@dataclass
class SimulationSession:
    """One simulation session. `result` holds the complete,
    already-computed trajectory (never recomputed after `start`) --
    not yet exposed through any API response in this step; a later
    WebSocket step is what streams it out.

    `stent_effectiveness` (sprint fix): the real
    `ScenarioConfig.stent.effectiveness` this session was started with,
    or `None` if this scenario has no stent -- captured once at
    `start()` time from the same config `_run_scenario` already
    consumes. Closes a real bug: `dense_vessel_state_for_session`
    always had a `stent_effectiveness` parameter, but no production
    caller ever supplied it, so `VesselState.StentRegion.present` was
    `False` for every session ever run, stented or not, while the
    frontend rendered its stent overlay from a second, independently-
    fetched signal (`GET /scenarios/{id}`). Storing the real value here
    lets `vessel_geometry_payload.py` supply it for real, making
    `StentRegion`/`VesselGeometryPayload` the one signal both the
    canonical model and the frontend agree on.
    """

    session_id: str
    scenario_id: str
    status: SessionStatus
    created_at: str
    result: SimulationResult
    stopped_at: str | None = None
    stent_effectiveness: float | None = None
    monitoring_session_id: str | None = None
    """Real-time monitoring layer: the inverse pointer to
    `MonitoringSession.simulation_session_id` (Core Phase 2H), set by
    `SimulationSessionStore.start()` only when this session was started
    from `backend.app.api.monitoring.start_monitoring_session`. `None`
    for every session started via the plain `POST /simulation/start`
    path -- unchanged, unaffected. A pointer only, exactly like its
    forward counterpart: no patient/procedure/vessel data is copied
    here, only the id `simulation_stream.py` needs to know, in-memory
    and without a SQLite round-trip, whether this session is clinically
    linked at all before it ever touches `monitoring_repository`."""
    reference_result: SimulationResult | None = None
    """Monitoring redesign: the healthy reference run for this session
    -- the same vessel, heart rate and duration with 0% stenosis and no
    stent (`healthy_reference.healthy_reference_config`), simulated
    through the same `_run_scenario` path at `start()` time. It shares
    the patient run's time grid, so index `i` of both is the same `t`."""
    progression: "ProgressionPlan | None" = None
    """Simulated progression (time-compressed, synthetic): the precomputed
    step plan (`backend.app.services.progression`) when the session's stent
    has a progression; `None` otherwise, and then nothing about the
    session differs from before. `result` is the plan's first step."""


def dense_vessel_state_for_session(
    session: SimulationSession,
    idx: int,
    *,
    n_samples: int = DEFAULT_DENSE_NODE_COUNT,
    vessel_id: str | None = None,
    stent_effectiveness: float | None = None,
) -> VesselState:
    """Core Phase 2E integration seam:
    ``SimulationSession`` -> ``dense_vessel_state_from_result`` (Core
    Phase 2D, unmodified) -> the canonical ``VesselState``. Reuses
    ``session.result`` -- the exact same already-computed, already-
    cached ``SimulationResult`` the WebSocket stream layer
    (``backend.app.services.simulation_stream``) already replays --
    with zero new physics, geometry, or numerical logic: every value
    on the returned ``VesselState`` traces back to either an
    already-tested pure geometry function (2B/2C) or an
    already-computed ``SimulationResult`` field, exactly as
    ``dense_vessel_state_from_result``'s own docstring documents.

    WHY THIS MODULE, NOT ``simulation_stream.py``: that module is
    "the existing place the stream is constructed from
    ``SimulationResult``" (its own ``_build_frame``) -- but it also
    unconditionally imports ``backend.app.services.inference`` at
    module load time, which requires ``sklearn``. ``SimulationSession``
    /``SimulationSessionStore`` (this module) is the actual foundational
    session data model both the REST ``/start`` endpoint and the WS
    stream layer already build on -- ``simulation_stream.py`` already
    imports ``SimulationSession`` from here, never the reverse -- so
    placing the seam here keeps it reachable from both the REST and WS
    layers without adding a new dependency edge, and without coupling
    this integration point to ``sklearn`` any more tightly than it
    already is.

    NOT WIRED INTO THE WS WIRE PAYLOAD: ``StreamFrame``/
    ``GeometrySummary`` (``backend.app.schemas.simulation``) are
    unmodified by Phase 2E, and this function is not called anywhere
    in ``simulation_stream.py``'s per-tick loop -- computing a dense
    mesh on every emitted frame for a value nothing yet consumes would
    be wasted work with no purpose. This establishes the integration
    seam only; wiring it into the wire contract is explicitly Phase 2F
    scope, not this function's.

    ``vessel_id``/``stent_effectiveness``: ``SimulationSession`` alone
    carries neither a linked Phase 1 ``Vessel`` record id nor a
    stent-effectiveness value today -- ``ScenarioConfig.stent
    .effectiveness`` is only known at session-*start* time
    (``_run_scenario`` below already folds it into the residual
    ``stenosis_percentage`` baked into ``session.result.scenario``,
    per the existing, already-tested Phase 5 Step 6B behavior) and is
    not retained on ``SimulationSession`` itself. Exposed here as
    optional pass-throughs, mirroring ``dense_vessel_state_from_result``
    exactly, for a caller that separately has that context; wiring a
    *real* value sourced from the session itself would require adding
    a new field to ``SimulationSession`` -- a genuine but out-of-scope-
    for-this-phase data-model change, deliberately left unresolved
    rather than silently done. Both default to ``None``, matching
    today's actual honest state: no stent region, no vessel linkage.
    """
    return dense_vessel_state_from_result(
        session.result,
        idx,
        n_samples=n_samples,
        vessel_id=vessel_id,
        stent_effectiveness=stent_effectiveness,
    )


def _run_scenario(config: ScenarioConfig) -> SimulationResult:
    """Run the real simulator for `config` via the existing
    `simulate`/`simulate_after_stent` entry points. Fields Step 6A's
    `ScenarioConfig` doesn't cover (mean_flow_ml_s, waveform_amplitude,
    timestep_s, reference_pressure_mmhg, blood_viscosity_pa_s) are left
    to `ScenarioParams`'s own defaults -- the exact same defaults
    `config/scenarios/*.yaml`'s own covered fields were themselves
    derived from (see Step 6A's report), so this never introduces a
    value inconsistent with how the scenario files were authored.
    """
    overrides = dict(
        baseline_radius_mm=config.vessel.radius_mm,
        vessel_length_mm=config.vessel.length_mm,
        stenosis_length_mm=config.stenosis.length_mm,
        heart_rate_bpm=config.heart_rate_bpm,
        duration_s=config.duration_s,
    )
    if config.stent.present:
        return simulate_after_stent(
            config.stenosis.severity_pct,
            stent_effectiveness=config.stent.effectiveness,
            name=config.id,
            **overrides,
        )
    return simulate(config.stenosis.severity_pct, name=config.id, **overrides)


class SimulationSessionStore:
    """In-memory session registry. Not hardened with explicit locking
    beyond Python's own GIL guarantees for dict operations -- acceptable
    for this step's scope (single-process MVP, no concurrent WS writers
    yet); revisit if/when the WebSocket step introduces genuine
    concurrent mutation."""

    def __init__(self) -> None:
        self._sessions: dict[str, SimulationSession] = {}

    def start(
        self,
        scenario_config: ScenarioConfig,
        *,
        monitoring_session_id: str | None = None,
        progression: "ProgressionSpec | None" = None,
    ) -> SimulationSession:
        """Run `scenario_config` (via the real simulator) and register
        a new session for it. Never reuses or mutates an existing
        session; always a fresh session_id.

        `monitoring_session_id`: optional, real-time monitoring layer
        pointer (see `SimulationSession.monitoring_session_id`'s own
        docstring). Omitted by the plain `POST /simulation/start`
        caller (`backend.app.api.simulation`), unchanged; supplied by
        `backend.app.api.monitoring.start_monitoring_session`.

        `progression`: optional simulated progression (time-compressed,
        synthetic). Its steps are precomputed here (~170 ms for a 180 s
        progression at 75 bpm). Every caller is a sync route, which
        FastAPI runs in its threadpool, so this never blocks the event loop.
        """
        plan = None
        if progression is not None:
            plan = build_progression_plan(scenario_config, progression, _run_scenario)
            result = plan.steps[0].result
        else:
            result = _run_scenario(scenario_config)
        reference_result = _run_scenario(healthy_reference_config(scenario_config))
        session = SimulationSession(
            session_id=str(uuid.uuid4()),
            scenario_id=scenario_config.id,
            status=SessionStatus.RUNNING,
            created_at=datetime.now(timezone.utc).isoformat(),
            result=result,
            stent_effectiveness=scenario_config.stent.effectiveness if scenario_config.stent.present else None,
            monitoring_session_id=monitoring_session_id,
            reference_result=reference_result,
            progression=plan,
        )
        self._sessions[session.session_id] = session
        return session

    def get(self, session_id: str) -> SimulationSession:
        try:
            return self._sessions[session_id]
        except KeyError:
            raise SessionNotFoundError(session_id) from None

    def stop(self, session_id: str) -> SimulationSession:
        """End a session. Idempotent: stopping an already-stopped
        session is a no-op that returns its current (stopped) state
        rather than raising -- the architecture doesn't specify
        double-stop behavior explicitly; this choice follows the usual
        REST convention that ending an already-ended resource isn't an
        error (see the Step 6B report). Raises `SessionNotFoundError`
        for an unknown `session_id`.
        """
        session = self.get(session_id)
        if session.status is SessionStatus.RUNNING:
            session.status = SessionStatus.STOPPED
            session.stopped_at = datetime.now(timezone.utc).isoformat()
        return session

    def clear(self) -> None:
        """Test-only hook: drop every session. Never called from
        production code."""
        self._sessions.clear()


_store_singleton: SimulationSessionStore | None = None


def get_session_store() -> SimulationSessionStore:
    """Process-wide singleton, matching
    `backend.app.services.inference.get_inference_service`/
    `scenario_registry.get_scenario_registry`'s exact pattern -- one
    store, created lazily on first use, reused thereafter via
    dependency injection."""
    global _store_singleton
    if _store_singleton is None:
        _store_singleton = SimulationSessionStore()
    return _store_singleton


def reset_session_store() -> None:
    """Test-only hook to clear the process-wide singleton between
    tests. Never called from production code."""
    global _store_singleton
    _store_singleton = None
