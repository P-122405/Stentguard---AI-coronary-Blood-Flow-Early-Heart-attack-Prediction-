# 04 · The ML model

The machine-learning part of StentGuard is a small classifier. Given a short window of signals from one patient, it guesses the **severity class** of the vessel: healthy, mild, moderate or severe. It is trained only on **synthetic** data made by the physics simulator. Its answers describe the simulation, not real patients.

> **Synthetic and not validated.** Nothing in this chapter has been tested on real patient data. The test set is 387 windows drawn from simulated cases. Treat every accuracy number here as a property of the simulator, not of medicine.

## The big picture in one diagram

```
 datasets/stentguard_datasets/        ml/stentguard_ml/                 backend/app/services/
 ───────────────────────────          ─────────────────                 ───────────────────
 sampling.py  → simulated runs  ──►   features/loader.py  ──► training ──► persistence.py
 windowing.py → 2-beat windows        (17 model features)   (RF)          models/random_forest_v1/
 features.py  → 17 numbers each                                            ▲
 splitting.py → train/val/test                                             │
 (writes data/processed/0.1.0/…)                                           │
                                                                           │
 live stream (simulation_stream.py) ──► completed window ──► inference.py ─┘
                                      features in fixed order   predict_proba → class + confidence
```

Two separate jobs happen here, and they are easy to confuse:

1. **Offline** (done once, by scripts): create a dataset, split it, train the classifier, save it.
2. **Online** (every time the app runs): load the saved classifier and score each completed window of a live simulation.

## Part 1: making the dataset

### 1.1 Sampling simulated patients

`datasets/stentguard_datasets/sampling.py` draws the simulated patients. Every draw is deterministic: the random number generator is seeded from a SHA-256 hash of `"seed:index:kind"` (`_seed_rng`), so the same seed always gives the same dataset.

Fixed values for all runs (not varied):

| Setting | Value | Source |
|---|---|---|
| Blood viscosity | 3.5 × 10⁻³ Pa·s | `FIXED_BLOOD_VISCOSITY_PA_S` |
| Vessel length | 40 mm | `FIXED_VESSEL_LENGTH_MM` |
| Narrowed section length | 6 mm | `FIXED_STENOSIS_LENGTH_MM` |
| Run duration | 10 s | `FIXED_DURATION_S` |
| Time step | 0.01 s | `FIXED_TIMESTEP_S` |

Varied values, drawn uniformly inside a range (`SamplingRanges`):

| Parameter | Range |
|---|---|
| Heart rate | 60 to 100 bpm |
| Mean flow | 1.5 to 2.5 mL/s |
| Waveform amplitude | 0.3 to 0.5 |
| Baseline radius | 1.8 to 2.2 mm |
| Stent effectiveness | 0.6 to 0.95 |

The **severity** (the label) comes from how much the vessel is narrowed. The synthetic bins (`docs/mathematical_model.md` §7, and `SEVERITY_CLASSES` in `simulation/stentguard_sim/scenarios/presets.py`) are: healthy 0 to 9%, mild 10 to 49%, moderate 50 to 69%, severe 70 to 99% narrowing.

### 1.2 Two kinds of case

- **Standalone runs**: a vessel with no stent. Any of the four classes.
- **Stent pairs**: the same vessel **before** and **after** a stent. Only **moderate** and **severe** cases are eligible for a stent pair (`STENT_ELIGIBLE_SEVERITY_CLASSES = ("moderate", "severe")`). The pre-stent run and the post-stent run share one `case_id`. This is the reason for the case-based split below.

The dataset size is set by name (`DATASET_SIZES`):

| Size | Standalone runs | Stent pairs |
|---|---|---|
| small | 40 | 8 |
| medium | 200 | 40 |
| large | 1000 | 150 |

The medium dataset used by the app has **280 runs** (200 standalone, plus 40 pairs of two runs each = 80). Its `metadata.json` confirms this. Its class counts per run are: healthy 69, mild 75, moderate 66, severe 70.

### 1.3 Windowing: cutting each run into small pieces

Each run is 10 seconds of simulated signal. The classifier does not look at the whole run. It looks at **windows** (`datasets/stentguard_datasets/windowing.py`):

| Setting | Value | Meaning |
|---|---|---|
| `DEFAULT_WARMUP_CYCLES` | 2 | The first 2 heartbeats are thrown away while the signal settles. |
| `DEFAULT_WINDOW_CYCLES` | 2.0 | Each window is 2 heartbeats long. |
| `DEFAULT_STEP_CYCLES` | 1.0 | The next window starts 1 heartbeat later (so windows overlap). |

At 75 bpm a heartbeat is 0.8 s, so one window is 1.6 s of signal. The medium dataset has **2,758 windows** from its 280 runs (about 9.9 per run), stored in `data/processed/0.1.0/medium_seed20260823/features.parquet`.

**Analogy.** Think of a 10-second video of a conveyor belt. You do not judge the belt from one frame. You take overlapping 1.6-second clips, and you label each clip with what the belt is doing.

### 1.4 The 17 features

`datasets/stentguard_datasets/features.py` turns one window into one row of numbers. Each feature is a plain statistic:

| # | Feature | What it measures, in plain words |
|---|---|---|
| 1 | `flow_mean` | The average flow in the window. |
| 2 | `flow_std` | How much the flow varies. |
| 3 | `flow_pulsatility_index` | `(max − min) / mean` of the flow: how strong the pulse is compared with the average. |
| 4 | `pressure_mean` | The average inlet pressure. |
| 5 | `pressure_std` | How much the pressure varies. |
| 6 | `pressure_pulsatility_index` | `(max − min) / mean` of the pressure. |
| 7 | `pressure_drop_total_mean` | The average pressure drop across the whole vessel. |
| 8 | `pressure_drop_total_std` | How much that drop varies. |
| 9 | `pressure_drop_total_max` | The largest drop in the window. |
| 10 | `velocity_baseline_mean` | The average velocity in the healthy segment. |
| 11 | `velocity_stenosis_mean` | The average velocity at the narrowing. |
| 12 | `velocity_stenosis_max` | The peak velocity at the narrowing. |
| 13 | `velocity_stenosis_std` | How much the velocity at the narrowing varies. |
| 14 | `heart_rate_bpm` | The heart rate of the run. |
| 15 | `baseline_radius_mm` | The healthy radius of the run. |
| 16 | `mean_flow_ml_s` | The average flow setting of the run. |
| 17 | `waveform_amplitude` | How strongly the flow swings. |

The table file has **22 columns**. Five of them are **bookkeeping** and are not model inputs: `run_id`, `window_index`, `window_start_s`, `window_end_s`, `n_cycles_in_window` (`BOOKKEEPING_COLUMNS` in `ml/stentguard_ml/features/loader.py`). The remaining 17 are the model's inputs, in the order above (`MODEL_FEATURE_COLUMNS`).

Features 14 to 17 describe the **run's settings**, not the window. The live app can only compute them because the simulation knows its own settings. This is a point to be honest about in a viva (see `08_VIVA_QUESTIONS.md`).

### 1.5 The leakage rule

**Leakage** means letting the model see the answer. The severity class is derived from the true narrowing, so the true narrowing must never be an input. `schema.py` lists the forbidden columns in `LEAKAGE_COLUMNS`:

`stenosis_percentage`, `resistance_total_pa_s_m3`, `effective_radius_m`, `effective_area_m2`, `stent_effectiveness`, `pre_stent_stenosis_percentage`, `stent_state`.

The feature builder enforces this policy (`_finalize_record` in `datasets/stentguard_datasets/features.py`), so an answer column cannot silently become a feature. The labels themselves (`severity_class`) and the case ids are read from `metadata.json`, not from the feature table (`ml/stentguard_ml/features/loader.py`).

### 1.6 Splitting: by case, never by window

`datasets/stentguard_datasets/splitting.py` splits **cases**, not windows, into train (70%), validation (15%) and test (15%). The reason: windows from one run overlap, and a stent pair shares a case. If windows from the same case were in both training and test, the test score would be inflated. The split is deterministic and stratified by class, so each class is spread across the three sets.

For the medium dataset, the **windows** split as:

| Set | Windows | Meaning |
|---|---|---|
| Train | 1,938 | Used to fit the model. |
| Validation | 433 | Used to choose the model. |
| Test | 387 | Used once, at the end, to report the score. |

The run-level counts in `metadata.json` are 196, 43 and 41.

## Part 2: training the classifier

### 2.1 The three candidates

`ml/stentguard_ml/training/` defines three models:

- **Logistic regression** (a baseline): a straight-line rule per class.
- **Random Forest** (`random_forest.py`): a committee of decision trees, each trained on a random part of the data, that vote.
- **Gradient boosting** (`gradient_boosting.py`): decision trees added one at a time, each correcting the errors of the last.

**Analogy for a random forest.** Imagine 300 people, each shown a different random half of your case notes. Each writes a quick rule of thumb ("if the flow is low and the velocity is high, say severe"). For a new case, they vote, and the majority wins. Individual people are unreliable; the vote is steadier.

### 2.2 How the Random Forest is set up

`ml/stentguard_ml/training/random_forest.py` fixes the settings:

| Setting | Value | Why it matters |
|---|---|---|
| `n_estimators` | 300 | 300 trees in the forest. |
| `random_state` | 0 | Same seed, same forest, every run. |
| `class_weight` | `"balanced"` | Rare classes count more in training, so the model does not favour the largest class. |
| `n_jobs` | −1 | Uses every CPU core for training. |
| `max_features` | not set in the code | The scikit-learn default for classifiers is used (the square root of 17 features per split). |

### 2.3 Choosing the model on validation data

`ml/stentguard_ml/training/model_selection.py` trains each candidate on the training set and scores it on the **validation** set, using **macro-F1**. Macro-F1 is an average of the F1 score across the four classes, so a class with few examples counts as much as a big one. The selection metric is recorded in `experiments/exp_0.1.0_random_forest_v1/metrics.json` under `selection_metric`.

The validation scores recorded in that file:

| Candidate | Validation macro-F1 |
|---|---|
| Logistic regression | 0.5727 |
| **Random Forest** (selected) | **0.8597** |
| Gradient boosting | 0.8539 |

Ties are broken by accuracy (`_pick_winner` in `ml/stentguard_ml/training/model_selection.py`). The chosen model is then refit on training plus validation (`refit_winner_on_train_and_val`), and tested **once** on the test set (`evaluate_refit_winner_on_test`).

### 2.4 The final test result

From the same `metrics.json`, on the 387 test windows:

| Measure | Value |
|---|---|
| Accuracy | 0.9225 (about 92%) |
| Macro precision | 0.9280 |
| Macro recall | 0.9237 |
| Macro-F1 | 0.9242 |

The **confusion matrix** shows which classes get mixed up. Rows are the true class, columns are the predicted class (the scikit-learn convention):

| True \ Predicted | healthy | mild | moderate | severe |
|---|---|---|---|---|
| **healthy** | 75 | 21 | 0 | 0 |
| **mild** | 9 | 95 | 0 | 0 |
| **moderate** | 0 | 0 | 93 | 0 |
| **severe** | 0 | 0 | 0 | 94 |

Reading it:

- Every moderate and severe window is classified correctly.
- The errors are all between **neighbouring** classes at the low end: 21 healthy windows are called mild, and 9 mild windows are called healthy. The boundary between healthy and mild (about 10% narrowing) is where the model is least sure, and where the physics is also least separated.

### 2.5 What the model relies on

The importance numbers come from the saved model (`feature_importance` in `metrics.json`). The top four by the forest's built-in ("native") importance:

| Feature | Native importance |
|---|---|
| `velocity_stenosis_mean` | 0.1756 |
| `velocity_stenosis_max` | 0.1439 |
| `pressure_drop_total_mean` | 0.1211 |
| `pressure_mean` | 0.1167 |

These are the features that move most with narrowing: the velocity at the narrowing and the pressure drop. That fits the physics (see `02_PHYSICS_AND_SIMULATION.md`). The same section of the file holds further importance measures. This guide uses only the native importances.

## Part 3: saving and checking the model

`ml/stentguard_ml/persistence.py` saves two files to `models/random_forest_v1/`:

- `model.joblib`: the fitted forest.
- `manifest.json`: what the model is, and what data it was trained on.

The manifest records the dataset version. The backend's `PRODUCTION_DATASET_VERSION` is `"0.1.0"` (`backend/app/services/inference.py`). When the model loads, the dataset version is checked against it. A mismatch makes the load fail, and `/health` then reports the model as not loaded. This stops the app from silently using a model trained on a different dataset.

`models/` is generated, not committed to git. `start.bat` creates it when it is missing (see `03_BACKEND.md`, section 8).

## Part 4: using the model live

### 4.1 Where the prediction comes from

The simulation runs in real time. As each window finishes (the step is one heartbeat, so a new window completes about every 0.8 s at 75 bpm), the stream takes the **latest completed window** and passes its 17 feature values to the classifier. `backend/app/services/simulation_stream.py` reads the values in `MODEL_FEATURE_COLUMNS` order, and does not re-derive them. The function `_latest_ml_prediction` in that file chooses the most recent window that has finished at or before the current time, so an unfinished window is never scored.

### 4.2 What the classifier returns

`backend/app/services/inference.py` calls `predict_proba`, which gives one probability per class. The app picks the class with the highest probability (`argmax`). The **confidence** shown in the app is that highest probability. So a confidence of 1.0 means the model put all its weight on one class; a value near 0.25 would mean it was barely choosing (with four classes, 0.25 is the value for no preference).

The class names are checked against the four canonical labels (`healthy`, `mild`, `moderate`, `severe`). A model that produced any other label would be refused.

### 4.3 Comparing the ML answer with the physics

The physics gives a **status** (`within healthy range`, `deviating`, `significantly deviating`). The classifier gives a **class**. `backend/app/services/comparison.py` maps each class to a status band:

| ML class | Expected physics status |
|---|---|
| healthy | within healthy range |
| mild | deviating |
| moderate | significantly deviating |
| severe | significantly deviating |

`ml_agrees_with_status` returns **true** when the mapped status equals the physics status, **false** when it differs, and **null** when there is no prediction yet or the class is unknown. Null means "no claim either way": the app never says the two agree when it has no answer.

This is why Patient B can show a physics "deviating" status while the classifier says "healthy". The disagreement is shown, not hidden. It happens near the boundary, which the confusion matrix already predicted.

### 4.4 What the app says about the ML answer

The app's wording is careful on purpose. The ML panel is titled "ML Assessment", with the labels "Predicted flow state", "Model confidence" and "Model version". The disclaimer says the confidence comes from "a classifier trained only on synthetic simulation data -- not a diagnostic probability or medical assessment". The frontend text is in `frontend/src/components/MLPredictionPanel.tsx`.

## Limitations to state out loud

1. **Synthetic training data.** The classifier learned the simulator's own physics. It has not seen a real artery.
2. **Small test set.** 387 windows come from a limited number of simulated cases. The score is not a precise estimate.
3. **Boundary errors.** Most of its mistakes are at the healthy/mild boundary.
4. **The features include run settings.** Features 14 to 17 describe the simulation's settings, which a real monitor would not know directly. In a real system these would need to come from measurement.
5. **No clinical validation.** The labels are synthetic bins, not clinical grades.

## Glossary of ML terms used here

- **Feature**: one input number to the model.
- **Label**: the correct answer for a training example (here, the severity class).
- **Leakage**: an input that reveals the label, which makes the score look better than it is.
- **Window**: a short slice of signal, here 2 heartbeats.
- **Split (train, validation, test)**: three separate sets. Train to fit, validation to choose, test to report once.
- **Random Forest**: many decision trees that vote.
- **Macro-F1**: the average F1 score across classes, giving rare classes equal weight.
- **Confusion matrix**: a table of true class against predicted class.
- **Confidence**: the highest class probability the model gives.
- **Calibration**: whether the stated probabilities match real frequencies. The experiment record includes a calibration section (`metrics.json`, `calibration`); this guide does not interpret it.
