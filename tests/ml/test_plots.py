"""Tests for ml/stentguard_ml/evaluation/plots.py (Phase 8 Step 3:
Section 30's PNG/SVG experiment-record summary plots).

Uses the already-persisted, real, frozen `random_forest_v1` model and
the real (read-only) validation split -- exactly what
`experiment_record._compute_importance_and_calibration` uses -- rather
than retraining a throwaway model, so this module never fits an
estimator. All file-writing tests use `tmp_path`; none of these tests
ever write into the real `experiments/exp_0.1.0_random_forest_v1/`
directory.

No image-decoding dependency (Pillow, etc.) is added for these tests:
SVG is plain XML, so structural validity is checked with the standard
library's `xml.etree.ElementTree`, and content is checked by string
containment -- never pixel comparison.
"""
from __future__ import annotations

import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

from ml.stentguard_ml.evaluation.calibration import CalibrationReport, analyze_random_forest_calibration
from ml.stentguard_ml.evaluation.importance import ImportanceReport, analyze_random_forest_importance
from ml.stentguard_ml.evaluation.plots import (
    render_calibration_svg,
    render_feature_importance_svg,
    write_experiment_plots,
)
from ml.stentguard_ml.features.loader import DEFAULT_FEATURES_PARQUET, DEFAULT_METADATA_JSON, load_ml_dataset
from ml.stentguard_ml.persistence import DEFAULT_MODEL_VERSION, load_model
from ml.stentguard_ml.training.random_forest import TrainedRandomForest

_SVG_NS = "{http://www.w3.org/2000/svg}"


@pytest.fixture(scope="module")
def trained_frozen_model() -> TrainedRandomForest:
    fitted_model, manifest = load_model(DEFAULT_MODEL_VERSION)
    return TrainedRandomForest(
        model=fitted_model,
        feature_names=manifest.feature_names,
        classes_=tuple(fitted_model.classes_),
    )


@pytest.fixture(scope="module")
def dataset():
    return load_ml_dataset(DEFAULT_FEATURES_PARQUET, DEFAULT_METADATA_JSON)


@pytest.fixture(scope="module")
def importance_report(trained_frozen_model, dataset) -> ImportanceReport:
    return analyze_random_forest_importance(trained_frozen_model, dataset)


@pytest.fixture(scope="module")
def calibration_report(trained_frozen_model, dataset) -> CalibrationReport:
    return analyze_random_forest_calibration(trained_frozen_model, dataset)


# --------------------------------------------------------------------------
# Feature-importance SVG.
# --------------------------------------------------------------------------


def test_feature_importance_svg_is_well_formed_xml(importance_report):
    svg = render_feature_importance_svg(importance_report)
    root = ET.fromstring(svg)
    assert root.tag == f"{_SVG_NS}svg"


def test_feature_importance_svg_contains_all_17_features(importance_report):
    svg = render_feature_importance_svg(importance_report)
    root = ET.fromstring(svg)
    bars = [el for el in root.iter(f"{_SVG_NS}rect") if el.get("fill") == "#1565C0"]
    assert len(bars) == 17
    for feature in importance_report.features:
        assert feature.feature_name in svg


def test_feature_importance_svg_is_deterministic(importance_report):
    first = render_feature_importance_svg(importance_report)
    second = render_feature_importance_svg(importance_report)
    assert first == second


def test_feature_importance_svg_no_network_or_filesystem_disclosure(importance_report):
    svg = render_feature_importance_svg(importance_report)
    # The mandatory SVG namespace URI itself contains "http://" and is
    # not a network call -- excluded before checking for anything else.
    lowered = svg.lower().replace(_SVG_NS.strip("{}").lower(), "")
    for forbidden in ("http://", "https://", "file://", "/home/", "c:\\"):
        assert forbidden not in lowered


# --------------------------------------------------------------------------
# Calibration SVG.
# --------------------------------------------------------------------------


def test_calibration_svg_is_well_formed_xml(calibration_report):
    svg = render_calibration_svg(calibration_report)
    root = ET.fromstring(svg)
    assert root.tag == f"{_SVG_NS}svg"


def test_calibration_svg_contains_all_canonical_classes(calibration_report):
    svg = render_calibration_svg(calibration_report)
    for label in calibration_report.class_labels:
        assert label in svg


def test_calibration_svg_uses_the_existing_report_values_not_new_ones(calibration_report):
    svg = render_calibration_svg(calibration_report)
    assert f"{calibration_report.mean_brier_score:.4f}" in svg
    for class_calibration in calibration_report.per_class:
        assert f"{class_calibration.brier_score:.4f}" in svg
        assert str(class_calibration.support) in svg


def test_calibration_svg_is_deterministic(calibration_report):
    first = render_calibration_svg(calibration_report)
    second = render_calibration_svg(calibration_report)
    assert first == second


def test_calibration_svg_no_network_or_filesystem_disclosure(calibration_report):
    svg = render_calibration_svg(calibration_report)
    lowered = svg.lower().replace(_SVG_NS.strip("{}").lower(), "")
    for forbidden in ("http://", "https://", "file://", "/home/", "c:\\"):
        assert forbidden not in lowered


# --------------------------------------------------------------------------
# write_experiment_plots: file writing, isolated tmp_path only.
# --------------------------------------------------------------------------


def test_write_experiment_plots_creates_expected_files(tmp_path, importance_report, calibration_report):
    plots_dir = tmp_path / "plots"
    importance_path, calibration_path = write_experiment_plots(plots_dir, importance_report, calibration_report)

    assert importance_path == plots_dir / "feature_importance.svg"
    assert calibration_path == plots_dir / "calibration.svg"
    assert importance_path.exists()
    assert calibration_path.exists()
    assert importance_path.stat().st_size > 0
    assert calibration_path.stat().st_size > 0


def test_write_experiment_plots_files_are_valid_svg(tmp_path, importance_report, calibration_report):
    plots_dir = tmp_path / "plots"
    importance_path, calibration_path = write_experiment_plots(plots_dir, importance_report, calibration_report)

    for path in (importance_path, calibration_path):
        content = path.read_text()
        assert content.startswith("<svg")
        assert content.rstrip().endswith("</svg>")
        ET.fromstring(content)  # raises if not well-formed XML


def test_write_experiment_plots_is_byte_for_byte_deterministic(tmp_path, importance_report, calibration_report):
    first_dir = tmp_path / "first"
    second_dir = tmp_path / "second"
    write_experiment_plots(first_dir, importance_report, calibration_report)
    write_experiment_plots(second_dir, importance_report, calibration_report)

    for name in ("feature_importance.svg", "calibration.svg"):
        assert (first_dir / name).read_bytes() == (second_dir / name).read_bytes()


def test_write_experiment_plots_creates_plots_dir_if_missing(tmp_path, importance_report, calibration_report):
    plots_dir = tmp_path / "nested" / "plots"
    assert not plots_dir.exists()
    write_experiment_plots(plots_dir, importance_report, calibration_report)
    assert plots_dir.is_dir()
