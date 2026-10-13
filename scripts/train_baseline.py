"""Phase 4 Section 20 ML training-pipeline driver.

``docs/STENTGUARD_ARCHITECTURE_DRAFT.md`` Section 20 names this file
explicitly as the pipeline entry point: load dataset -> select best
candidate on validation -> refit winner on train+val -> evaluate once
on test -> persist model+manifest -> write experiment record. Every
one of those stages is already implemented, tested, and frozen by
Phase 4 Steps 1-9 (``ml/stentguard_ml/``); this script is a THIN
ORCHESTRATOR over that existing library code -- it contains no model
construction, no metric math, no serialization logic, and no
provenance-hashing logic of its own. It mirrors
``scripts/generate_dataset.py``'s own CLI shape (argparse builder +
``main(argv) -> int`` + ``sys.exit(main())``).

Concretely, this script only calls:
``ml.stentguard_ml.features.loader.load_ml_dataset`` (Step 1/2 --
also where Phase 3's own leakage/referential-integrity/split-integrity
checks run, reused as-is: no second dataset-validation mechanism is
introduced here), ``ml.stentguard_ml.persistence.build_and_save_final_model``
(Steps 4-7: reproduces Step 5's select-on-val -> refit-on-train+val ->
evaluate-once-on-test -> persist pipeline exactly, raising if the
reproduced winner ever disagrees with the already-approved Random
Forest), ``ml.stentguard_ml.persistence.load_model`` (round-trip
verification of what was just persisted, reusing its existing
manifest/feature-schema/dataset-version validation instead of writing
a new one), and ``ml.stentguard_ml.experiment_record.write_experiment_record``
(Step 8: reads back the just-persisted model manifest only, never the
dataset).

Selection is validation-only (``build_and_save_final_model`` never
reads ``dataset.test`` until after the winner is fixed and refit); test
is evaluated exactly once, after refit, and never influences selection
or any hyperparameter.

Path constraint: ``persistence.build_and_save_final_model``'s
dataset-provenance capture (``_dataset_provenance()``) reads the
canonical ``DEFAULT_FEATURES_PARQUET``/``DEFAULT_METADATA_JSON`` paths
internally and is not parameterized by the dataset actually passed in.
To avoid ever persisting a model manifest whose recorded provenance
silently disagrees with the dataset actually used to train it -- and
without inventing a second, competing provenance mechanism just for
this script -- ``--features``/``--metadata`` are accepted (so the
pipeline never hand-duplicates the default path constants) but are
required to resolve to those same canonical paths.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

if __package__ in (None, ""):
    # Bare script invocation (`python scripts/train_baseline.py`) puts
    # scripts/ -- not the repo root -- at sys.path[0], so the top-level
    # `ml`/`simulation`/`datasets` packages aren't importable. `python -m
    # scripts.train_baseline` doesn't hit this. Inserted before the
    # local package imports below so it takes effect for them, same
    # shim as scripts/generate_dataset.py.
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from ml.stentguard_ml.experiment_record import write_experiment_record
from ml.stentguard_ml.features.loader import (
    DEFAULT_FEATURES_PARQUET,
    DEFAULT_METADATA_JSON,
    load_ml_dataset,
)
from ml.stentguard_ml.persistence import (
    DEFAULT_MODEL_VERSION,
    build_and_save_final_model,
    load_model,
)


def _build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="train_baseline.py",
        description=(
            "Phase 4 Section 20 ML training-pipeline driver: load the persisted "
            "dataset, train+select the best baseline on validation, refit the "
            "winner on train+val, evaluate once on test, and persist the model "
            "+ experiment record. Orchestration only -- no model/metric logic "
            "lives in this script."
        ),
    )
    parser.add_argument(
        "--features",
        type=Path,
        default=DEFAULT_FEATURES_PARQUET,
        help=f"Path to the persisted features.parquet (default: {DEFAULT_FEATURES_PARQUET}).",
    )
    parser.add_argument(
        "--metadata",
        type=Path,
        default=DEFAULT_METADATA_JSON,
        help=f"Path to the persisted metadata.json (default: {DEFAULT_METADATA_JSON}).",
    )
    parser.add_argument(
        "--model-version",
        default=DEFAULT_MODEL_VERSION,
        help=f"Output model version under models/ (default: {DEFAULT_MODEL_VERSION!r}).",
    )
    parser.add_argument(
        "--dataset-version",
        default=None,
        help=(
            "Optional expected dataset_version, verified against the freshly "
            "persisted model manifest via "
            "ml.stentguard_ml.persistence.load_model's own "
            "expected_dataset_version check (no separate check is added here)."
        ),
    )
    parser.add_argument(
        "--no-experiment-record",
        action="store_true",
        help=(
            "Do not write the experiment record (manifest.json and metrics.json) "
            "under experiments/. The launcher uses this so a first run leaves "
            "tracked files unchanged."
        ),
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = _build_arg_parser()
    args = parser.parse_args(argv)

    if not args.features.exists():
        parser.error(f"--features path does not exist: {args.features}")
    if not args.metadata.exists():
        parser.error(f"--metadata path does not exist: {args.metadata}")

    resolved = (args.features.resolve(), args.metadata.resolve())
    canonical = (DEFAULT_FEATURES_PARQUET.resolve(), DEFAULT_METADATA_JSON.resolve())
    if resolved != canonical:
        parser.error(
            "--features/--metadata must resolve to the canonical Medium dataset "
            f"paths ({canonical[0]}, {canonical[1]}): "
            "ml.stentguard_ml.persistence.build_and_save_final_model's dataset-"
            "provenance capture reads those fixed paths internally and is not "
            "parameterized, so persisting against a different dataset would "
            "silently record incorrect provenance in the model manifest rather "
            "than fail loudly."
        )

    try:
        dataset = load_ml_dataset(args.features, args.metadata)
        print(f"Loaded dataset: features={args.features} metadata={args.metadata}")
        print(
            f"Split sizes: train={len(dataset.y_train)} val={len(dataset.y_val)} "
            f"test={len(dataset.y_test)}"
        )

        model_path, manifest_path = build_and_save_final_model(dataset, args.model_version)
        _, manifest = load_model(args.model_version, expected_dataset_version=args.dataset_version)

        experiment_manifest_path = experiment_metrics_path = None
        if not args.no_experiment_record:
            experiment_manifest_path, experiment_metrics_path = write_experiment_record(
                args.model_version
            )
    except (FileNotFoundError, ValueError) as exc:
        print(f"train_baseline.py: error: {exc}", file=sys.stderr)
        return 1

    selection = manifest.selection
    print(
        f"Dataset version: {manifest.dataset_provenance['dataset_version']} "
        f"(seed={manifest.dataset_provenance['seed']})"
    )
    print("Validation macro-F1 by candidate:")
    for name, metrics in selection["candidates_val_metrics"].items():
        marker = " <- selected" if name == selection["selected_candidate"] else ""
        print(
            f"  {name}: accuracy={metrics['accuracy']:.4f} "
            f"macro_f1={metrics['macro_f1']:.4f}{marker}"
        )
    print(f"Selected model: {selection['selected_candidate']}")
    print(
        f"Final test accuracy={manifest.final_test_metrics['accuracy']:.4f} "
        f"macro_f1={manifest.final_test_metrics['macro_f1']:.4f}"
    )
    print(f"Model artifact: {model_path}")
    print(f"Model manifest: {manifest_path}")
    if experiment_manifest_path is None:
        print("Experiment record: not written (--no-experiment-record)")
    else:
        print(f"Experiment manifest: {experiment_manifest_path}")
        print(f"Experiment metrics: {experiment_metrics_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
