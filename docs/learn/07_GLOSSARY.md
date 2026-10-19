# 07 · Glossary

Alphabetical. Each entry is one to three lines. Where a term is a project choice rather than a medical or standard fact, the entry says so.

**Acknowledge.** A user action on an alarm. It stops the sound for that alarm. The alarm stays visible while its condition lasts. See `03_BACKEND.md`, section 4.

**Alarm engine.** The class `AlarmEngine` in `backend/app/services/ward.py`. It decides when to raise, escalate, clear, and acknowledge an alarm from each patient's status.

**Alarm log.** The table of up to 200 alarm records for the current backend run, newest first. Component: `frontend/src/components/ward/AlarmLog.tsx`.

**Angioplasty.** A procedure that widens a narrowed artery with a balloon on a catheter. Often followed by placing a stent. Background only; not modelled.

**Area.** The open cross-section of the vessel, π × r². It shrinks with the square of the radius. `02_PHYSICS_AND_SIMULATION.md`, Equation 1.

**ARIA / accessibility.** Labels and roles that help screen readers. The app uses `aria-label` on panels such as the ML assessment. Not a term the physics uses.

**Atherosclerosis.** Build-up of plaque inside an artery wall. Background only; represented in the app as a narrowing percentage.

**Beat.** One cardiac cycle. At 75 bpm a beat is 0.8 s. The backend summarises each completed beat (mean, min, max). `backend/app/services/simulation_stream.py`.

**Bare-metal stent (BMS).** A stent without a drug coating. Background only; the app has one stent model type.

**Baseline radius.** The healthy radius of the vessel, 2.0 mm by default in the demo. `ScenarioParams` in `simulation/stentguard_sim/parameters.py`.

**Baseline resistance (R_base).** The resistance of the healthy vessel, 8ηL/(πr0⁴). `02_PHYSICS_AND_SIMULATION.md`, Equation 3.

**Calibration.** Whether predicted probabilities match observed frequencies. The experiment record has a calibration section. Not interpreted in this guide.

**Class weight "balanced".** A training setting that gives rare classes more weight, so the model does not favour the largest class. `ml/stentguard_ml/training/random_forest.py`.

**Clear after (clear_after_s).** The number of simulated seconds an improvement must hold before an alarm clears or drops a level. Set to 10 in `config/alarm_thresholds.json`. Synthetic.

**Comparison.** The backend block that compares the patient with the healthy reference: pressure drop, ratio, status, ML agreement. `backend/app/services/comparison.py`.

**Confidence.** The highest class probability from the classifier, shown as a percentage. It is the model's own probability, not a clinical probability. `backend/app/services/inference.py`.

**Confusion matrix.** A table of true class against predicted class. The test result is in `04_ML_MODEL.md`, section 2.4.

**Critical (alarm level).** The higher alarm level. Raised when the status is "significantly deviating", which is a pressure-drop ratio above 3.25 (+225%). Synthetic threshold.

**Cross-validation.** Re-running training on several splits of the data. Not used here; the project uses one fixed split with validation and test.

**Dataset version.** The label of the dataset a model was trained on, "0.1.0". The backend checks it on load. `PRODUCTION_DATASET_VERSION` in `backend/app/services/inference.py`.

**Deviation (%).** The pressure-drop ratio expressed as a percentage above healthy: (ratio − 1) × 100. A ratio of 4.85 is +385%.

**Deviating (status).** The middle status. A ratio above 1.08 (+8%) and up to 3.25 (+225%). Shown as "Warning" on the ward.

**Diameter (vs area).** Narrowing in this project is a percentage of the radius, which is a diameter percentage. The area left is the square of that. `01_MEDICAL_BACKGROUND.md`.

**Diastole.** The relaxed phase of the heartbeat, when pressure falls. Background only.

**DES (drug-eluting stent).** A stent that releases a drug to reduce scar growth. The demo stents are named "DES 3.0x18mm". Background; the app uses one effectiveness number.

**Downsampling.** Reducing the number of points kept or drawn. The history keeps full resolution for 5 minutes and one point per second up to 30 minutes. `simulation_stream.py`.

**Effectiveness (stent).** A number from 0 to 1. The share of pre-stent narrowing the stent removes. Default 0.85 in `simulation/stentguard_sim/physics/stent.py`. Its provenance is not recorded in the parameter table (Not determined from code).

**Escalation.** A status getting worse, for example from warning to critical. Acts immediately, with no hold. `AlarmEngine`.

**Event.** A recorded change, such as `ward_alarm_raised` or `comparison_status_changed`. Shown in the Events section of the analysis view.

**Feature.** One input number to the classifier. There are 17. `04_ML_MODEL.md`, section 1.4.

**FFR (fractional flow reserve).** A clinical pressure-wire measurement across a narrowing. Not computed by the app. The project's ratio is not FFR.

**Flow (Q).** Blood volume per second through the vessel, in mL/s. The model's input. Equation 6 in `02_PHYSICS_AND_SIMULATION.md`.

**Frame.** One message on the live stream: the values at one moment. About 25 per second per patient. Schema: `backend/app/schemas/simulation.py`.

**Healthy reference.** The same vessel simulated with 0% narrowing and no stent, beside each patient. A comparator, not a person. `backend/app/services/healthy_reference.py`.

**Hysteresis.** A rule that stops a value flickering across a threshold. Here, an improvement must hold for `clear_after_s` before it takes effect. `03_BACKEND.md`, section 4.

**Inlet pressure.** The pressure at the upstream end of the vessel: outlet pressure plus pressure drop. Shown as "Proximal" in the app.

**Insight.** A plain-English line on the detail view, generated by fixed rules in `frontend/src/insights/`. No language model writes them.

**Lesion.** A narrowed section of an artery. In the app, a lesion has a severity percentage and a length. `lesions` table.

**Leakage.** An input that reveals the answer. Forbidden in the classifier. `LEAKAGE_COLUMNS` in `datasets/stentguard_datasets/schema.py`.

**LAD.** Left anterior descending coronary artery. The vessel named in the demo ("LAD segment 1"). Background only.

**Macro-F1.** The average F1 score across classes, so each class counts equally. The model's selection metric. `04_ML_MODEL.md`, section 2.3.

**Mean pressure.** The average pressure over one beat. `summary_metrics` in the simulator.

**mmHg.** Millimetres of mercury, the unit of pressure used in the app. 1 mmHg = 133.322 Pa.

**ML agreement (ml_agrees_with_status).** Whether the classifier's class falls in the same band as the physics status. True, false, or null (no claim). `backend/app/services/comparison.py`.

**Mild / moderate / severe / healthy.** The four synthetic severity classes, by narrowing: 0–9%, 10–49%, 50–69%, 70–99%. `SEVERITY_CLASSES` in `simulation/stentguard_sim/scenarios/presets.py`.

**Model manifest.** The `manifest.json` saved with the model: what it is and what data it was trained on. `ml/stentguard_ml/persistence.py`.

**Monitoring session.** A database record linking a patient's vessel to a running simulation. Created, started and stopped through the monitoring endpoints.

**Narrowing (stenosis).** How much a vessel is narrowed, as a percentage of radius. The input the physics uses.

**Narrowing after stent.** The residual narrowing once the stent is applied: pre-stent narrowing × (1 − effectiveness). `apply_stent` in `simulation/stentguard_sim/physics/stent.py`.

**Normal (status).** Within the healthy range: a ratio of 1.08 or less. Shown as "Normal" on the ward. Synthetic threshold.

**Outlet pressure (distal).** The downstream pressure, fixed at 60 mmHg in the model. `reference_pressure_mmhg`.

**Plaque.** Fatty and inflammatory deposit inside an artery wall. Background only.

**Poiseuille's law.** The formula for resistance of a straight tube: 8ηL/(πr⁴). `02_PHYSICS_AND_SIMULATION.md`, Equation 3.

**Precision / recall.** Precision: of the windows called a class, how many were right. Recall: of the windows that are a class, how many were found. `04_ML_MODEL.md`.

**Pressure drop (ΔP).** The fall in pressure across the vessel, caused by flow through resistance. Equation 7.

**Pressure-drop ratio.** Patient pressure drop divided by healthy pressure drop, equal to R_total / R_base. The headline number. Constant over a run in this model.

**Progression.** A synthetic schedule that lowers a stent's effectiveness over a time window, for the progressive demo patients. `backend/app/services/progression.py`. Time-compressed; not biology.

**Pulsatility index.** (max − min) ÷ mean of a signal. Used as two of the classifier features.

**Random Forest.** A set of decision trees that vote. The model kept for the app: 300 trees. `04_ML_MODEL.md`, section 2.

**Reference (healthy).** See Healthy reference.

**Resistance (R).** How strongly a vessel opposes flow, in Pa·s/m³. Equation 3–5.

**Restenosis.** Re-narrowing of an artery, including inside a stent. Background; modelled as progression for demo patients E, F and G.

**Rising (fastest).** The ward insight for the patient whose deviation is rising most steeply. Rule: at least 30 s of data in the last 60 s, a slope of at least 2% per minute, and R² of at least 0.6. `frontend/src/insights/rising.ts`.

**R² (coefficient of determination).** How well a straight line fits a series, from 0 to 1. Used in the rising rule.

**Sampling.** Drawing synthetic patients from ranges, deterministically from a seed. `datasets/stentguard_datasets/sampling.py`.

**Severity class.** The label the classifier predicts: healthy, mild, moderate or severe.

**Significantly deviating (status).** The top status: a ratio above 3.25 (+225%). Shown as "Critical" on the ward. Synthetic threshold.

**Sparkline.** A small line chart on a ward card showing the recent ratio. `WardTile.tsx`.

**Split (train, validation, test).** Three sets of cases. 70% train, 15% validation, 15% test, split by case. `datasets/stentguard_datasets/splitting.py`.

**StreamFrame.** The schema of one live frame. `backend/app/schemas/simulation.py`.

**Stenosis.** See Narrowing.

**Stenosis velocity.** The speed of blood at the narrowest point. Equation 8. Shown on the "Stenosis velocity" chart.

**Stent.** A metal mesh tube left in an artery to hold it open. In the app, a stent has a model name and an effectiveness.

**Synthetic.** Generated by a formula or random draw, not measured from a person. Every value in StentGuard is synthetic.

**Systole.** The squeezing phase of the heartbeat, when pressure peaks. Background only.

**Trend.** The direction of the ratio over the last 10 seconds, and when it will reach the next threshold, if it keeps moving. `TrendFrame` in the schema.

**Validation set.** The third of the data used to choose the model. Not used for the final test. `04_ML_MODEL.md`.

**Velocity (v).** Speed of blood, flow divided by open area. Metres per second.

**Viscosity (η).** How thick the fluid is. 3.5 × 10⁻³ Pa·s, fixed in the model.

**Vessel.** A simulated artery segment with a baseline radius and length. The vessel table in the database.

**Waveform amplitude (A).** How strongly the flow swings around its average. 0.4 by default. A model assumption.

**Warning (alarm level).** The lower alarm level: a ratio above 1.08 (+8%) up to 3.25. Synthetic threshold.

**Window.** A slice of signal of two heartbeats, the unit the classifier sees. `datasets/stentguard_datasets/windowing.py`.
