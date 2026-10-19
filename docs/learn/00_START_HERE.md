# 00 · Start here

This guide explains StentGuard from the ground up. It is written for someone who knows Java and MERN-style web apps, but has no medical background and no machine-learning background. Read it in the order given at the bottom of this page.

> **Synthetic only.** StentGuard is a research prototype. Every patient in it is simulated, every alarm is simulated, and the thresholds are synthetic and not clinically validated. Nothing here has been checked against real patients, and it must never be presented as a diagnostic tool.

## What the project is

StentGuard is a ward-monitoring dashboard for stented coronary patients, built entirely on simulation.

- A **coronary artery** is a blood vessel that feeds the heart muscle. Sometimes it narrows (this is called **stenosis**). A small metal mesh tube called a **stent** is often placed inside a narrowed artery to hold it open.
- A stent can fail. The artery can narrow again inside the stent (**in-stent restenosis**).
- StentGuard simulates a set of these stented arteries, one per simulated patient, and watches each one. It compares every patient's artery with a **healthy reference**: the same artery, with no narrowing and no stent.
- When a patient's artery deviates from the healthy reference by more than a set amount, StentGuard raises a **warning**. A larger deviation raises a **critical** alarm, with a sound, a pinned banner, and an acknowledge button.
- Each patient also gets an **ML assessment**: a classifier trained on the same kind of simulated data, which predicts a severity class. Its answer is shown next to the physics result and flagged when the two disagree.

The "ward" in the name is a figure of speech. The app shows seven demonstration patients (A to G) on one screen, the way a nurse station would show a ward's bedside monitors.

## The problem it tries to illustrate

Real ward monitoring is hard for two reasons:

1. **Too many signals at once.** A ward has many patients, and each produces streams of numbers that change every second. A person cannot watch them all.
2. **Knowing "normal" matters.** A reading of "pressure drop 12 mmHg" means nothing on its own. It only becomes useful when compared with what a healthy vessel would show.

StentGuard's answer is: simulate a healthy reference beside every patient, reduce everything to one comparable number (the **pressure-drop ratio**, and its percentage form, the **deviation**), and alarm on that number with clear rules. It then shows *why* the alarm fired.

The project is also a demonstration of how a software system like this could be built end to end: a physics model, a streaming backend, alarm rules, a machine-learning component, and a reactive web frontend.

## A one-page mental model

Think of StentGuard as a factory with five stages. Each stage only talks to the next one.

```
 [1] PHYSICS                 [2] STREAM                    [3] ALARMS
 Simulator computes          Backend publishes ~25         Ward engine reads each
 flow, pressure and          frames per second per         patient's status and
 velocity for a stented      patient: patient values,      decides warning/critical,
 artery and its healthy      healthy values, comparison,   with hysteresis
 reference, every beat       ML prediction, beat summary
        |                           |                              |
        v                           v                              v
 [4] ML                      [5] FRONTEND (React)
 Classifier reads 17         Ward grid, alarm banner and log,
 features summarising        patient detail chart, insights.
 each 2-beat window and      Reads frames and summaries; never
 predicts a severity class   decides alarms itself
```

Key idea to remember: **the backend decides, the frontend displays.** Alarms, statuses and ML predictions come from the backend. The frontend only computes presentation-level arithmetic (for example a percentage for a chart) and a few pure "insight" rules.

## Reading order

1. `00_START_HERE.md` (this file): the big picture.
2. `01_MEDICAL_BACKGROUND.md`: the anatomy and the vocabulary. You need this before any formula makes sense.
3. `02_PHYSICS_AND_SIMULATION.md`: the equations, one at a time, with a worked example on the demo vessel.
4. `04_ML_MODEL.md`: how the dataset is made and how the classifier works. Read before the backend so you know what the ML component is.
5. `03_BACKEND.md`: the server: files, endpoints, the stream frame, the ward, the alarms, the history, the database, the launcher.
6. `05_FRONTEND_TOUR.md`: every screen, with screenshots.
7. `06_DATA_FLOW_END_TO_END.md`: one heartbeat of Patient D, traced through every stage. Read this last; it ties everything together.
8. `07_GLOSSARY.md`: look terms up here at any time.
9. `08_VIVA_QUESTIONS.md`: forty questions with model answers, and a self-quiz.

## Where things live in the repository

| Path | What it is |
|---|---|
| `simulation/stentguard_sim/` | The physics: geometry, resistance, the waveform, the stent effect, and the solver that produces time series. |
| `backend/app/` | The FastAPI server: `api/` (routes), `services/` (logic), `schemas/` (request and response shapes), `core/` (settings and the SQLite database). |
| `ml/stentguard_ml/` | Model training, persistence, and the inference service used by the backend. |
| `datasets/stentguard_datasets/` | Synthetic dataset generation: sampling of patients, windowing, feature extraction, splitting. |
| `frontend/src/` | The React app: `components/` (screens), `detail/` (the patient detail view), `insights/` (rule-based insight text), `hooks/`, `alarms/`, `api/`. |
| `config/alarm_thresholds.json` | The one place the warning and critical thresholds live. |
| `config/scenarios/` | YAML files describing preset scenarios. |
| `docs/` | Project documentation, including `mathematical_model.md` (the physics) and this guide. |
| `scripts/` | Command-line tools: dataset generation, model training, demo seeding, patient counting. |
| `start.bat` | The one-click launcher for Windows. |
| `models/` | The trained model file (generated, not committed). |
| `data/` | Generated datasets and the SQLite database (generated, not committed). |

## Three things to say in a demo

1. "Every patient's artery is compared, moment by moment, with a healthy copy of the same artery."
2. "Alarms come from simple, explicit rules with thresholds in one config file, and an improvement must hold before an alarm clears."
3. "Everything is simulated. The machine-learning classifier is trained on that simulation, so its answers only describe the simulation."
