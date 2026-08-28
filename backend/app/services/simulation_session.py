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
from simulation.stentguard_sim.results import SimulationResult
from simulation.stentguard_sim.scenarios.presets import simulate, simulate_after_stent


class SessionNotFoundError(KeyError):
    """Raised when a `session_id` does not exist in the store."""


@dataclass
class SimulationSession:
    """One simulation session. `result` holds the complete,
    already-computed trajectory (never recomputed after `start`) --
    not yet exposed through any API response in this step; a later
    WebSocket step is what streams it out.
    """

    session_id: str
    scenario_id: str
    status: SessionStatus
    created_at: str
    result: SimulationResult
    stopped_at: str | None = None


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

    def start(self, scenario_config: ScenarioConfig) -> SimulationSession:
        """Run `scenario_config` (via the real simulator) and register
        a new session for it. Never reuses or mutates an existing
        session; always a fresh session_id."""
        result = _run_scenario(scenario_config)
        session = SimulationSession(
            session_id=str(uuid.uuid4()),
            scenario_id=scenario_config.id,
            status=SessionStatus.RUNNING,
            created_at=datetime.now(timezone.utc).isoformat(),
            result=result,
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
