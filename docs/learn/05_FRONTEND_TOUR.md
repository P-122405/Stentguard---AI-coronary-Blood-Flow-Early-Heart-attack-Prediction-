# 05 · Frontend tour

This chapter walks through every screen the app shows, with a fresh screenshot of each. The screenshots were taken from the running app on a 1366-pixel-wide window. They live in `docs/learn/img/`.

The app has **two top-level tabs**, set in `frontend/src/App.tsx`: **Patients** and **Ward**. The single-patient analysis screen is not a third tab. It opens inside the Patients tab when you choose a patient card, and the ward's detail view is a separate screen reached from the Ward tab. The screens below cover all of them.

> **Synthetic.** Every patient, value and alarm on these screens is simulated. The thresholds quoted on screen ("warning +8%", "critical +225%") are synthetic and not clinically validated. Each screen says so.

## Screen map

```
 Header:  StentGuard · [Patients] [Ward] · Theme
   │
   ├── Patients tab  (PatientList + analysis view)
   │      ├── 1. Patient list ............................ img/01-patients-list.png
   │      └── 2. Analysis view for one patient ........... img/02-patients-analysis-D.png
   │             ├── "More detail" section (expanded) ..... img/17-analysis-more-detail.png
   │             └── Events list ........................... (inside "More detail")
   │
   └── Ward tab  (WardView)
          ├── 3. Ward overview (whole page) ............... img/03-ward-overview.png
          │      ├── Critical banner ...................... img/04-ward-critical-banner.png
          │      ├── Warning bar ......................... img/06-ward-warning-bar.png
          │      ├── Insights strip ...................... img/05-ward-insights-strip.png
          │      ├── Patient cards ....................... img/14-ward-patient-cards.png
          │      │      ├── Patient D card ................ img/15-ward-card-patient-D.png
          │      │      └── Patient B card ................ img/16-ward-card-patient-B.png
          │      └── Alarm log ........................... img/07-ward-alarm-log.png
          └── 4. Ward detail view (PatientDetail)
                 ├── Patient D, whole view ................ img/08-detail-patient-D.png
                 ├── Patient D, insights panel ............ img/09-detail-D-insights.png
                 ├── Patient D, KPI cards ................. img/11-detail-D-kpis.png
                 ├── Patient D, chart panel ............... img/12-detail-D-chart.png
                 └── Patient B, whole view ................ img/13-detail-patient-B.png
```

Screenshot 10 (`img/10-detail-D-header.png`) is a crop of the detail header, and it is readable. In the whole-view capture (08) the pinned critical banner sits on top of that header, so the patient name is hidden there. Screenshot 10 shows the header without that overlap.

## 1. Patients tab: the patient list

**Screenshot:** `img/01-patients-list.png`

Source: `frontend/src/components/PatientList.tsx`, with the data from `GET /monitoring/patient-overview`.

What each part of the screenshot shows:

- **Header.** The app name, "Intelligent Monitoring of Coronary Blood Flow -- academic research prototype", a "Research prototype" badge, the **Patients** and **Ward** tab buttons, and a theme button ("Theme: System").
- **Notice banner.** "Not a medical device. Research simulation on synthetic data only." with a "Full notice" link.
- **Heading and instruction.** "Most serious first. Select a patient to open their analysis; monitoring starts straight away." The line "Every record here is synthetic (simulated) data" appears under it.
- **One card per patient**, sorted most serious first. Each card shows:
  - the patient's label (for example "Patient D - failing stent"),
  - a status line, such as "significantly deviating (pressure drop 4.85x)", with a "progressive" tag on the progressive patients,
  - **Vessel** ("LAD segment 1"),
  - **Stent** ("DES 3.0x18mm", with a qualifier such as "(failing)"),
  - **Effectiveness** (a number from 0 to 1),
  - **Narrowing after stent** (a percentage).
- **Progression notes.** Patients E, F and G carry a note: "Simulated progression (time-compressed, synthetic): effectiveness 0.90 to 0.25 over 120 s (sigmoid). The status shown is the starting one." The status on the card is the starting status only.

Two details matter when you explain it. The narrowing after stent is `pre-stent narrowing × (1 − effectiveness)`, so Patient D's 80% narrowing with effectiveness 0.30 shows 56%. The status is computed from the physics, not typed in.

## 2. Patients tab: the analysis view

**Screenshot:** `img/02-patients-analysis-D.png` (Patient D, after about 20 seconds of monitoring).

Choosing a card runs `POST /monitoring/sessions` and then `POST /monitoring/sessions/{id}/start`, and the analysis streams from `WS /simulation/{id}/stream`. The page reads top to bottom as follows.

**Top header block ("Currently monitoring")**
- The patient label and the vessel, with the comparison "compared with: Healthy reference (simulated)".
- The stent line: "DES 3.0x18mm (failing) -- effectiveness 0.30 -- narrowing after stent 56%".
- A status pill, here **significantly deviating** in red, and a running clock (00:20).
- Buttons: **All patients** (back to the list), **Start Monitoring** (disabled while running), **Stop**, **Pause**, **Resume** (disabled), and a **RUNNING** indicator.
- The line "Monitoring is running. Stop it before starting again."

**Deviation from healthy.** A chart of the pressure-drop ratio on a logarithmic axis, from 1 to 10. The shaded bands are the three status ranges: within healthy range (green band), deviating (amber), significantly deviating (red). Two dashed threshold lines are labelled "1.08 -- limit of healthy range" and "3.25 -- limit of deviating". A legend shows the patient's current ratio (4.85x) and the healthy reference (1.00x, by definition). The note underneath says the thresholds are synthetic and non-clinical.

**Stented patient vs healthy reference.** The same vessel drawn twice, one above the other, on one shared scale.
- The top drawing is the stented patient. It shows the proximal pressure (61.7 mmHg), the distal pressure (60.0 mmHg), and the label "Min. lumen diameter 1.76 mm (56% narrowing)". A badge reads "STENT: PRESENT".
- The lower drawing is the healthy reference. Its badge reads "STENT: NOT PRESENT", with a minimum lumen diameter of 4.00 mm.
- Both drawings say "Schematic view; not to scale" and "Flow animation slowed 10x for visibility". The red particles show flow, and their speed follows the local flow area.
- A "Hide blood flow" button turns the particles off. An "About this view" disclosure explains the drawing.

**Pressure drop across the vessel** and **Velocity at the narrowest section.** Two time-series charts. Each has a solid line for the patient and a dashed line for the healthy reference. Current values are printed under each chart (1.673 mmHg and 0.848 m/s for the patient). Both axes start at zero.

**Comparison with healthy reference.** A table with three columns: *What differs*, *Difference*, and *Ratio*. It lists narrowing after stent (+56.0 percentage points), lumen area at the narrowest section, peak pressure drop (4.85x), peak velocity at the narrowing (5.17x), and resistance (4.85x). Below it, "Right now" gives the absolute pressure difference (+1.33 mmHg, +2.20%) and the flow difference (0.00 mL/s), and a paragraph that restates the status bands. A "Trend" line reads "stable (+0.0000 per s over the last 10 s)".

**ML Assessment.** A card with the predicted flow state (here **Moderate**), a confidence bar (100.0%), the model version (`random_forest_v1`), and the note that the confidence is "from a classifier trained only on synthetic simulation data -- not a diagnostic probability or medical assessment."

**More detail.** A collapsed disclosure. Its contents are in screenshot 17 below.

**Clinical Status.** Four blocks: **Patient** (label, age "--", sex "--", patient id), **Procedure** (type PCI, target vessel LAD, performed at, status completed), **Vessel** (name, baseline radius 2 mm, baseline length 40 mm, lesions and stents 1/1, a note "Modeled stenosis: 80% severity over 6 mm (simulated/research estimate, not a measured value)"), and **Monitoring Session** (status RUNNING, session id, started time).

**Footer.** "Backend online, model loaded", with Model "random_forest_v1 (random_forest)" and Dataset "0.1.0". These come from `/health`, `/ml/models` and `/datasets`.

### 2a. "More detail" (expanded)

**Screenshot:** `img/17-analysis-more-detail.png`

- **Session id** and **Vessel** ("LAD segment 1").
- **Narrowing over time.** Residual narrowing against simulation time. The patient line sits at 56%, the healthy reference at 0%. The note says no progression is recorded for this stent, so the narrowing is constant.
- **Absolute pressure (inlet).** Pressure in mmHg, on an axis that starts at 60 with a drawn break. The note explains that the absolute pressures differ by less than 2 mmHg, which is why the difference charts come first.
- **Flow.** One line, because flow is the same input for both the patient and the reference in this model. The note says there is nothing to compare.
- **Session metrics: patient vs healthy reference.** A table grouped as Pressure, Flow, Velocity, and Resistance and narrowing. Each row gives the patient value, the reference value, and the difference. For example, mean pressure drop is 1.638 mmHg for the patient and 0.338 mmHg for the reference. The difference column is patient minus reference.
- **Events.** A log entry: `comparison_status_changed`, "changed to 'significantly deviating' (pressure-drop ratio 4.85) at t=0.03s -- a synthetic, non-clinical threshold, not a diagnosis or a real-patient alert."

## 3. Ward tab: the overview

**Screenshot:** `img/03-ward-overview.png`

Source: `frontend/src/components/ward/WardView.tsx`, fed by `WS /ward/stream`. The page reads top to bottom:

1. **Ward panel.** The title "Ward", a dashed "Simulated" badge, and two lines of text: "Simulated ward: synthetic patients, simulated alarms, not a clinical alarm system." and "Warning above +8% deviation from the healthy reference, critical above +225%. An alarm clears after 10 s of improvement." These numbers come from `config/alarm_thresholds.json`.
2. **Status line.** "Monitoring 7 patients · Live".
3. **Controls.** **Start ward** (greyed out while running), **Stop ward**, **Mute sound**, and **Enable desktop alerts**. "Sound off -- click to enable" appears in place of "Mute sound" until the browser allows sound.
4. **Critical banner** (red, pinned). "1 critical alarm", then one row for Patient D: "Pressure drop vs healthy reference: +385%", "Started 44 s ago", and the buttons **Notify doctor** and **Acknowledge**. Screenshot 04 is a crop of this banner.
5. **Warning bar** (amber). One row per warning: the badge WARNING, the patient name, the cause ("Deviating at ward start", or "from within healthy range to deviating"), the time raised, and an **Acknowledge** button. Screenshot 06 is a crop of this bar.
6. **Insights strip.** Three boxes, detailed in section 3a.
7. **Patient cards grid.** Seven cards, detailed in section 3b.
8. **Alarm log.** A table, detailed in section 3c.

### 3a. Insights strip

**Screenshot:** `img/05-ward-insights-strip.png`

- **Status counts.** "1 Critical · 4 Warning · 2 Normal". The text is built by `formatStatusCounts` in `frontend/src/insights/wardInsights.ts`.
- **Longest-waiting critical.** "1 critical unacknowledged: Patient D - failing stent has waited 44 s". This is the critical alarm that has gone unacknowledged for the longest.
- **Rising fastest.** "Patient G - rapid failure: +68%, +57.7%/min". The rule for "rising" is in `frontend/src/insights/rising.ts`: at least 30 seconds of data in the last 60 seconds, a slope of at least 2% per minute, and an R² of at least 0.6.

### 3b. Patient cards

**Screenshot:** `img/14-ward-patient-cards.png` (the whole grid). Single cards: `img/15-ward-card-patient-D.png` and `img/16-ward-card-patient-B.png`.

Each card (`frontend/src/components/ward/WardTile.tsx`) shows:

- The patient name and ID, and the stent model with its qualifier.
- A **status badge**: Critical (red), Warning (amber) or Normal (green), using the colours from the status tokens in `index.css`.
- The **deviation value** as a large number, with the line "vs healthy reference".
- A **sparkline**: the recent pressure-drop ratio over about 60 seconds, drawn on a dashed 0% baseline. The card's left edge takes the status colour.
- A footer with **Trend** (stable, rising, or falling) and an **Open analysis** link that opens the detail view.

Patient D is critical at +385%. Patient B shows +10%, a warning. Patient A ("well-deployed stent") shows +3%, normal, and Patient F ("slow restenosis") shows +8%, normal but rising.

### 3c. Alarm log

**Screenshot:** `img/07-ward-alarm-log.png`

A table (`frontend/src/components/ward/AlarmLog.tsx`) with the columns **Time**, **Patient**, **Metric**, **Value**, **Level**, **Status**, and an action column. Two filter buttons, **Active only** and **All**, sit above it.

- **Level** is a Warning or Critical badge, and its tooltip gives the threshold in words.
- **Status** is **Active**, **Acknowledged**, or **Resolved**. These are derived from the alarm record by `alarmStatusOf` in `frontend/src/alarms/alarmRules.ts`.
- **Value** is the deviation at the moment the alarm was raised. For Patient E it reads +8%, which is the warning threshold.
- The **Acknowledge** button stops the sound for that alarm. It does not clear the alarm while the condition lasts.

## 4. Ward detail view

Choosing a ward card opens `frontend/src/detail/PatientDetail.tsx`. The screen is dark, and it always shows the critical banner at the top.

**Screenshot:** `img/08-detail-patient-D.png` (whole view), with crops in 09, 11, and 12.

From top to bottom:

1. **Critical banner, pinned.** Two rows in this capture: Patient G and Patient D, both critical, each with **Notify doctor** and **Acknowledge**. The banner lists every critical alarm in the ward, worst first, so a critical alarm on another patient is never hidden by this screen. The banner covers the detail header in the full capture (see the note above screenshot 10).
2. **Header** (screenshot `img/10-detail-D-header.png`). The patient name, ID and stent ("DES 3.0x18mm (failing)"), a **Critical** badge, an "ML assessment" chip reading **Moderate** labelled "model prediction, not a diagnosis", and the patient's **Notify doctor** and **Acknowledge** buttons.
3. **KPI cards** (`frontend/src/detail/KpiCards.tsx`, screenshot `img/11-detail-D-kpis.png`). Six cards:
   - **Current pressure drop**: 1.6 mmHg, the mean of the last 10 seconds.
   - **Healthy baseline**: 0.3 mmHg, the same 10 seconds in the healthy reference.
   - **Deviation from healthy**: +385%, with the threshold labels "Warning: ~10% narrowing (+8% pressure-drop ratio)" and "Critical: ~50% narrowing (+225%)".
   - **Trend, last 30 s**: an arrow and the word "stable (+0.01 mmHg)".
   - **Time in current status**: 01:01, Critical.
   - **Time since last alarm**: 01:00, the newest alarm for this patient.
4. **Chart panel** (`frontend/src/detail/SignalChart.tsx`, screenshot `img/12-detail-D-chart.png`).
   - **Metric tabs**: Deviation, Pressure drop, Stenosis velocity, Flow.
   - **Time windows**: 1 min, 5 min, 30 min, All. The active one is highlighted.
   - The chart draws the patient as a solid line and the healthy reference as a dashed line. The shading is amber while deviating and red while significantly deviating. Horizontal dashed lines mark the thresholds, labelled "warning +8%" and "critical +225%".
   - Small triangles across the top are logged alarms. Hovering one shows its record.
   - A legend line: "Solid line: this patient. Dashed line: healthy reference (simulated). Shading: amber while deviating, red while significantly deviating. Triangles: logged alarms; hover one to read it." Below it, "Synthetic thresholds, not clinically validated." and "Units: %".
5. **Insights panel** (`frontend/src/detail/PatientInsights.tsx`, screenshot `img/09-detail-D-insights.png`).
   - "Time in each status over the last 1 min 1 s", as a stacked bar, with counts for Normal, Warning and Critical.
   - Counts of **Warnings**, **Criticals**, **Acknowledged**, and **Doctor notified**.
   - **Peak deviation**: +385% at 0 s.
   - **ML and physics**: "Agreed for 100% of 213 comparable readings".
   - Up to three plain-English insight lines, most urgent first. Here they are "Critical for 1 min 1 s, unacknowledged for 1 min 0 s", "No doctor has been notified about the active critical alarm", and "Peak deviation +385% at 0 s". The rules are in `frontend/src/insights/patientInsights.ts`. Each is a fixed rule with a unit test, and no language model writes them.

### 4a. Patient B detail

**Screenshot:** `img/13-detail-patient-B.png`

Patient B is a warning, so the chart's shading is amber. The banner above shows the two criticals elsewhere in the ward.

- The disagreement note reads: "The two methods disagree: the physics comparison says **deviating**, the ML classifier says **healthy**. This happens near the healthy/mild boundary, where the threshold and the classifier can fall on different sides. Both results are shown."
- The insights panel reads "ML and physics: Agreed for 0% of 242 comparable readings", and an insight says "ML assessment disagrees with physics 100% of the time, review recommended".

This is the ML-physics disagreement the demo script calls out. It is the expected behaviour of the rule in `comparison.py` (see `04_ML_MODEL.md`, section 4.3), and it is shown, not hidden.

## 5. Other screens and panels

The app has no other screens. Some panels sit inside the analysis view and are covered above. The following were not captured as separate images, because they appear only in the analysis view or are part of other captures:

- **Event timeline** (`frontend/src/components/core/EventTimeline.tsx`). Shown as the "Events" section at the bottom of the expanded "More detail" (screenshot 17).
- **Vessel diagram** (`frontend/src/components/VesselCanvas.tsx`). Its job is taken by the "Stented patient vs healthy reference" drawings in section 2.
- **Method disagreement note** (`frontend/src/components/MethodDisagreement.tsx`). Its text is visible in screenshot 13.

## Testing the screens

`frontend/src` has Vitest and Testing Library tests next to most components. The test runner is set up in `frontend/package.json`. Run `npm test` in `frontend/` to execute them, and `npx tsc -b` for the type check. The backend tests are in `tests/backend/`.

## What the screenshots do not show

- Sound. The alarm tone is a browser sound, and it cannot be captured in a screenshot. See `03_BACKEND.md` and the `frontend/src/alarms/alarmSound.ts` source.
- Changing values over time. Each screenshot is one moment. The charts and cards update about 25 times per second on the detail view, and the ward summary updates about 4 times per second.
