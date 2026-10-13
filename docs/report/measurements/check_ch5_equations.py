"""Check of the Chapter 5 equations against the code (report measurement record).

Run from the repository root with the project environment:
    python docs/report/measurements/check_ch5_equations.py
Every formula is written from the report, not by calling the code under test.
"""
import math
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from simulation.stentguard_sim.parameters import ScenarioParams
from simulation.stentguard_sim.solver import run_simulation
from simulation.stentguard_sim.physics.stent import apply_stent
from simulation.stentguard_sim.scenarios.presets import classify_severity
from backend.app.services import progression as P
from backend.app.services import comparison as C
from backend.app.services import simulation_stream as S
from backend.app.services.simulation_session import _run_scenario
from backend.app.schemas.scenario import ScenarioConfig, VesselConfig, StenosisConfig, StentConfig

R0 = 2.0e-3          # m, baseline radius (5.x default)
L = 40.0e-3          # m, vessel length
LS = 6.0e-3          # m, lesion length
HR = 75.0
T = 60.0 / HR        # s
QBAR = 2.0e-6        # m^3/s (2.0 mL/s)
AMP = 0.4
ETA = 3.5e-3         # Pa s
PREF = 60.0 * 133.322  # Pa
DUR = 10.0
DT = 0.01

failures = []


def check(name, ok, detail=""):
    print(("PASS " if ok else "FAIL ") + name + ("  " + detail if detail else ""))
    if not ok:
        failures.append(name)


def rel(a, b):
    return abs(a - b) / max(abs(b), 1e-300)


# ---- Equations (5.1)-(5.9), independent formulas -------------------------
def eq_geometry(s):
    r_eff = R0 * (1 - s / 100)                       # (5.2)
    A_base = math.pi * R0 ** 2                       # (5.1)
    A_eff = math.pi * r_eff ** 2                     # (5.1)
    Rb = 8 * ETA * L / (math.pi * R0 ** 4)           # (5.3)
    Rx = 8 * ETA * LS / math.pi * (1 / r_eff ** 4 - 1 / R0 ** 4)  # (5.4)
    return r_eff, A_base, A_eff, Rb, Rx, Rb + Rx     # (5.5) for total


print("== (5.1)-(5.9): full trajectory vs independent formulas")
worst = {"flow": 0, "dP_total": 0, "dP_base": 0, "dP_extra": 0, "P_in": 0, "v_base": 0, "v_st": 0}
for s in [0.0, 4.0, 10.0, 25.0, 50.0, 56.0, 80.0, 95.0]:
    res = run_simulation(ScenarioParams(name="chk", stenosis_percentage=s))
    r_eff, Ab, Ae, Rb, Rx, Rt = eq_geometry(s)
    n = len(res.time)
    check(f"grid length at s={s}", n == 1001 and abs(res.time[-1] - DUR) < 1e-9)
    for i, t in enumerate(res.time):
        Q = QBAR * (1 + AMP * math.sin(2 * math.pi * t / T))       # (5.6)
        dPb, dPx = Q * Rb, Q * Rx                                  # (5.7)
        P_in = PREF + Q * Rt                                       # (5.8), Pa
        vb, vs = Q / Ab, Q / Ae                                    # (5.9)
        worst["flow"] = max(worst["flow"], rel(res.flow[i], Q * 1e6))
        worst["dP_total"] = max(worst["dP_total"], abs(res.pressure_drop.total[i] - (dPb + dPx) / 133.322) / 1.0)
        worst["dP_base"] = max(worst["dP_base"], abs(res.pressure_drop.baseline[i] - dPb / 133.322))
        worst["dP_extra"] = max(worst["dP_extra"], abs(res.pressure_drop.stenosis_extra[i] - dPx / 133.322))
        worst["P_in"] = max(worst["P_in"], abs(res.pressure[i] - P_in / 133.322))
        worst["v_base"] = max(worst["v_base"], rel(res.velocity.baseline[i], vb))
        worst["v_st"] = max(worst["v_st"], rel(res.velocity.stenosis[i], vs))
    if s == 0.0:
        check("(5.4) R_extra exactly 0 at s=0", Rx == 0.0, f"R_extra={Rx!r}")
        check("(5.2) r_eff == r0 at s=0", r_eff == R0)
print("   max deviations over 8 scenarios x 1001 samples:", {k: f"{v:.2e}" for k, v in worst.items()})
check("(5.6)-(5.9) flow, pressure, drops, velocities match formulas", all(v < 1e-9 for v in worst.values()))

# ---- Derived numbers quoted in the report -----------------------------
print("\n== Derived numbers (formulas) vs quoted values")
r_h = eq_geometry(0)
Rb = r_h[3]
print(f"   R_base = {Rb:.4e} Pa s/m^3")
Qpk = QBAR * (1 + AMP)
healthy_peak_mmhg = Qpk * Rb / 133.322
print(f"   healthy peak dP = {healthy_peak_mmhg:.3f} mmHg (quoted 0.47)")
check("quoted healthy peak 0.47 mmHg", round(healthy_peak_mmhg, 2) == 0.47)
for s, quoted in [(56.0, 2.27)]:
    Rt_s = eq_geometry(s)[5]
    peak = Qpk * Rt_s / 133.322
    print(f"   s={s}: peak dP = {peak:.3f} mmHg (quoted {quoted})")
    check(f"quoted peak at s={s}", round(peak, 2) == quoted)
    diff = (PREF + Qpk * Rt_s - (PREF + Qpk * Rb)) / 133.322
    print(f"   s={s}: inlet-pressure difference from healthy at peak = {diff:.2f} mmHg")
    print("   inlet difference, unrounded:", repr(diff)); check("inlet difference about 1.8 mmHg (to 1 dp)", round(diff, 1) == 1.8)

print("\n== Pressure-drop ratio (5.17)/(5.18) vs code, and quoted patient ratios")
for name, s, quoted in [("A", 80 * (1 - 0.95), 1.03), ("B", 80 * (1 - 0.85), 1.10),
                        ("C", 80 * (1 - 0.60), 1.55), ("D", 80 * (1 - 0.30), 4.85),
                        ("E start", 80 * (1 - 0.90), 1.06)]:
    Rt_s = eq_geometry(s)[5]
    ratio_formula = Rt_s / Rb
    run_p = run_simulation(ScenarioParams(name="p", stenosis_percentage=s))
    run_r = run_simulation(ScenarioParams(name="r", stenosis_percentage=0.0))
    # code: per-sample ratio, then the peak-based summary ratio used on the monitor
    code_samples = [C.pressure_drop_ratio(p, r) for p, r in zip(run_p.pressure_drop.total, run_r.pressure_drop.total) if r > 0]
    spread = max(code_samples) - min(code_samples)
    code_peak = C.pressure_drop_ratio(max(run_p.pressure_drop.total), max(run_r.pressure_drop.total))
    print(f"   patient {name}: formula R_total/R_base = {ratio_formula:.4f}, code peak ratio = {code_peak:.4f}, "
          f"per-sample spread = {spread:.1e}, quoted {quoted}")
    check(f"patient {name} ratio matches formula", rel(code_peak, ratio_formula) < 1e-9)
    check(f"patient {name} quoted ratio ({quoted}) matches", round(ratio_formula, 2) == quoted,
          f"formula rounds to {round(ratio_formula, 2)}")
    check(f"patient {name} ratio constant over the cycle", spread < 1e-9)

# Thresholds: the ratio the default vessel has at 10% and 50%
r10 = eq_geometry(10.0)[5] / Rb
r50 = eq_geometry(50.0)[5] / Rb
print(f"\n   ratio at 10%: {r10:.4f} (rounds to 1.08); ratio at 50%: {r50:.4f} (rounds to 3.25)")
check("threshold 1.08 is the ratio at 10%", round(r10, 2) == C.WITHIN_HEALTHY_RANGE_MAX_RATIO)
check("threshold 3.25 is the ratio at 50%", round(r50, 2) == C.DEVIATING_MAX_RATIO)
# Stenosis at which the ratio equals each threshold (bisection on (5.2)-(5.5))
def ratio_of(s):
    return eq_geometry(s)[5] / Rb
def solve(target):
    lo, hi = 0.0, 99.0
    for _ in range(200):
        mid = (lo + hi) / 2
        if ratio_of(mid) < target:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2
s_at_108 = solve(1.08)
s_at_325 = solve(3.25)
print(f"   stenosis where formula ratio = 1.08: {s_at_108:.2f}%; = 3.25: {s_at_325:.2f}%")
print(f"   status at 10% (code): {C.status_for_pressure_drop_ratio(r10)}; at 50% (code): {C.status_for_pressure_drop_ratio(r50)}")
check("status bands at the code thresholds", C.status_for_pressure_drop_ratio(1.08) == C.STATUS_WITHIN_HEALTHY_RANGE
      and C.status_for_pressure_drop_ratio(1.0801) == C.STATUS_DEVIATING
      and C.status_for_pressure_drop_ratio(3.25) == C.STATUS_DEVIATING
      and C.status_for_pressure_drop_ratio(3.2501) == C.STATUS_SIGNIFICANTLY_DEVIATING)

# Lumen area and velocity quoted for D
s_d = 80 * (1 - 0.30)
print(f"   D: area ratio (r_eff/r0)^2 = {(1 - s_d/100)**2*100:.2f}% (quoted 19.4); "
      f"velocity ratio (r0/r_eff)^2 = {(1/(1 - s_d/100))**2:.3f} (quoted 5.17)")

# ---- Stent (5.10) ----------------------------------------------------------
print("\n== (5.10) stent residual")
for pre in [80.0, 56.0, 50.0]:
    for e in [0.9, 0.25, 0.85, 0.6, 0.95]:
        check(f"residual pre={pre} e={e}", apply_stent(pre, e) == pre * (1 - e))

# ---- Schedule (5.20), (5.21) ----------------------------------------------
print("\n== (5.20)-(5.21) progression schedule")
K = 10.0
lo = 1 / (1 + math.exp(K / 2))
hi = 1 / (1 + math.exp(-K / 2))
def sig_formula(x):
    return (1 / (1 + math.exp(-K * (x - 0.5))) - lo) / (hi - lo)
worst_sig = max(abs(P.schedule_fraction("sigmoid", x) - sig_formula(x)) for x in [i / 1000 for i in range(1001)])
worst_lin = max(abs(P.schedule_fraction("linear", x) - x) for x in [i / 1000 for i in range(1001)])
print(f"   max |code - formula|: sigmoid {worst_sig:.2e}, linear {worst_lin:.2e}")
check("sigmoid schedule matches (5.20)", worst_sig < 1e-12)
check("linear schedule matches (5.20)", worst_lin < 1e-12)
check("sigmoid endpoints 0 and 1", abs(sig_formula(0)) < 1e-12 and abs(sig_formula(1) - 1) < 1e-12)
spec = P.ProgressionSpec(0.90, 0.25, 120.0, "sigmoid")
worst_e = max(abs(P.scheduled_effectiveness(spec, t) - (0.90 + (0.25 - 0.90) * sig_formula(min(t / 120.0, 1.0))))
              for t in [i * 0.5 for i in range(0, 300)])
check("scheduled effectiveness (5.21) matches", worst_e < 1e-12, f"max err {worst_e:.1e}")

# ---- Progression plan (5.22)-(5.23) -------------------
print("\n== (5.22)-(5.23) progression plan for Patient E")
cfg = ScenarioConfig(
    id="chk-e", label="chk", vessel=VesselConfig(radius_mm=2.0, length_mm=40.0),
    stenosis=StenosisConfig(severity_pct=80.0, length_mm=6.0),
    stent=StentConfig(present=True, effectiveness=0.90), heart_rate_bpm=75.0, duration_s=10.0, tags=[],
)
t0 = time.perf_counter()
plan = P.build_progression_plan(cfg, spec, _run_scenario)
build_s = time.perf_counter() - t0
print(f"   steps = {len(plan.steps)} (quoted 152); plan build = {build_s:.3f} s (quoted ~0.15 s)")
check("Patient E plan has 152 steps", len(plan.steps) == 152)
residuals = [st.residual_stenosis_pct for st in plan.steps]
jumps = [abs(b - a) for a, b in zip(residuals, residuals[1:])]
print(f"   largest residual step = {max(jumps):.4f} pp (limit 1.0)")
check("every step changes residual narrowing by <= 1 pp (5.22)", max(jumps) <= 1.0 + 1e-9)
check("first residual = 80*(1-0.90) = 8%", abs(residuals[0] - 8.0) < 1e-9)
check("final residual = 80*(1-0.25) = 60%", abs(residuals[-1] - 60.0) < 1e-9, f"got {residuals[-1]:.4f}")
check("residual non-decreasing (narrowing only grows)", all(b >= a - 1e-12 for a, b in zip(residuals, residuals[1:])))
# step k follows schedule from above (never lags by more than one step's allowance)
lag = [st.effectiveness - P.scheduled_effectiveness(spec, st.start_s) for st in plan.steps[1:-1]]
print(f"   effectiveness minus schedule at step starts: min {min(lag):.4f}, max {max(lag):.4f}")
check("step effectiveness never below the schedule", min(lag) > -1e-9)
# switch at flow minimum: Q minimum at t = 0.75 T = 0.6 s
print(f"   beat offset (flow minimum) = {plan.beat_offset_s:.3f} s (analytic 0.75 T = {0.75*T:.3f} s)")
check("switch at flow minimum, 0.6 s (5.23)", abs(plan.beat_offset_s - 0.75 * T) < 1e-9)
starts = [st.start_s for st in plan.steps[1:]]
check("switch times spaced one beat apart", all(abs((b - a) - T) < 1e-9 for a, b in zip(starts, starts[1:])))

# ---- Trend (5.24)-(5.26) --------------------------------------------------
print("\n== (5.24)-(5.26) trend and hysteresis")
from collections import deque


def hist_linear(rate, r_start=1.2, span=10.0, dt=0.04):
    h = deque()
    n = int(round(span / dt))
    for k in range(n + 1):
        t = k * dt
        h.append((t, r_start + rate * t))
    return h


h = hist_linear(0.01, r_start=2.0)
tr = P.compute_trend(h, (1.08, 3.25), previous="stable")
r1 = h[-1][1]
rate_formula = (h[-1][1] - h[0][1]) / (h[-1][0] - h[0][0])
secs_formula = (3.25 - r1) / rate_formula
print(f"   rate code {tr.rate_per_s:.6f} vs formula {rate_formula:.6f}; time-to-3.25 code {tr.seconds_to_next_threshold:.3f} vs formula {secs_formula:.3f}")
check("(5.24) rate matches", rel(tr.rate_per_s, rate_formula) < 1e-9)
check("(5.25) time-to-threshold matches", rel(tr.seconds_to_next_threshold, secs_formula) < 1e-9)
check("trend window is 10 s", P.TREND_WINDOW_S == 10.0)
check("warning constant is 30 s", S.TREND_WARNING_S == 30.0)
check("enter/exit constants 0.001 / 0.0005", P.TREND_ENTER_RATE_PER_S == 0.001 and P.TREND_EXIT_RATE_PER_S == 0.0005)

def expect_dir(rate, prev):
    return P.compute_trend(hist_linear(rate), (1.08, 3.25), previous=prev).direction

def formula_dir(rate, prev):
    # (5.26)
    if rate > 0.001 or (prev == "rising" and rate > 0.0005):
        return "rising"
    if rate < -0.001 or (prev == "falling" and rate < -0.0005):
        return "falling"
    return "stable"

cases = [(0.0004, "stable"), (0.0007, "stable"), (0.0007, "rising"), (0.0004, "rising"),
         (0.0006, "falling"), (-0.0007, "stable"), (-0.0007, "falling"), (-0.0004, "falling"),
         (0.002, "stable"), (-0.002, "rising"), (0.0, "rising")]
bad = [(r, p, expect_dir(r, p), formula_dir(r, p)) for r, p in cases if expect_dir(r, p) != formula_dir(r, p)]
check("hysteresis rule (5.26) matches code for 11 cases", not bad, str(bad) if bad else "")

# ---- Replay / loop (5.19) ---------------------------------------------------
print("\n== Replay loop segment (5.19)")
time_grid = run_simulation(ScenarioParams(name="loop", stenosis_percentage=80.0)).time
seg = S.compute_loop_segment(time_grid, HR)
print(f"   loop start {seg.start_s:.2f} s, cycles {seg.n_cycles}, length {seg.length_s:.2f} s, end {seg.end_s:.2f} s")
check("loop = 10 cycles from 1.6 s (ends 9.6 s)", seg.n_cycles == 10 and abs(seg.start_s - 1.6) < 1e-9 and abs(seg.end_s - 9.6) < 1e-9)
# periodicity: the sample just after the seam equals the first sample of the loop
ex = run_simulation(ScenarioParams(name="p", stenosis_percentage=80.0))
i_seam_end = round(seg.end_s / DT)
i_start = round(seg.start_s / DT)
period_idx = round(T / DT)
# value at t = end_s should equal value at t = start_s (one cycle earlier-equivalent by periodicity)
check("waveform periodic across the loop seam", abs(ex.flow[i_seam_end] - ex.flow[i_start]) < 1e-9 if i_seam_end < len(ex.flow) else True,
      f"dflow={abs(ex.flow[i_seam_end]-ex.flow[i_start]) if i_seam_end < len(ex.flow) else 'n/a'}")

# ---- Windowing (5.x) --------------------------------------------------------
print("\n== Windowing")
from datasets.stentguard_datasets.features import extract_features_from_result
rows = extract_features_from_result(ex, run_id="x")
print(f"   feature windows from one 75 bpm, 10 s run: {len(rows)}")
check("9 windows from 75 bpm run (start 1.6 s, 1.6 s window, 0.8 s step)", len(rows) == 9)

# ---- Measured single simulator call -----------------------------------------
print("\n== Measured simulator call")
N = 300
t0 = time.perf_counter()
for _ in range(N):
    run_simulation(ScenarioParams(name="t", stenosis_percentage=80.0))
per = (time.perf_counter() - t0) / N * 1000
print(f"   run_simulation default scenario: {per:.2f} ms mean over {N} calls")


# ---- (5.11) pulsatility index, (5.12) apportionment, (5.13) macro-F1, (5.14) selection, (5.19) loop map
print("\n== (5.11) pulsatility index, (5.12) apportionment, (5.13) macro-F1, (5.14) selection, (5.19) loop map")
import bisect
import random
from types import SimpleNamespace
from datasets.stentguard_datasets.features import _pulsatility_index
from datasets.stentguard_datasets.splitting import _largest_remainder_counts
from sklearn.metrics import precision_recall_fscore_support
from ml.stentguard_ml.training.model_selection import CandidateValResult, _pick_winner

rng = random.Random(1)
worst_pi = 0.0
for _ in range(200):
    xs = [rng.uniform(0.5, 3.0) for _ in range(40)]
    worst_pi = max(worst_pi, abs(_pulsatility_index(xs) - (max(xs) - min(xs)) / (sum(xs) / len(xs))))
check("(5.11) pulsatility index matches formula", worst_pi < 1e-12, f"max error {worst_pi:.1e}")


def apportion(n, fracs):
    raw = [n * f for f in fracs]
    floors = [math.floor(x) for x in raw]
    r = n - sum(floors)
    largest = set(sorted(range(len(fracs)), key=lambda k: (-(raw[k] - floors[k]), k))[:r])
    return tuple(floors[k] + (1 if k in largest else 0) for k in range(len(fracs)))


fr = (0.70, 0.15, 0.15)
bad = [n for n in range(0, 600) if apportion(n, fr) != _largest_remainder_counts(n, fr) or sum(apportion(n, fr)) != n]
check("(5.12) largest-remainder counts match formula for n = 0..599", not bad, f"mismatches at {bad[:5]}")

y_true = [rng.randrange(4) for _ in range(300)]
y_pred = [min(3, max(0, t + rng.choice([-1, 0, 0, 0, 1]))) for t in y_true]
_, _, f_lib, _ = precision_recall_fscore_support(y_true, y_pred, labels=[0, 1, 2, 3], average="macro", zero_division=0)
per_class = []
for c in range(4):
    tp = sum(1 for t, q in zip(y_true, y_pred) if t == c and q == c)
    fp = sum(1 for t, q in zip(y_true, y_pred) if t != c and q == c)
    fn = sum(1 for t, q in zip(y_true, y_pred) if t == c and q != c)
    P_ = tp / (tp + fp) if tp + fp else 0.0
    R_ = tp / (tp + fn) if tp + fn else 0.0
    per_class.append(2 * P_ * R_ / (P_ + R_) if P_ + R_ else 0.0)
f_formula = sum(per_class) / 4
check("(5.13) macro-F1 equals mean per-class F1 (library and formula)", abs(f_lib - f_formula) < 1e-12, f"{f_lib:.6f} vs {f_formula:.6f}")

cands = [
    CandidateValResult(name="logistic_regression", val_result=SimpleNamespace(macro_f1=0.573, accuracy=0.554)),
    CandidateValResult(name="random_forest", val_result=SimpleNamespace(macro_f1=0.860, accuracy=0.859)),
    CandidateValResult(name="gradient_boosting", val_result=SimpleNamespace(macro_f1=0.854, accuracy=0.852)),
]
check("(5.14) selection picks the highest macro-F1", _pick_winner(tuple(cands)).name == "random_forest")
tie = (CandidateValResult("a", SimpleNamespace(macro_f1=0.9, accuracy=0.8)),
       CandidateValResult("b", SimpleNamespace(macro_f1=0.9, accuracy=0.8)))
check("(5.14) full tie resolves to the earlier candidate", _pick_winner(tie).name == "a")
acc_break = (CandidateValResult("a", SimpleNamespace(macro_f1=0.9, accuracy=0.7)),
             CandidateValResult("b", SimpleNamespace(macro_f1=0.9, accuracy=0.8)))
check("(5.14) equal macro-F1 is broken by accuracy", _pick_winner(acc_break).name == "b")

seg_ = S.compute_loop_segment(time_grid, HR)


def t_idx(x):
    return time_grid[bisect.bisect_right(time_grid, x + 1e-12) - 1]


off_grid_mismatch = 0
on_grid_boundary = 0
prev = -1.0
monotone = True
for k in range(0, 4000):
    tau = seg_.end_s + k * 0.0173
    _, t_wire = S.stream_position(tau, time_grid, seg_)
    n_loops = math.floor((tau - seg_.start_s) / seg_.length_s)
    tau_f = tau - n_loops * seg_.length_s
    expected = t_idx(tau_f) + n_loops * seg_.length_s
    if abs(t_wire - expected) > 1e-9:
        # Only a sample-boundary rounding difference is acceptable: the folded time sits on a grid point.
        if min(abs(tau_f - g) for g in time_grid) < 1e-9:
            on_grid_boundary += 1
        else:
            off_grid_mismatch += 1
    monotone = monotone and t_wire > prev
    prev = t_wire
check("(5.19) loop mapping matches formula past the first pass (off-boundary)", off_grid_mismatch == 0,
      f"{off_grid_mismatch} off-boundary mismatches; {on_grid_boundary} sample-boundary cases")
check("(5.19) wire time strictly increases across loops", monotone)

# ---- Summary -----------------------------------------------------------------
print("\nFAILURES:", failures if failures else "none")

print("\n== Timing repeats")
plan_times = []
for _ in range(3):
    t0 = time.perf_counter()
    P.build_progression_plan(cfg, spec, _run_scenario)
    plan_times.append(time.perf_counter() - t0)
print("   plan build seconds (3 runs):", [round(x, 3) for x in plan_times])
sim_times = []
for _ in range(3):
    t0 = time.perf_counter()
    for _ in range(300):
        run_simulation(ScenarioParams(name="t", stenosis_percentage=80.0))
    sim_times.append((time.perf_counter() - t0) / 300 * 1000)
print("   run_simulation ms per call (3 x 300):", [round(x, 3) for x in sim_times])
