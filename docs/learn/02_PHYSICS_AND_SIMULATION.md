# 02 · Physics and simulation, equation by equation

This chapter walks through `docs/mathematical_model.md` in plain language. Every formula is followed by its symbols, units, an intuition, and a worked number. The worked numbers were computed with the project's own functions (`simulation/stentguard_sim/`), so they match what the app shows.

> **Synthetic model.** The model is reduced-order, one vessel, one lumped narrowing, and it is not patient-specific or clinically validated. Its parameters are labelled as literature-inspired, model assumptions, or synthetic experiment values (`docs/mathematical_model.md` §6). Nothing in this chapter is a clinical measurement.

## The default demo vessel

Every worked example uses the same vessel. These are the defaults in `simulation/stentguard_sim/parameters.py` and the seed script (`scripts/seed_demo_patients.py`):

| Symbol | Meaning | Value | Unit |
|---|---|---|---|
| `r0` | healthy (baseline) radius | 2.0 | mm |
| `L` | vessel length | 40 | mm |
| `L_sten` | length of the narrowed section (the "lesion") | 6 | mm |
| `η` (eta) | blood viscosity | 3.5 × 10⁻³ | Pa·s |
| `Q_mean` | average flow | 2.0 | mL/s |
| `A` | waveform amplitude (how much the flow swings) | 0.4 | (no unit) |
| `HR` | heart rate | 75 | beats per minute |
| `P_ref` | fixed outlet ("reference") pressure | 60 | mmHg |
| narrowing | the lesion, before any stent | 80 | % (radius) |

Unit conversion helpers live in `simulation/stentguard_sim/units.py`: 1 mm = 10⁻³ m, 1 mmHg = 133.322 Pa, 1 mL = 10⁻⁶ m³.

## Equation 1: the open area

```
A(r) = π · r²
```

- **Symbols:** `r` is a radius, `A` is the cross-sectional area of the channel.
- **Units:** `r` in metres, `A` in square metres.
- **Intuition:** the area of the hole the blood flows through. It grows with the square of the radius, so small changes in width make large changes in area.
- **Worked example:** healthy `r0 = 2 mm = 0.002 m`, so `A = π × 0.002² = 1.257 × 10⁻⁵ m²`, which is 12.57 mm².

## Equation 2: the effective radius at the narrowing

```
r_eff = r0 · (1 − stenosis_percentage / 100)        (0 ≤ stenosis_percentage < 100)
```

- **Symbols:** `stenosis_percentage` is the narrowing, as a percentage of the **radius**. `r_eff` is the radius at the narrowest point.
- **Intuition:** a 50% narrowing halves the radius. Because area goes with the square of the radius, the area drops to a quarter (see `01_MEDICAL_BACKGROUND.md`, "diameter versus area").
- **Worked example, 10%:** `r_eff = 2.0 × 0.90 = 1.80 mm`.
- **Worked example, 50%:** `r_eff = 2.0 × 0.50 = 1.00 mm`. The area is `(1.0/2.0)² = 25%` of the healthy area.
- **Worked example, 80%:** `r_eff = 0.40 mm`. The area is 4% of the healthy area.

## Equation 3: the resistance of the healthy vessel

```
R_base = 8 · η · L / (π · r0⁴)
```

- **Symbols:** `R_base` is resistance: how strongly the vessel pushes back on the flow. `η` is viscosity, `L` is length, `r0` is the healthy radius.
- **Units:** pascal-seconds per cubic metre (Pa·s/m³).
- **Intuition:** this is the Hagen–Poiseuille law for flow through a straight tube. Two things matter most: a longer tube resists more, and a narrower tube resists **enormously** more, because the radius is raised to the fourth power.
- **Worked example:** `R_base = 8 × 3.5×10⁻³ × 0.040 / (π × 0.002⁴) = 2.23 × 10⁷ Pa·s/m³`.

## Equation 4: the extra resistance from the narrowing

```
R_extra = 8 · η · L_sten / π · (1 / r_eff⁴ − 1 / r0⁴)
```

- **Symbols:** `L_sten` is the length of the narrowed section; `R_extra` is the **additional** resistance caused only by the narrowing.
- **Intuition:** the same law as Equation 3, applied to the narrow section, and then subtracting the healthy part of that section so that only the extra loss remains. When there is no narrowing, `r_eff = r0`, and the bracket is exactly zero.
- **Worked example, 10%:** `R_extra = 8 × 3.5×10⁻³ × 0.006 / π × (1/1.8⁴ − 1/2.0⁴) mm⁻⁴`, in SI, gives `R_extra ≈ 1.75 × 10⁶ Pa·s/m³`. That is about 7.9% of `R_base`.
- **Worked example, 50%:** `R_extra ≈ 5.01 × 10⁷`, which is more than twice `R_base`.

## Equation 5: the total resistance and the pressure-drop ratio

```
R_total = R_base + R_extra
ratio   = R_total / R_base   =  1 + R_extra / R_base
```

- **Intuition:** the ratio says how many times harder the patient's vessel is to push blood through than the healthy copy, at the same flow. Since both values share the same flow, the flow cancels out. That is why the status is steady over time.
- **Worked example, 10%:** `ratio = 1.0786`.
- **Worked example, 50%:** `ratio = 3.25`.
- **Worked example, 80%:** `ratio ≈ 94.6`.

## Equation 6: the flow, which drives everything

```
Q(t) = Q_mean · (1 + A · sin(2π t / T)),     T = 60 / HR
```

- **Symbols:** `Q(t)` is the flow at time `t` (seconds), `T` is the length of one heartbeat, `A` is the amplitude.
- **Units:** `Q` in mL/s (the simulator converts to m³/s internally).
- **Intuition:** the heart's pumping makes the flow rise and fall in a smooth wave. The wave is centred on the average flow `Q_mean`. Because `A < 1`, the flow never goes negative: blood does not flow backwards.
- **Worked example:** `T = 60 / 75 = 0.8 s`. At `t = 0`, `Q = 2.0 mL/s`. At `t = 0.2 s` (a quarter beat), `Q = 2.0 × (1 + 0.4 × 1) = 2.8 mL/s`. At `t = 0.6 s`, `Q = 2.0 × (1 − 0.4) = 1.2 mL/s`.

This is the only place the heartbeat enters the model. Everything else is derived from `Q(t)`.

## Equation 7: the pressure drops, and the inlet pressure

```
ΔP_base(t)  = Q(t) · R_base
ΔP_extra(t) = Q(t) · R_extra
ΔP_total(t) = ΔP_base(t) + ΔP_extra(t)
P_inlet(t)  = P_ref + ΔP_total(t)
```

- **Intuition:** pressure is pushed by flow through resistance, the way a garden hose has more pressure drop when more water flows through it. The pressure is never generated separately; it always comes from the flow.
- **Units:** pascals inside the model, converted to mmHg for display.
- **Worked example, healthy vessel, at the flow peak** (`Q = 2.8 mL/s`): `ΔP = 2.8 × 10⁻⁶ × 2.23 × 10⁷ = 62.4 Pa = 0.468 mmHg`. The inlet pressure is then `60 + 0.468 = 60.468 mmHg`.
- **Worked example, 10% narrowing at the flow peak:** `ΔP_total = 0.505 mmHg`.
- **Worked example, 50% narrowing at the flow peak:** `ΔP_total = 1.521 mmHg`.

## Equation 8: the velocities

```
v_baseline(t) = Q(t) / A(r0)
v_stenosis(t) = Q(t) / A(r_eff)
```

- **Intuition:** the same flow through a smaller area moves faster (Equation 1 plus flow conservation). This is the river-in-a-gorge effect.
- **Worked example, healthy, at the peak:** `v = 2.8 × 10⁻⁶ / (π × 0.002²) = 0.223 m/s`.
- **Worked example, 50%, at the peak:** `v_stenosis = 2.8 × 10⁻⁶ / (π × 0.001²) = 0.891 m/s`, four times the healthy value.
- **Worked example, 80%, at the peak:** `v_stenosis = 5.57 m/s`. This matches the number in the simulator's documentation.

## Equation 9: stent effect, as a parameter change

```
residual_stenosis_percentage = pre_stent_stenosis_percentage · (1 − stent_effectiveness)
```

- **Symbols:** `stent_effectiveness` runs from 0 (no effect) to 1 (all narrowing removed). It is a **project parameter**. Its default, 0.85, is a plain constant in `simulation/stentguard_sim/physics/stent.py`, and the parameter table in `docs/mathematical_model.md` §6 does not list it (Not determined from code).
- **Intuition:** the stent does not change any equation. It only lowers the input narrowing, and then the same simulator runs again. The docstring in `stent.py` says it directly: stenting is "a different parameter, never a different code path".
- **Worked example:** an 80% narrowing with effectiveness 0.85 becomes `80 × 0.15 = 12%`. With effectiveness 0.30 (Patient D) it becomes `80 × 0.70 = 56%`, which is the "Narrowing after stent 56%" shown on the Patients card.

## How a patient's waveform is generated, beat by beat

1. The simulator builds a time grid: `duration = 10 s`, `timestep = 0.01 s`, so 1001 points.
2. At each point it evaluates Equation 6 for the flow, then Equations 7 and 8 for pressure and velocity. Everything is a plain formula; there is no numerical solver and no randomness.
3. Because `Q(t)` is periodic with period `T`, the output repeats every beat. The solver's output is therefore one periodic steady state. (`simulation/stentguard_sim/solver.py`.)
4. The live stream then replays this periodic output in real time, so the curve in the app keeps moving.

**Progression over time.** Patients E, F and G have a stent whose effectiveness declines during a session. `backend/app/services/progression.py` builds a schedule of steps. Each step is a complete run of the same simulator with a slightly lower effectiveness. Steps change only at the start of a beat, and each step may lower the residual narrowing by at most 1 percentage point. This keeps the change from being an abrupt jump. The schedule is a "time-compressed, synthetic" model of restenosis. It is not biology, and the time scale is arbitrary.

## What the healthy reference patient is

The "healthy reference (simulated)" is the same vessel with **0% narrowing and no stent**, built with the same heart rate, flow, amplitude and length (`backend/app/services/healthy_reference.py`). It is simulated by the same code, so the comparison is like for like. It is a comparator, never a real person.

## The pressure-drop ratio and the deviation percentage

For each moment in a session the backend computes:

```
pressure-drop ratio  = patient ΔP_total(t) / healthy ΔP_total(t)
deviation (%)        = (pressure-drop ratio − 1) × 100
```

Because the healthy vessel has no extra resistance, its pressure drop is `Q(t) · R_base`. Dividing the patient's drop by it cancels `Q(t)` and leaves `R_total / R_base` (Equation 5). So the ratio is essentially constant across a session, and the deviation is simply the percentage extra resistance.

**Status bands** (from `backend/app/services/comparison.py`):

| Ratio | Deviation | Status |
|---|---|---|
| ≤ 1.08 | ≤ +8% | within healthy range (shown as "Normal") |
| > 1.08 and ≤ 3.25 | +8% to +225% | deviating ("Warning") |
| > 3.25 | > +225% | significantly deviating ("Critical") |

## Why +8% is about 10% narrowing, and +225% is about 50%

These thresholds were not chosen by picking round numbers. The project derived them from its own labelling convention:

- The synthetic severity classes (`docs/mathematical_model.md` §7) put the healthy/mild boundary at **10%** narrowing and the mild/moderate boundary at **50%**.
- Computing the ratio at those two radii gives the thresholds:
  - At 10%: `1 + 0.15 × ((1/0.9)⁴ − 1) = 1.0786`, which rounds to **1.08**, so the deviation is **+8%**.
  - At 50%: `1 + 0.15 × ((1/0.5)⁴ − 1) = 3.25`, so the deviation is **+225%**.
- The `0.15` comes from `L_sten / L = 6 / 40`.

So "+8%" means "the vessel behaves as if it had about 10% narrowing", and "+225%" means "about 50% narrowing". The conversion depends on the vessel geometry. For a different lesion length, the same ratio corresponds to a different percentage. This follows from the formula above; it is not stated in a code comment.

**The honesty check:** these thresholds are synthetic. They are aligned with the ML labels so the physics and the classifier speak the same language. They are **not** clinical cut-offs, and the app marks them that way (the "Synthetic thresholds, not clinically validated" note).

## Quick reference

| Symbol | Meaning | Unit |
|---|---|---|
| `r0` | healthy radius | m (shown in mm) |
| `r_eff` | radius at the narrowing | m (shown in mm) |
| `A` | area | m² |
| `L`, `L_sten` | vessel length, narrowed length | m (shown in mm) |
| `η` | viscosity | Pa·s |
| `R_base`, `R_extra`, `R_total` | resistances | Pa·s/m³ |
| `Q(t)` | flow | mL/s (m³/s internally) |
| `A` (amplitude) | waveform swing, 0 to 1 | none |
| `ΔP` | pressure drop | mmHg (Pa internally) |
| `P_ref` | outlet pressure, 60 mmHg | mmHg |
| `v` | velocity | m/s |
| `ratio` | pressure-drop ratio | none |
| deviation | (ratio − 1) × 100 | % |
