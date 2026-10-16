# Chapter 10 — Conclusion

This chapter restates each objective from Section 1.4 and gives one measured result for it. The seventh objective, the ward, is added to the six of the first design. The results come from the tests, the recorded experiment and the monitoring run described in Chapters 7 and 8. Each objective was met in the form stated, and the limits of each are those set out in Chapter 9.

**Objective 1: a reduced-order physical model.** The model reproduces the effect of a stent on the pressure and velocity across a narrowing. For Patient B, whose residual narrowing after stenting is 12 %, the pressure-drop ratio against the simulated healthy reference is 1.10 (Table 8.5). The 171 simulation tests pass (Table 7.1).

**Objective 2: a reproducible synthetic dataset.** Seeded parameter sweeps produced 280 runs and 2,758 feature windows. The split is made by case, with 167 training, 37 validation and 36 test cases, so related runs never fall in different splits (Section 5.2; Tables 8.1 and 8.2 give the window counts used in evaluation).

**Objective 3: a flow-state classifier chosen by a fixed protocol.** The Random Forest had the highest macro-F1 on the validation split, 0.860, and it was selected on that measure alone. Its single evaluation on the held-out test split gave an accuracy of 0.9225 and a macro-F1 of 0.9242 over 387 windows (Table 8.2).

**Objective 4: a continuous, patient-linked monitor.** Patient E's live stream runs without a time limit beside its healthy reference. In the recorded run it changed status to deviating at 24.65 s and to significantly deviating at 77.40 s, and each change raised an alert (Table 8.6). A live check of the dashboard on 16 October 2026 showed the same two alerts, at 24.60 s and 77.40 s (Section 8.3).

**Objective 5: a simulated progression.** The stent's effectiveness fell from 0.90 to 0.25 over 120 s, and residual narrowing rose from 8.4 % to 60.0 %. The pressure-drop ratio rose from 1.063 to 6.706 over the same run, and the overall status moved through both thresholds while the run was live (Table 8.6).

**Objective 6: verification and reproducibility.** The backend, simulation and machine-learning tests number 1,738, and all of them passed in the final run. The frontend has 466 tests, and they all passed, with a clean type check, and the production build completed with no errors. The screens of the dashboard and the ward have no serious or critical accessibility violation in the automated scans (Section 7.3). A fresh copy of the release, taken into an empty folder, started with a single command: the first run took 5 min 35 s, which included installing the packages and training the model, and a second run in the same copy took about 6 s.

**Objective 7: a ward view with alarms.** Seven stented patients are monitored on one screen. In the run of 16 October 2026, the alarm for the failing stent was raised at ward start, and the first warning for the progressive patient was raised 24.8 s after the ward started (Table 8.7). Scoring the ward's windows in shared batches reduced the processor load of the seven-patient ward from between 107 % and 121 % of one core to between 43 % and 66 % (Table 8.8).

The objectives were met as stated, and the results support a specific and bounded claim. StentGuard shows, in simulation, how a narrowing and a stent change pressure, flow and velocity, how a classifier separates flow states on a synthetic dataset, and how a monitor reports the change over time. The results do not show how a real coronary segment behaves, because no measurement from a patient was used. The most important extension is the validation of the physics and the classifier against measured data, which Section 9.2 identifies as the step required before any clinical claim.

StentGuard is a non-clinical research prototype. It is not a medical device, it has not been validated against clinical data, and it must not be used to diagnose, treat or monitor any patient. All of its outputs come from a simplified simulation and from a classifier trained only on synthetic data.
