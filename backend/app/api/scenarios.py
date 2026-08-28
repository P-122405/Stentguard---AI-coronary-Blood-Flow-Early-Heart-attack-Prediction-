"""Scenario router (Phase 5 Step 6A; Section 26: ``GET /scenarios``
"List available scenario configs", ``GET /scenarios/{id}`` "Fetch one
scenario's full config").

Wires ``backend.app.services.scenario_registry``/
``backend.app.schemas.scenario`` into FastAPI routes. Contains no
scenario-loading, validation, or simulation logic of its own -- both
routes only ever read from the already-loaded, already-validated
registry (an in-memory ``dict[str, ScenarioConfig]``). ``{id}`` is
used exclusively as a dictionary key into that already-loaded registry
-- never to construct a filesystem path, so a path-traversal-style id
(``../../etc/passwd``) simply isn't a key in the dict and yields 404,
with zero filesystem access happening on this request path at all.
Never imports or calls
``simulation.stentguard_sim.scenarios.presets.simulate_scenario`` --
listing/fetching a scenario config never runs a simulation.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException

from backend.app.schemas.scenario import ScenarioConfig, ScenarioListResponse, ScenarioSummary
from backend.app.services.scenario_registry import get_scenario_registry

router = APIRouter(prefix="/scenarios", tags=["scenarios"])


@router.get(
    "",
    response_model=ScenarioListResponse,
    summary="List available scenario configs",
    description=(
        "Lists the already-validated scenario configs served from "
        "config/scenarios/ (Section 12), in deterministic order. Summary view "
        "only -- use GET /scenarios/{id} for one scenario's full config. Never "
        "loads, revalidates, or reloads scenario files per request: reads the "
        "same registry validated once at application startup."
    ),
)
def list_scenarios(
    registry: dict[str, ScenarioConfig] = Depends(get_scenario_registry),
) -> ScenarioListResponse:
    return ScenarioListResponse(
        scenarios=[ScenarioSummary.from_config(config) for config in registry.values()]
    )


@router.get(
    "/{scenario_id}",
    response_model=ScenarioConfig,
    summary="Fetch one scenario's full config",
    description=(
        "Returns the complete validated configuration for one scenario. "
        "`{scenario_id}` selects only from the already-loaded, in-memory "
        "registry -- it is never used to construct a filesystem path, so it "
        "cannot be used for path traversal or to read an arbitrary file. A "
        "scenario_id not present in the registry returns 404."
    ),
    responses={404: {"description": "No scenario with this id is registered."}},
)
def get_scenario(
    scenario_id: str,
    registry: dict[str, ScenarioConfig] = Depends(get_scenario_registry),
) -> ScenarioConfig:
    config = registry.get(scenario_id)
    if config is None:
        raise HTTPException(status_code=404, detail=f"unknown scenario id: {scenario_id!r}")
    return config
