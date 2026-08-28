"""Scenario registry (Phase 5 Step 6A; Section 12: "A scenario
registry loads and validates every file under ``config/scenarios/``
against a pydantic schema at startup -- a malformed scenario fails
fast and visibly").

Read-only: loads and validates ``config/scenarios/*.yaml`` through
``backend.app.schemas.scenario.ScenarioConfig`` -- never writes to any
scenario file, never executes a simulation merely by loading a
scenario (``simulation.stentguard_sim.scenarios.presets.simulate_scenario``
is never imported or called here), and never mutates the config
directory.

Deliberately placed under ``backend/`` rather than
``simulation/stentguard_sim/scenarios/``: although Section 31's
directory-ownership table scopes "Physics only (Sections 10-13)" --
which technically includes Section 12 -- to ``simulation/``, this
registry is pure config-file I/O + validation for API purposes, and
``simulation/`` is a protected path for this step. See the Step 6A
report for this placement decision.

Caching mirrors ``backend.app.services.inference``'s own process-wide
singleton pattern exactly (``get_scenario_registry`` /
``reset_scenario_registry_cache``) -- no second, competing cache
mechanism.
"""
from __future__ import annotations

from pathlib import Path

import yaml
from pydantic import ValidationError

from backend.app.schemas.scenario import ScenarioConfig

_REPO_ROOT = Path(__file__).resolve().parents[3]
SCENARIOS_DIR = _REPO_ROOT / "config" / "scenarios"


class ScenarioRegistryError(ValueError):
    """Raised when a scenario file is missing, malformed, fails schema
    validation, or when two scenario files declare the same id. A
    single, stable exception type a startup hook or route can catch
    without needing to distinguish YAML-syntax errors from pydantic
    validation errors -- both are "this scenario is malformed"."""


def _load_scenario_file(path: Path) -> ScenarioConfig:
    """Read and validate one scenario YAML file. Never writes to
    `path`, never executes a simulation.

    The scenario's ``id`` comes from the YAML's own ``id:`` field --
    the established convention this project already uses for other
    identifiers (e.g. dataset/model/experiment ids are always fields
    inside the artifact, never re-derived from a filename). The
    filename itself carries no semantic weight beyond being "a new
    YAML file" (Section 12: "New scenarios are always new YAML
    files"); a scenario file is free to be named differently from its
    own id. This is deliberate, not an oversight: requiring
    id == filename-stem would make two different files ever legitimately
    colliding on the same id -- exactly what `load_scenario_registry`'s
    duplicate-id check below exists to catch -- structurally
    impossible, since two files in one directory can never share a
    filename.
    """
    try:
        raw = yaml.safe_load(path.read_text())
    except yaml.YAMLError as exc:
        raise ScenarioRegistryError(f"malformed YAML in {path.name}: {exc}") from exc

    if not isinstance(raw, dict):
        raise ScenarioRegistryError(
            f"{path.name} must contain a YAML mapping at the top level, got {type(raw).__name__}"
        )

    try:
        return ScenarioConfig.model_validate(raw)
    except ValidationError as exc:
        raise ScenarioRegistryError(f"invalid scenario config in {path.name}: {exc}") from exc


def load_scenario_registry(scenarios_dir: Path = SCENARIOS_DIR) -> dict[str, ScenarioConfig]:
    """Load and validate every ``*.yaml`` file under `scenarios_dir`,
    keyed by scenario id, in deterministic (sorted-filename) order.

    Never executes a simulation, never writes to any file. Raises
    `ScenarioRegistryError` on a missing directory, a malformed/invalid
    file, or a duplicate id -- fails fast rather than silently
    skipping a bad file.
    """
    if not scenarios_dir.exists():
        raise ScenarioRegistryError(f"scenarios directory not found: {scenarios_dir}")

    registry: dict[str, ScenarioConfig] = {}
    for path in sorted(scenarios_dir.glob("*.yaml")):
        config = _load_scenario_file(path)
        if config.id in registry:
            raise ScenarioRegistryError(f"duplicate scenario id {config.id!r} (in {path.name})")
        registry[config.id] = config
    return registry


_registry_singleton: dict[str, ScenarioConfig] | None = None


def get_scenario_registry() -> dict[str, ScenarioConfig]:
    """Process-wide singleton, loaded once and reused -- the same
    "load once, reuse via dependency injection" pattern
    `backend.app.services.inference.get_inference_service` already
    establishes. Unlike the ML model (lazily loaded on first request),
    Section 12 calls for scenarios to be validated *at startup*; the
    app's `lifespan` hook (`backend/app/main.py`) calls this once
    eagerly so a malformed scenario fails the app's startup visibly.
    This function still lazily loads on first call regardless (so
    routes/tests work correctly even without a lifespan context),
    making both call patterns safe.

    Passes the module-global `SCENARIOS_DIR` explicitly (a live lookup
    at call time) rather than relying on `load_scenario_registry`'s own
    default parameter value, which is bound once at function-definition
    time -- a test that monkeypatches `SCENARIOS_DIR` after import
    would otherwise silently have no effect on this no-argument call.
    """
    global _registry_singleton
    if _registry_singleton is None:
        _registry_singleton = load_scenario_registry(SCENARIOS_DIR)
    return _registry_singleton


def reset_scenario_registry_cache() -> None:
    """Test-only hook to clear the process-wide singleton between
    tests. Never called from production code."""
    global _registry_singleton
    _registry_singleton = None
