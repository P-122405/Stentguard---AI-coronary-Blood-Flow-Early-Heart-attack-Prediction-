# 01 · Medical background, with analogies

You do not need medical training for this chapter. Each term is explained with an everyday comparison, and then linked to where it appears in StentGuard.

> **Scope note.** The medical facts below are general background. StentGuard does not contain any clinical data, and it does not implement clinical decision rules. Where a number is a project choice rather than a medical fact, the text says so.

## Arteries and blood flow

**Analogy: a garden hose.** The heart is a pump, the arteries are hoses carrying water (blood) to every part of the body, and the coronary arteries are the small hoses that feed the heart muscle itself.

- Blood flows from the heart into the **aorta** (the largest artery), then into the **coronary arteries** that wrap around the outside of the heart.
- A narrow hose pushes back on the water. In the body, a narrowed artery increases the **resistance** to flow. For the same pump effort, less blood gets through.

**Where it appears in StentGuard:** the simulated vessel is the coronary artery, called "LAD segment 1" in the demo data (the LAD is the left anterior descending artery, a common site for stents). The "vessel" card on the Patients screen shows it.

## The cardiac cycle and heart rate

**Analogy: a pump with two strokes.** The heart beats in a repeating cycle:

- **Systole**: the heart muscle squeezes and pushes blood out. Pressure in the arteries peaks.
- **Diastole**: the heart relaxes and fills. Pressure falls.

The blood flow into the arteries is not steady; it pulses with each beat. Blood flow to the heart muscle itself is mostly during diastole, because the muscle squeezes shut the vessels during systole.

**Heart rate** is the number of beats per minute (bpm). A resting adult is typically 60 to 100 bpm. One beat lasts `60 / heart rate` seconds. At 75 bpm, one beat is 0.8 seconds.

**Where it appears in StentGuard:**
- The default heart rate is 75 bpm (`ScenarioParams` in `simulation/stentguard_sim/parameters.py`). The wave repeats every 0.8 s.
- The ward's "beat" summaries group the 25-per-second frames into one cardiac cycle (`simulation_stream.py`, `_beat_summary`).
- The flow curve is drawn as a repeating wave on every chart.

## Blood pressure: systolic, diastolic and mean

**Analogy: a water tower.** Pressure is the height of the water pushing outward. Blood pressure is measured in **mmHg** (millimetres of mercury), which is the same unit a clinic uses on a cuff gauge.

- **Systolic pressure**: the highest pressure in the cycle (during the squeeze). A typical value is about 120 mmHg.
- **Diastolic pressure**: the lowest pressure (during the relax). A typical value is about 80 mmHg.
- **Mean pressure**: the average over one cycle. It sits closer to the diastolic value, because the heart spends more time relaxed than squeezing. A common approximation is `diastolic + (systolic − diastolic) / 3`.

**Where it appears in StentGuard:**
- The model's inlet pressure is `P_inlet = P_ref + ΔP`, where the reference (outlet) pressure is fixed at 60 mmHg (`reference_pressure_mmhg`). The wave on top of it comes from the flow.
- The simulator reports the inlet pressure's mean, minimum and maximum (`summary_metrics` in `simulation/stentguard_sim/results.py`).
- The UI shows "Proximal" (inlet) and "Distal" (outlet) pressures on the vessel diagram. The Distal value is the fixed 60 mmHg reference.
- StentGuard does **not** model systolic and diastolic blood pressure of a person. The numbers are for the simulated vessel only.

## Atherosclerosis and plaque

**Analogy: rust inside a pipe.** Over years, fatty deposits and inflammatory material build up on the inside wall of an artery. The build-up is called **plaque**. The process is **atherosclerosis**.

- Plaque narrows the channel, like limescale narrowing a kettle pipe.
- Plaque can crack, which triggers a clot. A clot can block the artery completely. That is a heart attack.

**Where it appears in StentGuard:** the disease is represented only as a number: the percentage of narrowing (the stenosis). StentGuard does not model plaque composition, inflammation, or rupture.

## Stenosis: percentage narrowing, diameter versus area

**Analogy: a hosepipe pinched by a clamp.** A stenosis is a narrowing. Doctors describe how severe it is by a percentage.

There is an important subtlety, which matters for the physics chapter:

- **Diameter percentage** (what clinicians usually quote): how much the width of the channel has shrunk. A 50% diameter narrowing leaves half the width.
- **Area percentage**: how much of the open area is lost. The area of a circle scales with the square of the radius, so the open area after a 50% diameter narrowing is only **25%** of the original. Half the width means a quarter of the area.

**Where it appears in StentGuard:** every "% narrowing" in the app is a **radius (diameter) percentage**. The model computes `r_eff = r0 × (1 − stenosis / 100)` (see `02_PHYSICS_AND_SIMULATION.md`). The vessel card says "Min. lumen diameter 1.76 mm (56% narrowing)" for the failing stent, and that 56% is a diameter figure.

## Angioplasty and stents

**Angioplasty** is a procedure in which a thin tube (a catheter) with a deflated balloon is threaded to the narrowed artery, the balloon is inflated to push the plaque outward, and the artery is widened.

A **stent** is a small mesh tube, usually of metal, left inside the artery after the balloon to hold it open. Two common types:

- **Bare-metal stent (BMS)**: plain metal mesh. The body's healing response can grow scar tissue through the mesh, which is one cause of re-narrowing.
- **Drug-eluting stent (DES)**: the mesh slowly releases a drug that reduces the scar-tissue growth. Lower re-narrowing rates than bare-metal stents in clinical studies.

**Where it appears in StentGuard:**
- The demo stents are named "DES 3.0x18mm" (3.0 mm wide, 18 mm long), with variants such as "(failing)", "(under-expanded)", "(rapid failure)".
- The stent has one number: **effectiveness** (0 to 1). It is a project parameter, not a device specification. Effectiveness 0.85 means 85% of the pre-stent narrowing is removed. The default 0.85 is a plain constant in `simulation/stentguard_sim/physics/stent.py`. Its provenance is not recorded in the parameter table of `docs/mathematical_model.md` §6 (Not determined from code).
- StentGuard does not model the mesh struts, the drug, the stent's mechanical expansion, or the healing response. The docs say so explicitly (`docs/mathematical_model.md` §5).

## In-stent restenosis: why it happens

**Restenosis** is re-narrowing. **In-stent restenosis** means the narrowing happens inside or at the edges of the stent. The usual cause is scar-tissue growth (the body's healing response to the stent). Over time the scar tissue thickens and narrows the channel again.

**Where it appears in StentGuard:** the "progressive restenosis", "slow restenosis" and "rapid failure" demo patients. Their stent effectiveness **declines over time** according to a prescribed schedule (`backend/app/services/progression.py`). This is a time-compressed, synthetic schedule. It is not a biological model, and its time scale is arbitrary.

## How doctors detect narrowing in real life

These are the standard tools. StentGuard does not use any of them; it is a simulator.

| Tool | What it does | Plain analogy |
|---|---|---|
| **Coronary angiography** | An X-ray movie taken while a contrast dye flows through the arteries. Shows the outline of the artery. | A shadow photograph of the hose. |
| **Fractional flow reserve (FFR)** | A pressure wire is passed beyond the narrowing, and the pressure there is compared with the pressure before it, during forced maximum flow. A value of 0.80 or lower is a widely used cut-off for a narrowing that restricts blood flow. | Measuring how much water pressure is left after a clamp, when the tap is fully open. |
| **Doppler ultrasound** | Sound waves measure the speed of blood flow. A faster speed through a narrowing suggests a tight spot. | A radar gun for the speed of the water. |
| **Intravascular ultrasound (IVUS)** | A tiny ultrasound probe inside the artery shows the wall and the plaque from within. | A torch inside the pipe. |

**Note:** StentGuard's pressure-drop ratio is **not** FFR, and its thresholds are **not** the FFR cut-off. The two measure related but different things. The project does not claim otherwise.

## Pressure drop across a narrowing

**Analogy: a bottleneck on a motorway.** Traffic slows at a narrowing. Pressure is pushed back by the narrowing, so the pressure just after the narrowing is lower than the pressure before it. The difference is the **pressure drop**.

- Pressure drop is larger when more blood must pass through a narrow channel.
- It is measured in mmHg.

**Where it appears in StentGuard:** `ΔP_total` is the pressure drop across the whole simulated vessel, and `ΔP_extra` is the part caused only by the narrowing. The headline number, the **pressure-drop ratio**, is the total drop divided by the healthy drop (see `02_PHYSICS_AND_SIMULATION.md`).

## Flow velocity increase at a narrowing

**Analogy: a river entering a narrow gorge.** The same volume of water must squeeze through a smaller cross-section, so it speeds up. Blood does the same.

Velocity is flow divided by open area. A narrowing that halves the diameter quarters the area, so the same flow moves four times as fast.

**Where it appears in StentGuard:** the "Stenosis velocity" chart and the "Peak velocity at the narrowing" row. At 80% narrowing with the default flow, the simulator's peak velocity at the narrowest section is about 5.6 m/s, while the healthy peak is about 0.22 m/s. The number is illustrative, but the direction is physically right.

## Pulsatility index

**Analogy: a wave's shape.** A pulsatility index measures how much a signal swings compared with its average. A higher value means a stronger pulse.

In StentGuard it is computed as `(max − min) / mean` over a window of flow or pressure. It is one of the 17 ML features (`datasets/stentguard_datasets/features.py`). Its medical meaning is a rough analogy only; StentGuard does not use it to diagnose anything.

## Why about 50% narrowing is considered significant

Clinicians often treat a narrowing of about 50% diameter as the point where it starts to limit flow noticeably, especially under stress, and where it is more likely to need treatment. This is a long-standing rule of thumb, not a sharp line. The narrowing does not restrict flow in a straight proportion, which is why measurements such as FFR exist.

**In StentGuard:** the "critical" alarm corresponds to about 50% narrowing, but **only in the simulator's own labelling convention**. The threshold is synthetic and not clinically validated (`config/alarm_thresholds.json`, and `docs/mathematical_model.md` §7). Do not present it as the clinical 50% rule.

## Quick reference: terms and where they appear

| Term | Where it appears in StentGuard |
|---|---|
| Artery / coronary artery | The simulated "LAD segment 1" vessel (Patients card, vessel card). |
| Heart rate / bpm | Default 75 bpm; the wave period; the beat summaries. |
| Systole / diastole | The wave's peak and trough; not labelled on screen. |
| Mean pressure | Mean inlet pressure in `summary_metrics`; the Metrics table. |
| Systolic / diastolic | Not modelled for a person; the inlet pressure's max and min are the simulated equivalents. |
| Plaque / atherosclerosis | Represented only as the narrowing percentage. |
| Stenosis / narrowing | The `stenosis_percentage` input; the "% narrowing" shown everywhere. |
| Diameter vs area | Narrowing is a diameter (radius) percentage; area is derived. |
| Angioplasty / stent | The stent card; "DES 3.0x18mm"; the stent effectiveness parameter. |
| Bare-metal vs drug-eluting | Only named in the docs; the model uses one effectiveness number. |
| Restenosis | The progressive demo patients (E, F, G) whose effectiveness declines over time. |
| Angiography / FFR / Doppler | Not in the app. FFR is named in this guide only for comparison. |
| Pressure drop | The headline pressure-drop ratio and the Pressure chart. |
| Velocity increase | The stenosis velocity chart and the peak velocity row. |
| Pulsatility index | Two of the 17 ML features (flow and pressure). |
| 50% significance | The critical threshold, as a synthetic equivalent. |
