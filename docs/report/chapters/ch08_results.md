# Chapter 8 — Results and Discussion

This chapter reports the results in three groups. Section 8.1 gives the classifier's metrics, all taken from the recorded experiment. Section 8.2 compares the four stented demonstration patients with the healthy reference, and Section 8.3 follows the progressive patient over time. Section 8.4 discusses the boundary between the healthy and mild classes, where most of the errors lie, and explains how the interface treats the cases in which the two methods disagree. The results are from simulated data only and carry the non-clinical framing of the rest of the report.

## 8.1 Model metrics

The classifier was selected on the validation split, refitted on the training and validation splits together, and evaluated once on the test split (Section 5.3). Table 8.1 gives the three candidates on the validation split, which holds 433 feature windows. Macro-F1 was the selection metric.

*Table 8.1 Candidate comparison on the validation split (433 windows).*

| Candidate | Accuracy | Macro precision | Macro recall | Macro F1 |
|---|---|---|---|---|
| Logistic regression | 0.554 | 0.610 | 0.559 | 0.573 |
| **Random Forest (selected)** | **0.859** | **0.882** | **0.861** | **0.860** |
| Gradient boosting | 0.852 | 0.868 | 0.855 | 0.854 |

The Random Forest led on every measure, and it was selected by macro-F1. Gradient boosting came close behind. Logistic regression trailed both ensembles by a wide margin, a point that Section 8.4 returns to.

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

The moderate and severe classes were separated without error. All 30 misclassified windows lie in the healthy and mild rows, which is the pattern discussed in Section 8.4.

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

The ratios of the physics come from the model's equations and agree with the values the stream reports, to the precision shown. The narrowing after the stent is the lesion multiplied by one minus the effectiveness.

Patient A is the reference case for a well-deployed stent. Its narrowing after the stent is 4 %, the pressure drop is 1.03 times the healthy reference, and the status is within the healthy range. The classifier agrees, with a healthy class at 0.89 confidence. Fig. 8.3 shows the patient list, where this status appears as a badge on each card. Fig. 8.4 shows Patient A's monitoring view, with the stented vessel and the healthy reference drawn on one scale. The stented vessel looks almost identical to the reference, which is what a 4 % residual narrowing should look like.

Fig. 8.3 is the patient list. Each card shows the physics status as a coloured badge with the pressure-drop ratio, and Patient E carries a PROGRESSIVE tag, which marks it as the patient whose stent declines during monitoring.

![Fig. 8.3](../figures/fig_01_patient_list.png)

*Fig. 8.3 Patient list with status badges and the PROGRESSIVE tag.*

Fig. 8.4 shows Patient A, with the vessels in the upper part and, in the comparison view, the readings and the classifier. The vessels are drawn at one shared scale, so the stented vessel can be compared directly with the reference. The comparison view reports a stable trend and the lumen area as 92.2 % of the healthy reference.

![Fig. 8.4](../figures/fig_02_patient_a_monitoring.png)

*Fig. 8.4 Patient A monitoring: the stented vessel tracks the healthy reference (a: vessels).*

![Fig. 8.4b](../figures/fig_02b_patient_a_monitoring_comparison.png)

*Fig. 8.4b Patient A monitoring: comparison panel (b).*

Patient B has a 12 % residual narrowing. Its pressure-drop ratio of 1.10 places it just above the 1.08 threshold, so the physics says deviating. The classifier, however, says healthy at 0.68 confidence. Its label is mild, because 12 % is above the 10 % boundary. Patient B is the clearest case of the two methods disagreeing, and Section 8.4 discusses it. No figure of Patient B's monitoring is included, because the disagreement is shown in the comparison panel of Patient E in Fig. 8.7b.

Patient C, with 32 % residual narrowing and a ratio of 1.55, is a clear deviating case. The classifier agrees, and reports mild with 0.98 confidence. The two methods are on the same side of the boundary, and no note of disagreement appears.

Patient D is the failing stent, with 56 % residual narrowing. Its ratio is 4.85, which is significantly deviating. The classifier reports moderate with full confidence after its first window. Fig. 8.5 shows the monitoring view at the first second of the run, when the classifier is still warming up, so the classifier panel reads "warming up" in that image. The comparison view shows the lumen at 19.4 % of the healthy area and the velocity at the narrowing at 5.17 times the healthy value. Because the lumen area falls as the square of the remaining radius, the velocity at the narrowing rises by the inverse of that area ratio, which is the 5.17 times reported.

![Fig. 8.5](../figures/fig_03_patient_d_monitoring.png)

*Fig. 8.5 Patient D monitoring: the failing stent at 56 % narrowing (a: vessels).*

![Fig. 8.5b](../figures/fig_03b_patient_d_monitoring_comparison.png)

*Fig. 8.5b Patient D monitoring: significantly deviating, with the pressure drop 4.85 times the reference (b: comparison). The classifier is still warming up at this moment.*

## 8.3 Patient E timeline

Patient E starts within the healthy range, with an 8 % residual narrowing, and its stent effectiveness falls from 0.90 to 0.25 over 120 s on the sigmoid shape. The residual narrowing therefore rises to 60 %. Table 8.6 gives the state of the monitor at fixed times, taken from a streamed run of 150 s made on 2026-10-13 (Section 7.3). The status changes and trend warnings are the events the system recorded during that run.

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

The screenshots show the same run at the moments named in their captions. Each screenshot was checked against its caption before it was included.

Fig. 8.6 shows the monitor at 00:10. The stented vessel has 8.5 % narrowing and is tightening, the status is within the healthy range, and the trend is stable. The healthy reference is drawn beside it, unnarrowed. Fig. 8.6b, the comparison view at 00:11, confirms the status and the stable trend, with the classifier reporting healthy at 71 % confidence. The lower chart of that view has one flattened beat near 8 s. The stream delivers every frame at that point, so the flat beat is a capture artifact of the screenshot and not a data gap, as noted in the figure register.

![Fig. 8.6](../figures/fig_04_patient_e_0010.png)

*Fig. 8.6 Patient E at 00:10: within the healthy range, trend stable (a: vessels).*

![Fig. 8.6b](../figures/fig_04b_patient_e_0010_comparison.png)

*Fig. 8.6b Patient E at 00:10: comparison panel, within the healthy range and trend stable (b). The lower chart shows a one-beat capture artifact near 8 s.*

Fig. 8.7 shows the first banner at 00:30. The banner reports the change from within the healthy range to deviating at simulated time 24.65 s, and it remains until dismissed. The vessels show the narrowing at about 12 %. Fig. 8.7b, the comparison view at 00:31, shows the physics status as deviating while the classifier still says healthy at 68 % confidence. The panel shows a note that the two methods disagree and links to the limitation (Section 8.4).

![Fig. 8.7](../figures/fig_05_patient_e_0030_first_banner.png)

*Fig. 8.7 Patient E at 00:30: first banner, within the healthy range to deviating at 24.65 s (a: vessels).*

![Fig. 8.7b](../figures/fig_05b_patient_e_0030_first_banner_comparison.png)

*Fig. 8.7b Patient E at 00:31: comparison panel, with the disagreement note (b).*

Fig. 8.8 shows the second banner at 01:20. It reports the change from deviating to significantly deviating at simulated time 77.40 s. The stented vessel is now at 52 % narrowing and the minimum lumen is about 1.9 mm, against 4.0 mm in the reference. Fig. 8.8b, the comparison view at 01:21, shows significantly deviating on the physics and moderate on the classifier, so the two methods now agree.

![Fig. 8.8](../figures/fig_06_patient_e_0120_second_banner.png)

*Fig. 8.8 Patient E at 01:20: second banner, deviating to significantly deviating at 77.40 s (a: vessels).*

![Fig. 8.8b](../figures/fig_06b_patient_e_0120_second_banner_comparison.png)

*Fig. 8.8b Patient E at 01:21: comparison panel, significantly deviating and moderate (b).*

Fig. 8.9 shows the monitor at 02:00, when the progression has reached its final value. The progression line reads "narrowing 60.0 %, final value, holding", and the vessel is drawn at that narrowing. Fig. 8.9b, at 02:02, shows the comparison panel with the same status and the classifier at moderate. The trend line in that panel still reads rising, at 0.0196 per second over the last 10 s, because the ratio is still approaching its final value. By 150 s the trend reads stable, as Table 8.6 shows.

![Fig. 8.9](../figures/fig_07_patient_e_0200_holding.png)

*Fig. 8.9 Patient E at 02:00: final value reached, holding at 60 % narrowing (a: vessels).*

![Fig. 8.9b](../figures/fig_07b_patient_e_0200_holding_comparison.png)

*Fig. 8.9b Patient E at 02:02: comparison panel, significantly deviating and moderate, with the trend still rising as the ratio settles (b).*

## 8.4 Discussion: the healthy and mild boundary

All of the classifier's test error lies in one place. Of the 387 test windows, 30 are wrong, and every one of them is a confusion between the healthy and mild classes (Table 8.3). The moderate and severe classes are separated without error. This is expected from the labels. The healthy and mild classes meet at a 10 % narrowing, and between about 9 % and 11 % the signal of one class is close to the signal of the other. A window near the boundary can be classified either way. This report does not measure which features decide the choice.

Patient B shows the boundary in a live setting. Its residual narrowing of 12 % gives a pressure-drop ratio of 1.10, which is above the physics threshold of 1.08, so the physics status is deviating. Its label is mild, because 12 % is above the 10 % boundary. The classifier reports healthy at 0.68 confidence. This single live case illustrates the boundary errors in Table 8.3; it is not a test-set measurement.

Patient E shows the same boundary changing over time. The physics status moved to deviating at about 10 % narrowing, at 24.65 s. The classifier stayed healthy until about 40.5 s, when the narrowing was 15.9 %, and it changed to mild only then. For about 15 s the two methods disagreed, with the physics deviating and the classifier healthy. The physics threshold is placed at the 10 % label boundary. The classifier's decision is learned from windows, and in this run it changed class only at about 16 % narrowing. This report does not establish why the change came later than the boundary, and it treats neither method as wrong.

The interface is designed to show such a disagreement rather than to hide it. The status shown by the alert banner and the overall status come from the physics comparison alone, because the thresholds are the ones the monitor is defined by. The classifier's result is shown beside it, in the same panel, with its own class and confidence. When the two disagree, the panel shows a neutral note, which names both results, states that they fall on either side of a class boundary, and says that both are shown (Fig. 8.7b). A collapsible note explains the known limitation and gives the Patient B case as an example, with the figures. The panel never resolves the disagreement by choosing one result, and it does not describe either as a diagnosis. The aim is that a reader can see where the two methods part company and can judge which one to trust for the purpose at hand.

Logistic regression performs poorly on the same features. Its validation macro-F1 is 0.573, against 0.860 for the Random Forest, and it trails both ensembles by a wide margin (Table 8.1). A logistic model draws a single linear boundary in the standardised feature space. The extra resistance of a narrowing varies with the inverse fourth power of the narrowed radius (Equation 5.4), so the pressure signal changes non-linearly with the narrowing. A linear boundary cannot follow that change, while the tree ensembles can approximate it by splitting the feature space into regions. This explanation is consistent with the gap between the models, but it was not tested directly in this report. A test that adds a non-linear transform of the features to the logistic model would confirm or reject it.
