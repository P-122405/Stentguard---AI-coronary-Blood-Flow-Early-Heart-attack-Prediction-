# Chapter 8 — Results and Discussion

This chapter reports the results in four groups. Section 8.1 gives the classifier's metrics, all taken from the recorded experiment. Section 8.2 compares the four stented demonstration patients with the healthy reference, and Section 8.3 follows the progressive patient over time. Section 8.4 reports the ward: its alarm timeline, the acknowledgement of an alarm, and the measured load of monitoring seven patients at once. Section 8.5 discusses the boundary between the healthy and mild classes, where most of the errors lie, and explains how the interface treats the cases in which the two methods disagree. The results are from simulated data only and carry the non-clinical framing of the rest of the report.

The screenshots in this chapter were captured on 16 October 2026 from the current interface, in the light theme at 1920 × 1080, with the backend running on the demonstration database after its history had been cleared. Each monitoring moment was started from a fresh page, so that the clock of the monitor starts at zero. Each main figure (a) shows the header, the status banners and the deviation chart. Each companion figure (b) shows the comparison panel at the same moment, with its numbers. The two do not fit in one 1080-pixel frame, so the companion is a separate image.

## 8.1 Model metrics

The classifier was selected on the validation split, refitted on the training and validation splits together, and evaluated once on the test split (Section 5.3). Table 8.1 gives the three candidates on the validation split, which holds 433 feature windows. Macro-F1 was the selection metric.

*Table 8.1 Candidate comparison on the validation split (433 windows).*

| Candidate | Accuracy | Macro precision | Macro recall | Macro F1 |
|---|---|---|---|---|
| Logistic regression | 0.554 | 0.610 | 0.559 | 0.573 |
| **Random Forest (selected)** | **0.859** | **0.882** | **0.861** | **0.860** |
| Gradient boosting | 0.852 | 0.868 | 0.855 | 0.854 |

The Random Forest led on every measure, and it was selected by macro-F1. Gradient boosting came close behind. Logistic regression trailed both ensembles by a wide margin, a point that Section 8.5 returns to.

Table 8.2 gives the metrics of the refitted Random Forest on the test split. The split was evaluated once, after the model was fixed, and it holds 387 windows.

*Table 8.2 Test metrics of the refitted Random Forest, evaluated once (387 windows).*

| Metric | Value |
|---|---|
| Accuracy | 0.9225 |
| Macro precision | 0.9280 |
| Macro recall | 0.9237 |
| Macro F1 | 0.9242 |

Table 8.3 gives the confusion matrix on the test split. Rows are the true classes and columns the predicted classes.

*Table 8.3 Confusion matrix on the test split (rows true, columns predicted).*

| True \ predicted | Healthy | Mild | Moderate | Severe |
|---|---|---|---|---|
| Healthy | 75 | 21 | 0 | 0 |
| Mild | 9 | 95 | 0 | 0 |
| Moderate | 0 | 0 | 93 | 0 |
| Severe | 0 | 0 | 0 | 94 |

The recorded experiment stores the macro averages and the confusion matrix, but not the per-class values. Table 8.4 therefore gives the per-class precision, recall and F1 score computed directly from the confusion matrix in Table 8.3. Their macro averages reproduce the stored values in Table 8.2 to the precision shown.

*Table 8.4 Per-class results computed from the confusion matrix in Table 8.3.*

| Class | Precision | Recall | F1 | Support |
|---|---|---|---|---|
| Healthy | 0.893 | 0.781 | 0.833 | 96 |
| Mild | 0.819 | 0.913 | 0.864 | 104 |
| Moderate | 1.000 | 1.000 | 1.000 | 93 |
| Severe | 1.000 | 1.000 | 1.000 | 94 |
| Macro average | 0.928 | 0.924 | 0.924 | 387 |

The moderate and severe classes were separated without error. All 30 misclassified windows lie in the healthy and mild rows, which is the pattern discussed in Section 8.5.

Fig. 8.1 shows the native feature importance of the Random Forest, computed on the validation split. The three most important features are the mean stenosis-velocity, the maximum stenosis-velocity and the mean pressure drop. Each of these is a quantity that the narrowing changes directly, which is consistent with the physics. The configuration values, such as the heart rate, rank lowest.

![Fig. 8.1](../figures/ml_feature_importance.png)

*Fig. 8.1 Random Forest feature importance (native, 17 features, validation split). The top three are the mean stenosis velocity (0.1756), the maximum stenosis velocity (0.1439) and the mean total pressure drop (0.1211).*

Fig. 8.2 shows the calibration curves on the validation split. These curves are in-sample for the served model. The model was refitted on the training and validation data before the curves were computed, so the validation split was not unseen by it. The near-perfect agreement shown, with a mean Brier score of about 2.6 × 10⁻⁸, reflects this, and it is not evidence that the forest's confidence is calibrated on new data. The confidence shown by the system is the forest's vote share for the predicted class, not a calibrated probability.

![Fig. 8.2](../figures/ml_calibration.png)

*Fig. 8.2 Calibration curves, one-vs-rest, on the validation split. In-sample for the served model, which was refitted on training and validation data; the curves do not show calibration on unseen data.*

## 8.2 The four-patient comparison

Table 8.5 compares the four stented demonstration patients with each other and with the healthy reference. All four have an 80 % lesion of 6 mm on the same 2.0 mm vessel, and they differ only in stent effectiveness, so the stent is the only variable. Patient E's starting state is given as a final row, and its progression is in Section 8.3. The classifier's class and confidence are those the stream reported 5 s into each run.

*Table 8.5 Four-patient comparison (Patients A to D), with Patient E's starting state.*

| Patient | Stent effectiveness | Narrowing after stent | Pressure-drop ratio | Physics status | Classifier (confidence) | Notes |
|---|---|---|---|---|---|---|
| A, well-deployed | 0.95 | 4 % | 1.03 | Within healthy range | Healthy (0.89) | Lumen area 92.2 % of healthy |
| B, typical | 0.85 | 12 % | 1.10 | Deviating | Healthy (0.68) | Methods disagree; the label is mild |
| C, under-expanded | 0.60 | 32 % | 1.55 | Deviating | Mild (0.98) | |
| D, failing | 0.30 | 56 % | 4.85 | Significantly deviating | Moderate (1.00) | Lumen area 19.4 % of healthy; velocity at narrowing 5.17 times |
| E, progressive (start) | 0.90 | 8 % | 1.06 | Within healthy range | Healthy (0.71) | Declines to 0.25 over 120 s |

The ratios of the physics come from the model's equations and agree with the values the stream reports, to the precision shown. The narrowing after the stent is the lesion multiplied by one minus the effectiveness. The values in Table 8.5 come from the streamed runs of 2026-10-13 (Section 7.3). The companion figures of Patients A and D, captured on 16 October 2026, agree with them.

Patient A is the reference case for a well-deployed stent. Its narrowing after the stent is 4 %, the pressure drop is 1.03 times the healthy reference, and the status is within the healthy range. The classifier agrees, with a healthy class at 0.89 confidence. Fig. 8.3 shows the patient list, where this status appears as a badge on each card. Fig. 8.4 shows Patient A's monitoring view. The vessel drawings lie below the part of the page that Fig. 8.4a shows; the comparison view in Fig. 8.4b reports a 92.2 % lumen area and a stable trend.

Fig. 8.3 is the patient list. Each card shows the physics status as a coloured badge with the pressure-drop ratio, and Patient E carries a PROGRESSIVE tag, which marks it as the patient whose stent declines during monitoring. The model is loaded when the server starts, so the status strip reads "model loaded" from the first render (Section 4.6.6).

![Fig. 8.3](../figures/fig_01_patient_list.png)

*Fig. 8.3 Patient list with status badges and the PROGRESSIVE tag. The cards show the starting status of each patient.*

![Fig. 8.4](../figures/fig_02_patient_a_monitoring.png)

*Fig. 8.4 Patient A monitoring about 5 s into the run: header, status and deviation chart (a).*

![Fig. 8.4b](../figures/fig_02b_patient_a_monitoring_comparison.png)

*Fig. 8.4b Patient A monitoring about 5 s into the run: comparison panel, with the lumen at 92.2 % of healthy, a stable trend, and the classifier at healthy, 89.0 % (b).*

Patient B has a 12 % residual narrowing. Its pressure-drop ratio of 1.10 places it just above the 1.08 threshold, so the physics says deviating. The classifier, however, says healthy at 0.68 confidence. Its label is mild, because 12 % is above the 10 % boundary. Patient B is the clearest case of the two methods disagreeing, and Section 8.5 discusses it. No figure of Patient B's monitoring is included, because the disagreement is shown in the comparison panel of Patient E in Fig. 8.7b.

Patient C, with 32 % residual narrowing and a ratio of 1.55, is a clear deviating case. The classifier agrees, and reports mild with 0.98 confidence. The two methods are on the same side of the boundary, and no note of disagreement appears.

Patient D is the failing stent, with 56 % residual narrowing. Its ratio is 4.85, which is significantly deviating. Fig. 8.5 shows the monitoring view five seconds into the run. The classifier reports moderate with full confidence in that capture, so its panel already shows the class. The comparison view in Fig. 8.5b reports the lumen at 19.4 % of the healthy area and the velocity at the narrowing at 5.17 times the healthy value. Because the lumen area falls as the square of the remaining radius, the velocity at the narrowing rises by the inverse of that area ratio, which is the 5.17 times reported.

![Fig. 8.5](../figures/fig_03_patient_d_monitoring.png)

*Fig. 8.5 Patient D monitoring at 00:05: significantly deviating, with the failing stent at 56 % narrowing (a).*

![Fig. 8.5b](../figures/fig_03b_patient_d_monitoring_comparison.png)

*Fig. 8.5b Patient D monitoring at 00:05: pressure drop 4.85 times the reference, lumen at 19.4 % of healthy, velocity at the narrowing 5.17 times the healthy value, and the classifier at moderate, 100 % (b).*

## 8.3 Patient E timeline

Patient E starts within the healthy range, with an 8 % residual narrowing, and its stent effectiveness falls from 0.90 to 0.25 over 120 s on the sigmoid shape. The residual narrowing therefore rises to 60 %. Table 8.6 gives the state of the monitor at fixed times, taken from a streamed run of 150 s made on 2026-10-13 (Section 7.3). The status changes and trend warnings are the events the system recorded during that run. The reference times of the two status changes are 24.65 s and 77.40 s, and these are the times used in the captions and the text of this report.

*Table 8.6 Patient E timeline from the 150 s run on 2026-10-13.*

| Time (s) | Residual narrowing (%) | Ratio | Physics status | Classifier (confidence) | Trend | Event |
|---|---|---|---|---|---|---|
| 10 | 8.4 | 1.063 | Within healthy range | Healthy (0.71) | Stable | Start |
| 20 | 9.4 | 1.073 | Within healthy range | Healthy (0.71) | Stable | |
| 20.6 | 9.4 | 1.073 | Within healthy range | Healthy (0.71) | Stable | Trend warning: 6 s to the 1.08 threshold |
| 24.65 | 10.1 | 1.080 | Deviating | Healthy (0.71) | Rising | Status change to deviating |
| 30 | 11.5 | 1.094 | Deviating | Healthy (0.68) | Rising | Methods disagree |
| 40.5 | 15.9 | 1.150 | Deviating | Mild (0.50) | Rising | Classifier changes to mild |
| 60 | 33.8 | 1.630 | Deviating | Mild (0.99) | Rising | |
| 63.8 | 38.1 | 1.874 | Deviating | Mild (1.00) | Rising | Trend warning: 28 s to the 3.25 threshold |
| 77.40 | 50.3 | 3.316 | Significantly deviating | Moderate (0.72) | Rising | Status change to significantly deviating |
| 90 | 56.2 | 4.913 | Significantly deviating | Moderate (1.00) | Rising | |
| 120 | 60.0 | 6.706 | Significantly deviating | Moderate (1.00) | Rising | Final value reached |
| 150 | 60.0 | 6.709 | Significantly deviating | Moderate (1.00) | Stable | Holding |

Four events shape the run. The first trend warning, at 20.6 s, says that a straight-line extrapolation of the trend crosses the 1.08 threshold in about 6 s. The status then changes to deviating at 24.65 s, with the residual narrowing near 10 %, so the warning was correct in direction and slightly early in time. The second trend warning, at 63.8 s, estimates 28 s to the 3.25 threshold, and the status changes to significantly deviating 13.6 s later, at 77.40 s. The classifier changes from healthy to mild at 40.5 s, about 16 s after the first status change, and from mild to moderate at about 77 s, a few tenths of a second before the physics status changes.

Live runs differ from the reference run by a few hundredths of a second. The stream is paced against the wall clock, and each run shifts the frame times by about one frame of 0.04 s. In the capture of 16 October 2026 the first banner read 24.60 s and the second 77.40 s, and the status changes fell in the same order. The reference times are the ones quoted throughout the report.

Fig. 8.6 shows the monitor at 00:10. The stented vessel has 8.5 % narrowing and is tightening, the status is within the healthy range, and the trend is stable. Fig. 8.6b, the comparison view at 00:11, confirms the status and the stable trend, with the lumen at 83.7 % of healthy and the classifier reporting healthy at 71.3 % confidence.

![Fig. 8.6](../figures/fig_04_patient_e_0010.png)

*Fig. 8.6 Patient E at 00:10: within the healthy range, trend stable (a).*

![Fig. 8.6b](../figures/fig_04b_patient_e_0010_comparison.png)

*Fig. 8.6b Patient E at 00:11: comparison panel, within the healthy range, 8.5 % narrowing, and trend stable (b).*

Fig. 8.7 shows the first banner at 00:30. The banner reports the change from within the healthy range to deviating at simulated time 24.60 s in this capture (24.65 s in the reference run), and it remains until dismissed. Fig. 8.7b, the comparison view at 00:31, shows the narrowing at 12.0 % and the physics status as deviating, while the classifier still says healthy at 67.7 % confidence. The panel shows a note that the two methods disagree and links to the limitation (Section 8.5).

![Fig. 8.7](../figures/fig_05_patient_e_0030_first_banner.png)

*Fig. 8.7 Patient E at 00:30: first banner, within the healthy range to deviating at 24.60 s in this capture (24.65 s in the reference run) (a).*

![Fig. 8.7b](../figures/fig_05b_patient_e_0030_first_banner_comparison.png)

*Fig. 8.7b Patient E at 00:31: comparison panel, with 12.0 % narrowing, the disagreement note, and the classifier at healthy, 67.7 % (b).*

Fig. 8.8 shows the second banner at 01:20. It reports the change from deviating to significantly deviating at simulated time 77.40 s, and the first banner is still listed beneath it. Fig. 8.8b, the comparison view at 01:21, shows 52.3 % narrowing, a lumen at 22.7 % of the healthy area (about 1.9 mm against 4.0 mm in diameter), a pressure-drop ratio of 3.75, and significantly deviating on the physics and moderate on the classifier at 99.7 % confidence, so the two methods now agree.

![Fig. 8.8](../figures/fig_06_patient_e_0120_second_banner.png)

*Fig. 8.8 Patient E at 01:20: second banner, deviating to significantly deviating at 77.40 s (a).*

![Fig. 8.8b](../figures/fig_06b_patient_e_0120_second_banner_comparison.png)

*Fig. 8.8b Patient E at 01:21: comparison panel, 52.3 % narrowing, significantly deviating and moderate (b).*

Fig. 8.9 shows the monitor at 02:00, when the progression has reached its final value. Fig. 8.9b, at 02:02, shows the comparison panel with the narrowing at 60.0 %, the progression line reading "final value reached, holding", a pressure-drop ratio of 6.71, the lumen at 16.0 % of healthy, and the classifier at moderate, 100 %. The trend line in that panel still reads rising, at 0.0223 per second over the last 10 s, because the ratio is still approaching its final value. By 150 s the trend reads stable, as Table 8.6 shows.

![Fig. 8.9](../figures/fig_07_patient_e_0200_holding.png)

*Fig. 8.9 Patient E at 02:00: final value reached, holding at 60 % narrowing (a).*

![Fig. 8.9b](../figures/fig_07b_patient_e_0200_holding_comparison.png)

*Fig. 8.9b Patient E at 02:02: comparison panel, 60.0 % narrowing, significantly deviating and moderate, with the trend still rising as the ratio settles (b).*

## 8.4 The ward

The ward monitors all seven patients at once, with one tile for each patient and one alarm bar for all active alarms (Section 4.6.9). This section reports three things: the alarm timeline of a full run, the acknowledgement of an alarm, and the load that seven patients place on the backend, measured before and after the batching of the classifier windows (Section 6.3.11).

### 8.4.1 Alarm timeline

Table 8.7 gives the alarm timeline of the reference ward run: seven patients monitored for 300 s, one ward viewer connected, and the critical alarm of Patient D acknowledged at 60 s of the run. The run is saved, with the script that produced it, in `docs/report/measurements/ward_reference_300s.json` and `ward_reference_run.py`. The times are read back from the events table that the application wrote during the run, measured from the moment the ward started (run started 16 October 2026).

*Table 8.7 Ward alarm timeline of the reference run, seconds from ward start.*

| Patient | Event | Time (s) | Recorded cause |
|---|---|---|---|
| D, failing stent | Critical alarm raised | 0.41 | Significantly deviating at ward start |
| B, typical stent | Warning raised | 0.39 | Deviating at ward start |
| C, under-expanded stent | Warning raised | 0.40 | Deviating at ward start |
| G, rapid failure | Warning raised | 8.98 | From within healthy range to deviating |
| E, progressive restenosis | Warning raised | 24.79 | From within healthy range to deviating |
| F, slow restenosis | Warning raised | 46.35 | From within healthy range to deviating |
| G, rapid failure | Warning cleared (escalated) | 57.60 | Warning replaced by a critical alarm |
| G, rapid failure | Critical alarm raised | 57.61 | From deviating to significantly deviating |
| D, failing stent | Critical alarm acknowledged | 61.44 | Acknowledged by a user (requested at 60.0 s of the run) |
| E, progressive restenosis | Warning cleared (escalated) | 77.58 | Warning replaced by a critical alarm |
| E, progressive restenosis | Critical alarm raised | 77.59 | From deviating to significantly deviating |
| All seven | Alarms cleared | 300.86 to 300.90 | Ward stopped |

The run's timer starts about 1.4 s after the ward starts, because the viewer connects in between, so the acknowledgement requested at 60.0 s of the run is recorded at 61.44 s from ward start. The alarm order, the causes and the escalations follow the rules of Section 5.8 exactly. The timing of each alarm is read at the ward's 0.25 s tick, so an alarm appears up to one tick after the status it reports (Section 9.1.6).

Fig. 8.10 shows the ward about 30 seconds after it started, with all seven tiles and an alarm bar of five active alarms: the critical alarm for Patient D and the warnings for Patients B and C, raised at start, and the warnings for Patients G and E, raised later. The critical alarm for Patient D is still unacknowledged at this moment. Each tile shows the status, the narrowing, the classifier's class and the trend, and each sparkline shows the pressure-drop ratio over the last minute.

![Fig. 8.10](../figures/fig_ward_30s_seven_patients.png)

*Fig. 8.10 The ward about 30 s after it started, with seven patients monitored and the alarm bar listing five active alarms, including the unacknowledged critical alarm for Patient D.*

### 8.4.2 Unacknowledged and acknowledged alarms

Fig. 8.11 shows the ward about one and a half seconds after it started. The critical alarm for Patient D is raised and unacknowledged, its tile carries the critical label, and the alarm bar holds the critical entry above the two warnings for Patients B and C, which were raised at start from their deviating status. The classifier has not yet reported for most patients, so their flow class shows "--".

![Fig. 8.11](../figures/fig_ward_critical_unacknowledged.png)

*Fig. 8.11 The ward at ward start plus 1.5 s: the critical alarm for Patient D is unacknowledged, and the two warnings for Patients B and C were raised at start.*

Fig. 8.12 shows the same ward after the acknowledge control of Patient D's critical alarm has been used. The alarm is marked as acknowledged, it stays in the alarm bar, and the tile reads "critical, acknowledged". Its sound stops, and the alarm remains on screen while the condition lasts. The acknowledgement is recorded as an event (Section 5.8). The four alarms that remain unacknowledged keep their controls.

![Fig. 8.12](../figures/fig_ward_acknowledged.png)

*Fig. 8.12 The ward after the critical alarm for Patient D was acknowledged. The alarm stays on screen and is marked acknowledged; the other alarms are unchanged.*

The acknowledgement behaviour is also checked by the automated ward tests (W1 and W2 in Table 7.3). They check that an acknowledged alarm stays active while its condition lasts, and that a worsening raises a new critical alarm even after the warning was acknowledged.

### 8.4.3 Load with seven patients

The ward's load was measured with the same script on the same laptop, once for the code before the batching change and once for the code after it, each for 120 s with seven patients and a ward viewer connected. The measurement is kept with the report (Appendix D). Table 8.8 gives the CPU load as a percentage of one core and the prediction gaps. Two runs of each version were made, because the load on the laptop varied between runs.

*Table 8.8 Ward load over 120 s, seven patients, one viewer. CPU is the process CPU time as a percentage of one core.*

| Run | Code | CPU (% of one core) | Windows scored per patient | Mean gap between predictions (s) | Longest gap (s) |
|---|---|---|---|---|---|
| 1 | Before batching | 121 | 97 to 103 | 1.12 to 1.20 | 2.11 |
| 2 | Before batching | 107 | 145 | 0.80 to 0.81 | 1.52 |
| 3 | After batching | 66 | 146 | 0.80 | 1.18 |
| 4 | After batching | 43 | 146 | 0.80 | 1.20 |

The batched code cut the processor load in both runs for which the comparison is made, from 121 % and 107 % of one core to 66 % and 43 %. Every patient's predictions were updated for every window in the batched runs, at 146 windows in 120 s, which is one window about every 0.8 s, with the longest gap between predictions at 1.2 s or less.

The before-batching runs do not agree with each other. In run 1 some windows were skipped, because a window was not scored while the previous scoring thread was still busy, and the windows per patient were 97 to 103 with gaps of up to 2.1 s. In run 2 the same code scored every window, and its gaps matched the batched runs. The skipping therefore depends on the load on the machine and not on the code alone. The batching removes the cause of the skipping, since a tick scores all the windows of the ward in one call, but the measurements here do not show that the skipping occurred on every run. The claim in this report is the reduction in processor load, which all four runs show. The reduction in the longest prediction gap is shown only by run 1.

The four runs are the complete set made for this report. A fifth, longer run was made for the reference timeline: seven patients for 300 s, with the acknowledgement of Patient D's critical alarm at 60 s. It recorded a processor load of 59.1 % of one core, 370 windows per patient, a mean gap of 0.80 s between predictions and a longest gap of 1.84 s, which is longer than the longest gaps of the 120 s batched runs (1.18 s and 1.20 s). The longer run is the source of the timeline in Table 8.7, and it is saved with its script in `docs/report/measurements/ward_reference_300s.json`. The processor load is expected to grow with the number of patients, as Section 9.1 notes. The report measures seven patients only.

## 8.5 Discussion: the healthy and mild boundary

All of the classifier's test error lies in one place. Of the 387 test windows, 30 are wrong, and every one of them is a confusion between the healthy and mild classes (Table 8.3). The moderate and severe classes are separated without error. This is expected from the labels. The healthy and mild classes meet at a 10 % narrowing, and between about 9 % and 11 % the signal of one class is close to the signal of the other. A window near the boundary can be classified either way. This report does not measure which features decide the choice.

Patient B shows the boundary in a live setting. Its residual narrowing of 12 % gives a pressure-drop ratio of 1.10, which is above the physics threshold of 1.08, so the physics status is deviating. Its label is mild, because 12 % is above the 10 % boundary. The classifier reports healthy at 0.68 confidence. This single live case illustrates the boundary errors in Table 8.3; it is not a test-set measurement.

Patient E shows the same boundary changing over time. The physics status moved to deviating at about 10 % narrowing, at 24.65 s. The classifier stayed healthy until about 40.5 s, when the narrowing was 15.9 %, and it changed to mild only then. For about 15 s the two methods disagreed, with the physics deviating and the classifier healthy. The physics threshold is placed at the 10 % label boundary. The classifier's decision is learned from windows, and in this run it changed class only at about 16 % narrowing. This report does not establish why the change came later than the boundary, and it treats neither method as wrong.

The interface is designed to show such a disagreement rather than to hide it. The status shown by the alert banner and the overall status come from the physics comparison alone, because the thresholds are the ones the monitor is defined by. The classifier's result is shown beside it, in the same panel, with its own class and confidence. When the two disagree, the panel shows a neutral note, which names both results, states that they fall on either side of a class boundary, and says that both are shown (Fig. 8.7b). A collapsible note explains the known limitation and gives the Patient B case as an example, with the figures. The panel never resolves the disagreement by choosing one result, and it does not describe either as a diagnosis. The aim is that a reader can see where the two methods part company and can judge which one to trust for the purpose at hand.

Logistic regression performs poorly on the same features. Its validation macro-F1 is 0.573, against 0.860 for the Random Forest, and it trails both ensembles by a wide margin (Table 8.1). A logistic model draws a single linear boundary in the standardised feature space. The extra resistance of a narrowing varies with the inverse fourth power of the narrowed radius (Equation 5.4), so the pressure signal changes non-linearly with the narrowing. A linear boundary cannot follow that change, while the tree ensembles can approximate it by splitting the feature space into regions. This explanation is consistent with the gap between the models, but it was not tested directly in this report. A test that adds a non-linear transform of the features to the logistic model would confirm or reject it.
