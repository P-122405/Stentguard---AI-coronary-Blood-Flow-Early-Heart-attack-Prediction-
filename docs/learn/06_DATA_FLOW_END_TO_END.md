# 06 · Data flow end to end: one heartbeat of Patient D

This chapter follows one moment of Patient D (failing stent) through the whole system: from the physics, through the stream and the alarm engine, into the screen you see. It is the chapter to read last, because it uses every earlier chapter.

The numbers below are the ones the app shows on the captured screens (see `img/17-analysis-more-detail.png` and `img/08-detail-patient-D.png`). They come from the synthetic model, not a patient.

## The setup

Patient D has an 80% narrowing in the LAD segment, treated with a DES 3.0x18mm stent whose effectiveness is 0.30. Residual narrowing after the stent is 80% × (1 − 0.30) = **56%**. The demo seed defines this in `scripts/seed_demo_patients.py`. The heart rate is 75 bpm, so one heartbeat lasts **0.8 s**.

The moment we follow is **t = 0.2 s** into a beat, a quarter of the way through the cycle, which is where flow peaks.

## Step 0: the inputs

Stored in the database as a vessel, a lesion and a stent (`backend/app/core/db.py`). When monitoring starts, `services/clinical_scenario.py` turns them into simulator inputs: baseline radius 2.0 mm, vessel length 40 mm, lesion length 6 mm, narrowing 56% (the residual after the stent), mean flow 2.0 mL/s, amplitude 0.4, heart rate 75 bpm, outlet pressure 60 mmHg.

## Step 1: the physics computes one moment

`simulation/stentguard_sim/` evaluates the formulas from `02_PHYSICS_AND_SIMULATION.md` at t = 0.2 s:

| Quantity | Calculation | Value at t = 0.2 s |
|---|---|---|
| Flow | `Q = 2.0 × (1 + 0.4 × sin(2π × 0.2 / 0.8))` | **2.8 mL/s** |
| Effective radius | `2.0 × (1 − 0.56)` | 0.88 mm |
| Extra resistance | from Equation 4, with the 56% radius | about 8.6 × 10⁷ Pa·s/m³ |
| Total resistance | `R_base + R_extra` | **1.081 × 10⁸ Pa·s/m³** |
| Pressure drop, patient | `Q × R_total` | **2.27 mmHg** at this peak |
| Pressure drop, healthy reference | `Q × R_base` | **0.47 mmHg** at this peak |
| Velocity at the narrowing | `Q / area(0.88 mm)` | **1.15 m/s** |

The **pressure-drop ratio** is the total resistance over the healthy resistance, 1.081 × 10⁸ ÷ 2.228 × 10⁷ = **4.85**. Because the flow cancels, the ratio is 4.85 at every moment of the beat, not only at this one. The ratio is the number that matters, and it is what the status uses.

Where: `simulation/stentguard_sim/solver.py` produces these values, and the healthy reference is simulated by the same code with 0% narrowing and no stent (`backend/app/services/healthy_reference.py`).

## Step 2: the backend builds one frame

`backend/app/services/simulation_stream.py` runs a `SessionRunner` for Patient D. It produces a frame about 25 times a second. Each frame is a `StreamFrame` (`backend/app/schemas/simulation.py`), and the one for our moment contains, among other things:

```
{
  "t": ...,                     // simulated seconds
  "published_at": "...",        // the one clock used everywhere
  "pressure": {"proximal": 62.27, "distal": 60.0},   // mmHg
  "flow": {"proximal": 2.80, "distal": 2.80},         // mL/s
  "velocity": {"baseline_m_s": 0.223, "stenosis_m_s": 1.151},
  "reference": { "label": "Healthy reference (simulated)", "pressure": {...}, ... },
  "comparison": {
      "patient_pressure_drop_mmhg": 2.27,
      "reference_pressure_drop_mmhg": 0.47,
      "pressure_drop_ratio": 4.85,
      "status": "significantly deviating",
      "ml_flow_state": "moderate",
      "ml_agrees_with_status": true,
      "trend": {...}
  },
  "ml_prediction": {"flow_state": "moderate", "confidence": ..., ...},
  "beat": {...}                 // the last completed heartbeat, summarised
}
```

Two things are worth noticing. The `published_at` field is stamped once, by the backend, and every chart and alarm uses that stamp. And `status` is computed here, on the server, from the ratio and the thresholds in `services/comparison.py`. The frontend never computes it.

The status comes from comparing the ratio with the two thresholds that `services/comparison.py` reads from `config/alarm_thresholds.json`. The ratio of 4.85 is above the critical line (3.25, which is +225%), so the status is "significantly deviating".

## Step 3: the ML classifier sees a finished window

Every heartbeat completes a **window** of two beats (`datasets/stentguard_datasets/windowing.py` defines the window; the live stream builds the same kind of window). When a window has finished, the stream reads its 17 feature values in the fixed `MODEL_FEATURE_COLUMNS` order (`ml/stentguard_ml/features/loader.py`). It does not recompute them.

`backend/app/services/inference.py` then calls the saved Random Forest. For Patient D's window the forest returns a predicted class of **moderate** (the chart in screenshot 17 and the ML card in screenshot 02 both show moderate), with a confidence from the class probabilities.

`comparison.py` then maps the class to a status band, moderate → significantly deviating. The physics status is also significantly deviating, so `ml_agrees_with_status` is **true**. That is why the insight panel reports "Agreed for 100% of 213 comparable readings" for Patient D.

## Step 4: the ward monitor reads the status

`backend/app/services/ward.py` runs a tick every 0.25 s. For each ward patient it reads the latest frame and does three things:

1. It stores the ratio in a 60-second history, which becomes the **sparkline** on the patient card.
2. It passes the status to the **alarm engine** (`AlarmEngine.update`).
3. It builds a summary of all seven patients for the stream.

The alarm engine's rules (`03_BACKEND.md`, section 4) decide what happens. Patient D's status changed to "significantly deviating", which is a **critical** level. The engine raises a critical alarm right away, because escalation never waits. It records a row in the alarm log with the cause "from deviating to significantly deviating" and the value 385% (the deviation at this moment, as a percentage of the healthy value). It also emits the event `ward_alarm_raised`.

Had the status dropped back, an improvement would have to hold for `clear_after_s = 10` simulated seconds before the alarm cleared (`03_BACKEND.md`, "Hysteresis, with a timeline").

## Step 5: the stream goes to the screens

Two sockets carry the data to the browser.

- **`WS /ward/stream`** sends the ward summary about 4 times a second: the seven cards, the active alarms, the log, and the thresholds. The frontend reads it with `frontend/src/hooks/useWardStream.ts`.
- **`WS /simulation/{id}/stream`** sends each frame to the detail view, about 25 times a second. The frontend reads it with `frontend/src/hooks/useSimulation.ts` and `frontend/src/detail/PatientDetail.tsx`.

A detail view opened later does not start from nothing. It first loads `GET /simulation/{id}/history` (about 30 minutes of points), then merges the live frames into the same series in `frontend/src/detail/usePatientSeries.ts`. Each live point is stamped with `published_at`, so the history and the live points line up on one clock.

## Step 6: the screens draw it

**On the Ward tab** (`img/03-ward-overview.png`):
- Patient D's card turns red, shows "+385%" and "Critical", and its sparkline stays high.
- The critical banner at the top, pinned, lists Patient D with "Pressure drop vs healthy reference: +385%" and the Notify doctor and Acknowledge buttons.
- The insights strip updates "1 Critical · 4 Warning · 2 Normal" and "Patient D - failing stent has waited 44 s".
- The sound starts. The tone repeats until someone acknowledges the alarm, unless sound is muted (`frontend/src/alarms/alarmSound.ts`). The sound cannot be shown in a screenshot.

**On the detail view** (`img/08-detail-patient-D.png`):
- The KPI card for **Current pressure drop** reads the mean of the last 10 seconds: 1.6 mmHg. The **Healthy baseline** reads 0.3 mmHg. The **Deviation** reads +385%.
- The chart draws the patient's line high, in red shading, and the healthy reference low, in the dashed line. The triangle on the top edge marks the alarm, and hovering it shows the alarm record.
- The **Insights** panel reports the time in critical, the unacknowledged time, the peak deviation, and the agreement between the ML and the physics.

## The whole path in one diagram

```
 simulation/stentguard_sim/solver.py            (formulas at t = 0.2 s)
        │  Q = 2.8 mL/s, ΔP_patient = 2.27 mmHg, ΔP_ref = 0.47 mmHg, ratio = 4.85
        ▼
 backend/app/services/simulation_stream.py      (SessionRunner, ~25 frames/s)
        │  StreamFrame + comparison.status = "significantly deviating"
        ├──────────────► completed 2-beat window ──► services/inference.py
        │                                             │ Random Forest → "moderate"
        │                                             ▼
        │                                  comparison.ml_agrees_with_status = true
        ▼
 backend/app/services/ward.py                   (WardMonitor tick, every 0.25 s)
        │  sparkline history  ·  AlarmEngine.update → raise CRITICAL (immediate)
        ├──────────────► WS /ward/stream  (~4/s) ──► useWardStream ──► WardView, WardTile,
        │                                                              CriticalBanner, AlarmLog
        └──────────────► WS /simulation/{id}/stream (~25/s) ──► useSimulation
                                                             ──► usePatientSeries ──► PatientDetail
                                                                   (SignalChart, KpiCards, PatientInsights)
```

## What is simulated in this path

- The vessel, the flow, the stent, the reference and the progression: all simulated by formulas.
- The ML class: from a model trained on simulated windows.
- The alarms and their thresholds: synthetic.
- The doctor notification: a log entry only. Nothing is sent to anyone.

Everything above is a teaching model. None of it has been checked against a real artery or a real patient.
