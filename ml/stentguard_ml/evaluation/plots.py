"""Section 30 summary-plot rendering for an experiment record (Phase 8
Step 3).

Section 30's own directory-tree example lists a ``plots/`` subdirectory
under each experiment record ("small PNG/SVG summary plots only").
Phase 8 Step 1's audit found this repository declares no plotting
dependency anywhere (``pyproject.toml`` has no ``matplotlib``/``Pillow``
entry, and neither is installed) -- rather than adding one for two
simple, static charts, this module renders SVG directly: Section 30
explicitly names SVG as an accepted format, and standard-library
string formatting is sufficient for a horizontal bar chart and a small
grid of reliability-curve panels. This is a deliberately minimal
renderer (a few dozen lines of coordinate arithmetic over fixed-size
primitives), not a general-purpose plotting library.

Consumes only the already-computed, already-tested
``evaluation.importance.ImportanceReport`` and
``evaluation.calibration.CalibrationReport`` dataclasses (Step 2) --
this module never touches a model, a dataset, or either analysis
function's internals, never trains or refits anything, and performs no
network I/O. Every numeric value written into the SVG output is read
directly off the report passed in; nothing here recomputes or
approximates a metric.

Determinism: fixed canvas dimensions, fixed decimal precision on every
formatted number, features/classes iterated in the reports' own
already-deterministic order (`ranked_by_native_importance()` /
`CANONICAL_CLASS_LABELS` order), and no timestamp, run id, or random
value is ever embedded in the output. Rendering the same report twice
byte-for-byte reproduces the same file.
"""
from __future__ import annotations

from pathlib import Path

from ml.stentguard_ml.evaluation.calibration import CalibrationReport
from ml.stentguard_ml.evaluation.importance import ImportanceReport

_SVG_NS = "http://www.w3.org/2000/svg"

# Fixed, deterministic layout constants -- chosen for readability, not
# tuned per-report.
_IMPORTANCE_LABEL_WIDTH = 260
_IMPORTANCE_BAR_MAX_WIDTH = 380
_IMPORTANCE_ROW_HEIGHT = 26
_IMPORTANCE_TOP_MARGIN = 44
_IMPORTANCE_BOTTOM_MARGIN = 20
_IMPORTANCE_VALUE_COLUMN_WIDTH = 70

_CALIBRATION_PANEL_SIZE = 200
_CALIBRATION_PANEL_MARGIN = 56
_CALIBRATION_GRID_COLUMNS = 2

# One fixed color per canonical severity class, in the same order
# `CANONICAL_CLASS_LABELS` (evaluation.calibration) already defines --
# a plain, colorblind-tolerant qualitative palette, not derived from
# any data value.
_CLASS_COLORS: dict[str, str] = {
    "healthy": "#2E7D32",
    "mild": "#F9A825",
    "moderate": "#EF6C00",
    "severe": "#C62828",
}


def _escape(text: str) -> str:
    return (
        text.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


def _svg_open(width: int, height: int) -> str:
    return (
        f'<svg xmlns="{_SVG_NS}" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" font-family="sans-serif">\n'
        f'<rect x="0" y="0" width="{width}" height="{height}" fill="#ffffff"/>\n'
    )


_SVG_CLOSE = "</svg>\n"


def render_feature_importance_svg(report: ImportanceReport) -> str:
    """Render a horizontal ranked bar chart of native (impurity-based)
    importance for every feature in `report`, ranked by
    `report.ranked_by_native_importance()` (rank 1 first/top) -- the
    same ordering the report itself already defines, never re-derived.
    Includes all features, not a top-N subset.
    """
    ranked = report.ranked_by_native_importance()
    n_features = len(ranked)
    max_importance = max((f.native_importance for f in ranked), default=0.0)

    width = _IMPORTANCE_LABEL_WIDTH + _IMPORTANCE_BAR_MAX_WIDTH + _IMPORTANCE_VALUE_COLUMN_WIDTH + 20
    height = _IMPORTANCE_TOP_MARGIN + n_features * _IMPORTANCE_ROW_HEIGHT + _IMPORTANCE_BOTTOM_MARGIN

    parts = [_svg_open(width, height)]
    parts.append(
        f'<text x="10" y="24" font-size="16" font-weight="bold">'
        f"Feature importance (native, Random Forest) -- {n_features} features</text>\n"
    )

    bar_x0 = _IMPORTANCE_LABEL_WIDTH
    for i, feature in enumerate(ranked):
        row_y = _IMPORTANCE_TOP_MARGIN + i * _IMPORTANCE_ROW_HEIGHT
        bar_h = _IMPORTANCE_ROW_HEIGHT - 8
        bar_w = (
            (feature.native_importance / max_importance) * _IMPORTANCE_BAR_MAX_WIDTH
            if max_importance > 0
            else 0.0
        )
        label = _escape(f"{feature.native_rank}. {feature.feature_name}")
        parts.append(
            f'<text x="{_IMPORTANCE_LABEL_WIDTH - 8}" y="{row_y + bar_h - 4}" '
            f'font-size="11" text-anchor="end">{label}</text>\n'
        )
        parts.append(
            f'<rect x="{bar_x0}" y="{row_y}" width="{bar_w:.2f}" height="{bar_h}" '
            f'fill="#1565C0"/>\n'
        )
        parts.append(
            f'<text x="{bar_x0 + bar_w + 6:.2f}" y="{row_y + bar_h - 4}" '
            f'font-size="11">{feature.native_importance:.4f}</text>\n'
        )

    parts.append(_SVG_CLOSE)
    return "".join(parts)


def render_calibration_svg(report: CalibrationReport) -> str:
    """Render one reliability-curve panel per canonical class in
    `report.class_labels` order (never re-sorted), each showing the
    validation-split `prob_pred` vs. `prob_true` points/line from
    `report.per_class` plus the ideal `y = x` reference line, and its
    Brier score. No metric here is computed by this module -- every
    plotted value is read directly off `report`.
    """
    n_classes = len(report.class_labels)
    n_columns = min(_CALIBRATION_GRID_COLUMNS, n_classes) or 1
    n_rows = (n_classes + n_columns - 1) // n_columns

    panel_stride = _CALIBRATION_PANEL_SIZE + _CALIBRATION_PANEL_MARGIN
    width = n_columns * panel_stride + _CALIBRATION_PANEL_MARGIN
    top_margin = 40
    height = top_margin + n_rows * panel_stride + _CALIBRATION_PANEL_MARGIN

    parts = [_svg_open(width, height)]
    parts.append(
        f'<text x="10" y="24" font-size="16" font-weight="bold">'
        f"Calibration (validation split, one-vs-rest) -- mean Brier score "
        f"{report.mean_brier_score:.4f}</text>\n"
    )

    for index, class_calibration in enumerate(report.per_class):
        col = index % n_columns
        row = index // n_columns
        origin_x = _CALIBRATION_PANEL_MARGIN + col * panel_stride
        origin_y = top_margin + _CALIBRATION_PANEL_MARGIN // 2 + row * panel_stride
        size = _CALIBRATION_PANEL_SIZE
        color = _CLASS_COLORS.get(class_calibration.label, "#455A64")

        # Panel border + ideal y=x reference line (top-left origin, y
        # inverted: prob_true=1 at the top of the panel).
        parts.append(
            f'<rect x="{origin_x}" y="{origin_y}" width="{size}" height="{size}" '
            f'fill="none" stroke="#9e9e9e"/>\n'
        )
        parts.append(
            f'<line x1="{origin_x}" y1="{origin_y + size}" x2="{origin_x + size}" '
            f'y2="{origin_y}" stroke="#bdbdbd" stroke-dasharray="4,3"/>\n'
        )
        parts.append(
            f'<text x="{origin_x}" y="{origin_y - 6}" font-size="12" font-weight="bold" '
            f'fill="{color}">{_escape(class_calibration.label)} '
            f"(brier={class_calibration.brier_score:.4f}, n={class_calibration.support})</text>\n"
        )

        points = list(zip(class_calibration.prob_pred, class_calibration.prob_true))
        if points:
            polyline = " ".join(
                f"{origin_x + p * size:.2f},{origin_y + size - t * size:.2f}" for p, t in points
            )
            parts.append(f'<polyline points="{polyline}" fill="none" stroke="{color}" stroke-width="2"/>\n')
            for p, t in points:
                cx = origin_x + p * size
                cy = origin_y + size - t * size
                parts.append(f'<circle cx="{cx:.2f}" cy="{cy:.2f}" r="3" fill="{color}"/>\n')

        parts.append(
            f'<text x="{origin_x}" y="{origin_y + size + 14}" font-size="10">'
            f"predicted probability &#8594;</text>\n"
        )

    parts.append(_SVG_CLOSE)
    return "".join(parts)


def write_experiment_plots(
    plots_dir: Path,
    importance_report: ImportanceReport,
    calibration_report: CalibrationReport,
) -> tuple[Path, Path]:
    """Write both Section 30 summary plots to `plots_dir` under fixed,
    deterministic filenames (`feature_importance.svg`,
    `calibration.svg`). Creates `plots_dir` if missing; overwrites only
    files it owns (never touches `manifest.json`/`metrics.json`, which
    live one directory up and are never referenced here).
    """
    plots_dir.mkdir(parents=True, exist_ok=True)

    importance_path = plots_dir / "feature_importance.svg"
    calibration_path = plots_dir / "calibration.svg"

    importance_path.write_text(render_feature_importance_svg(importance_report))
    calibration_path.write_text(render_calibration_svg(calibration_report))

    return importance_path, calibration_path
