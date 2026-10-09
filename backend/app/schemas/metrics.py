"""Session metrics response contract (Phase 5 Step 8; Section 26:
``GET /metrics/{session_id}`` "Derived metrics summary for a
session").

ARCHITECTURE EVIDENCE AND SCOPE (see the Step 8 report for the full
trail): the MVP definition (Section 42) scopes this to "pressure, flow
rate, velocity; basic derived metrics" -- which maps field-for-field
onto ``simulation.stentguard_sim.results.SimulationResult
.summary_metrics``, a dict Phase 2 already computes and caches as part
of every simulation run (``compute_summary_metrics``, unmodified,
never recomputed here). ``resistance_total_pa_s_m3`` similarly reuses
an already-resolved scalar (``SimulationResult.parameters
.resistance_total_pa_s_m3``) -- Equation 9's "instantaneous
resistance" R(t) = ΔP(t)/Q(t) is, in this model, provably constant at
every t (ΔP(t) = Q(t)·R by the model's own linear pressure-flow
relationship -- see ``solver.run_simulation``), so the single
already-computed scalar *is* R(t), not an approximation of it.

Two of Equation 9's other named derived quantities are deliberately
**not** included, and this is a documented scope decision, not an
oversight:

- **Simulated Pressure Ratio (SPR)**: Section 17 explicitly labels
  this "Core, not MVP" ("deferred to Core so the MVP stays focused on
  one well-validated task") -- out of scope by the architecture's own
  stated phasing, not something this step chose to skip.
- **Wall shear stress (τ ≈ 4·η·Q / (π·r³))**: unlike SPR, Equation 9's
  table does not label this Core-only, but it has never been
  implemented anywhere in ``simulation.stentguard_sim`` (verified: no
  occurrence of "shear" in that package). Computing it fresh here
  would mean writing a new physics formula directly in the backend --
  exactly what Section 31's directory-ownership table forbids
  ("backend/ ... Must not contain: Physics equations ... (import,
  don't reimplement)"), and ``simulation/`` is a protected path this
  step may not modify. Reported as a gap requiring a decision (add τ
  to ``simulation.stentguard_sim.results`` first, or accept its
  absence here) rather than fabricated in the wrong layer.
"""
from __future__ import annotations

from pydantic import BaseModel, Field

from backend.app.schemas.simulation import SessionStatus
from simulation.stentguard_sim.results import SimulationResult, UNITS


class SessionMetrics(BaseModel):
    """Derived metrics summary for one simulation session -- a
    read-only view over the trajectory Step 6B already computed and
    cached at session start. Identical regardless of whether the
    session is still ``running`` or has been ``stopped``: the
    trajectory (and therefore its summary) never changes after
    creation, so there is nothing for session status to affect here.
    """

    session_id: str
    scenario_id: str
    status: SessionStatus

    mean_flow: float = Field(..., description="Mean flow rate over the run, mL/s.")
    peak_flow: float = Field(..., description="Peak flow rate over the run, mL/s.")
    min_flow: float = Field(..., description="Minimum flow rate over the run, mL/s.")
    mean_pressure: float = Field(..., description="Mean inlet pressure over the run, mmHg.")
    min_pressure: float = Field(..., description="Minimum inlet pressure over the run, mmHg.")
    max_pressure: float = Field(..., description="Maximum inlet pressure over the run, mmHg.")
    mean_velocity_baseline: float = Field(..., description="Mean baseline-segment velocity, m/s.")
    peak_velocity_baseline: float = Field(..., description="Peak baseline-segment velocity, m/s.")
    mean_velocity_stenosis: float = Field(..., description="Mean stenosis-segment velocity, m/s.")
    peak_velocity_stenosis: float = Field(..., description="Peak stenosis-segment velocity, m/s.")
    mean_pressure_drop: float = Field(..., description="Mean total pressure drop, mmHg.")
    max_pressure_drop: float = Field(..., description="Maximum total pressure drop, mmHg.")
    mean_pressure_drop_baseline: float = Field(
        ..., description="Mean pressure drop attributable to the baseline segment, mmHg."
    )
    mean_pressure_drop_stenosis_extra: float = Field(
        ..., description="Mean additional pressure drop attributable to the stenosis, mmHg."
    )
    stenosis_percentage: float = Field(
        ..., description="The actual (post-stent, if applicable) stenosis percentage used for this run."
    )
    resistance_total_pa_s_m3: float = Field(
        ...,
        description=(
            "Equation 9's 'instantaneous resistance' R(t) = dP(t)/Q(t). Constant "
            "at every t in this linear reduced-order model, so this is the "
            "single already-resolved scalar, in SI units (Pa*s/m^3) -- not "
            "converted to the mmHg/mL-s display units the other fields use."
        ),
    )
    units: dict[str, str] = Field(
        ..., description="Display units for the mmHg/mL-s/m-s fields above (see simulation.stentguard_sim.results.UNITS)."
    )
    reference: "SessionMetrics | None" = Field(
        default=None,
        description=(
            "Monitoring redesign: the same summary for this session's healthy reference -- "
            "the same vessel simulated with 0% stenosis and no stent, already cached at "
            "session start (`SimulationSession.reference_result`). Read directly from that "
            "result's own summary_metrics, never recomputed. `null` when the session has no "
            "reference; the nested object's own `reference` is always `null`."
        ),
    )

    @classmethod
    def from_result(
        cls,
        *,
        session_id: str,
        scenario_id: str,
        status: SessionStatus,
        result: SimulationResult,
        reference_result: SimulationResult | None = None,
        reference_scenario_id: str | None = None,
    ) -> "SessionMetrics":
        """Pure, read-only transform -- never recomputes anything;
        every value is read directly from the already-cached `result`
        (and, when given, `reference_result`).
        """
        metrics = result.summary_metrics
        reference = (
            cls.from_result(
                session_id=session_id,
                scenario_id=reference_scenario_id or scenario_id,
                status=status,
                result=reference_result,
            )
            if reference_result is not None
            else None
        )
        return cls(
            session_id=session_id,
            scenario_id=scenario_id,
            status=status,
            mean_flow=metrics["mean_flow"],
            peak_flow=metrics["peak_flow"],
            min_flow=metrics["min_flow"],
            mean_pressure=metrics["mean_pressure"],
            min_pressure=metrics["min_pressure"],
            max_pressure=metrics["max_pressure"],
            mean_velocity_baseline=metrics["mean_velocity_baseline"],
            peak_velocity_baseline=metrics["peak_velocity_baseline"],
            mean_velocity_stenosis=metrics["mean_velocity_stenosis"],
            peak_velocity_stenosis=metrics["peak_velocity_stenosis"],
            mean_pressure_drop=metrics["mean_pressure_drop"],
            max_pressure_drop=metrics["max_pressure_drop"],
            mean_pressure_drop_baseline=metrics["mean_pressure_drop_baseline"],
            mean_pressure_drop_stenosis_extra=metrics["mean_pressure_drop_stenosis_extra"],
            stenosis_percentage=metrics["stenosis_percentage"],
            resistance_total_pa_s_m3=result.parameters.resistance_total_pa_s_m3,
            units=dict(UNITS),
            reference=reference,
        )
