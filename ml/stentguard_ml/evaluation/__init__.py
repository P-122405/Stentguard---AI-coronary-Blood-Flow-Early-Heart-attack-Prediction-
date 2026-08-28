"""Evaluation metrics for baseline models (Section 21).

Accuracy/macro-precision/macro-recall/macro-F1/per-class metrics/
confusion matrix are implemented in `metrics.py` (Phase 4 Steps 3-5).
Feature-importance analysis is implemented in `importance.py` (Phase
4 Step 6). Calibration (one-vs-rest reliability curves + Brier score,
validation-split only) is implemented in `calibration.py` (Phase 4
Step 9). Validation-based model selection across candidates lives in
`ml.stentguard_ml.training.model_selection` (Phase 4 Step 5), not
here, since it orchestrates training as well as evaluation.
"""
