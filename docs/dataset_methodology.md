# StentGuard Phase 3 Dataset Methodology

*Describes the dataset pipeline as actually implemented in Phase 3 Steps 2–8 of this repository (`datasets/stentguard_datasets/`, `scripts/generate_dataset.py`). This is a description of the working implementation, not the original design proposal — where the two differ, this document follows the code.*

> **⚠ Non-clinical research prototype.** Every value in this dataset — pressure, flow, velocity, stenosis percentage, severity label — is produced by a physics-inspired reduced-order simulator (Phase 2), never from a real patient, device, or clinical measurement. `severity_class` is a synthetic labeling convention chosen to give a classifier well-separated classes; it is **not** a diagnostic grading scale and must never be presented as validated clinical guidance. Nothing in this dataset, or in any model trained on it, diagnoses disease or informs a real treatment decision.

---

## Table of contents

1. [Objective and pipeline](#1-objective-and-pipeline)
2. [Primary ML task](#2-primary-ml-task)
3. [Severity classes](#3-severity-classes)
4. [Scenario sampling strategy](#4-scenario-sampling-strategy)
5. [Raw trajectory schema (Layer 1)](#5-raw-trajectory-schema-layer-1)
6. [Windowing procedure and feature schema (Layer 2)](#6-windowing-procedure-and-feature-schema-layer-2)
7. [Metadata schema (Layer 3) and the metadata/feature distinction](#7-metadata-schema-layer-3-and-the-metadatafeature-distinction)
8. [Leakage-prevention policy](#8-leakage-prevention-policy)
9. [Pre/post-stent strategy and its structural limitation](#9-prepost-stent-strategy-and-its-structural-limitation)
10. [Train/validation/test strategy](#10-trainvalidationtest-strategy)
11. [Reproducibility strategy](#11-reproducibility-strategy)
12. [Validation checks](#12-validation-checks)
13. [Dataset persistence layout](#13-dataset-persistence-layout)
14. [Actual Medium dataset generation result](#14-actual-medium-dataset-generation-result)
15. [Environment / dependency note](#15-environment--dependency-note)
16. [Known limitations and risks](#16-known-limitations-and-risks)

---

## 1. Objective and pipeline

Phase 3 turns the Phase 2 physics-inspired blood-flow simulator into labeled, ML-ready tabular data, entirely through library calls into Phase 2 — no physics is reimplemented anywhere in Phase 3.

```
Phase 2 simulator (simulation.stentguard_sim, called as a library)
        │  simulate() / simulate_after_stent()  →  SimulationResult
        ▼
Controlled scenario generation (sampling.py)
        │  deterministic, seeded sampling of ScenarioParams
        ▼
Raw trajectories (Layer 1 — one row per simulated timestep)
        │  windowing.py: 2-cycle warm-up removal, 2-cycle windows, 1-cycle step
        ▼
Windowed features (Layer 2 — one row per window)
        │  splitting.py: case-grouped, severity-stratified train/val/test
        ▼
Grouped ML-ready splits, with per-run metadata (Layer 3) kept separate
        │  validation.py: mechanical checks over all three layers
        ▼
Persisted dataset (scripts/generate_dataset.py write_dataset())
```

The pipeline is implemented across four modules under `datasets/stentguard_datasets/` — `schema.py` (column contracts), `sampling.py` (deterministic scenario sampling), `manifest.py` (deterministic identity/metadata), `windowing.py` + `features.py` (trajectory → feature rows), `splitting.py` (case-level split assignment), `validation.py` (mechanical checks) — orchestrated by `scripts/generate_dataset.py`.

## 2. Primary ML task

**Four-class stenosis-severity classification.** Given the observable/known-configuration signals in a Layer 2 feature row (flow, pressure, pressure-drop, and velocity statistics, plus the operating parameters used to run the scenario), predict which of `healthy` / `mild` / `moderate` / `severe` the underlying stenosis belongs to. Regression against the exact `stenosis_percentage`, or any pressure-ratio target, is out of scope for this dataset — `stenosis_percentage` is metadata/label information only (see [Section 8](#8-leakage-prevention-policy)).

## 3. Severity classes

Severity boundaries are never duplicated in Phase 3 — every module that needs them imports `SEVERITY_CLASSES` / `classify_severity()` directly from `simulation.stentguard_sim.scenarios` (defined in `simulation/stentguard_sim/scenarios/presets.py`), so Phase 3 cannot drift out of sync with Phase 2's own labeling convention. As implemented:

| Class | `stenosis_percentage` range (inclusive) |
|---|---|
| `healthy` | 0.0 – 9.0 |
| `mild` | 10.0 – 49.0 |
| `moderate` | 50.0 – 69.0 |
| `severe` | 70.0 – 99.0 |

These are explicitly documented in Phase 2's own source as "the project's synthetic labeling convention... NOT a clinical diagnostic grading scale."

**The (9, 10) gap.** The boundaries above leave the open interval (9, 10) unclassified by construction — `classify_severity()` raises `ValueError` for any value strictly between 9 and 10. Pre-stent stenosis is always sampled directly inside one class's range, so it can never land there. A **post-stent residual** (`apply_stent(pre_stenosis, stent_effectiveness)`), being a continuous function of two independently-sampled values, can land in that gap purely by chance. Phase 3 never works around this by relabeling, clamping, or inventing a new threshold: `scripts/generate_dataset.py`'s `_resample_stent_effectiveness_until_classifiable()` deterministically **rejects** a `stent_effectiveness` draw whose residual is unclassifiable and **resamples** a new one from a seeded RNG scoped to `(seed, sampling_index, attempt)`, leaving the pre-stent draw and every other parameter untouched. This is verified both by targeted unit tests (a deliberately-constructed 9.5% residual) and, for every generated dataset, by validation (no persisted `stenosis_percentage` ever falls in (9, 10) — confirmed for the Medium run, [Section 14](#14-actual-medium-dataset-generation-result)).

## 4. Scenario sampling strategy

Implemented in `datasets/stentguard_datasets/sampling.py`. All randomness is local and seeded — every draw comes from a `random.Random` instance derived via `sha256(seed, sampling_index, kind)`, never from the global `random` module, so sampling is deterministic and reproducible for a given `(seed, sampling_index)` and never depends on call order or process-level hash randomization (verified in Step 7's audit across three separate OS processes with randomized `PYTHONHASHSEED`).

**Stratified (`stenosis_percentage`, varies with severity class):** one of the four severity classes is chosen with equal target probability per standalone run (restricted to `moderate`/`severe` for the pre-stent side of a pair), then `stenosis_percentage` is drawn uniform-continuous inside that class's declared range.

**Varied independently of severity:**

| Parameter | Range |
|---|---|
| `heart_rate_bpm` | 60.0 – 100.0 |
| `mean_flow_ml_s` | 1.5 – 2.5 |
| `waveform_amplitude` | 0.3 – 0.5 |
| `baseline_radius_mm` | 1.8 – 2.2 |

**Fixed (identical for every run):**

| Parameter | Value |
|---|---|
| `blood_viscosity_pa_s` | 3.5×10⁻³ |
| `vessel_length_mm` | 40.0 |
| `stenosis_length_mm` | 6.0 |
| `duration_s` | 10.0 |
| `timestep_s` | 0.01 |
| `reference_pressure_mmhg` | 60.0 (pulled dynamically from `ScenarioParams`' own default, not a re-typed literal, so it cannot drift if Phase 2 ever changes it) |

**Stent subset only:** `stent_effectiveness` is drawn uniform-continuous in **0.6 – 0.95**, and only for the pre/post-stent pair subset — standalone runs carry `stent_effectiveness = None`.

**Dataset sizes** (`DATASET_SIZES`, the single source of truth read by both `sampling.py` and the generator — never re-declared):

| Size | Standalone runs | Stent pairs |
|---|---|---|
| `small` | 40 | 8 |
| `medium` | 200 | 40 |
| `large` | 1000 | 150 |

## 5. Raw trajectory schema (Layer 1)

One row per simulated timestep per run (`schema.RAW_COLUMNS`), built by adapting `simulation.stentguard_sim.results.SimulationResult` fields 1:1 — no physics computed here:

`run_id, t, flow_ml_s, pressure_mmhg, pressure_drop_total_mmhg, pressure_drop_baseline_mmhg, pressure_drop_stenosis_extra_mmhg, velocity_baseline_m_s, velocity_stenosis_m_s`

At the fixed `duration_s=10.0`/`timestep_s=0.01`, every run produces exactly 1001 raw rows (verified for all 280 Medium runs).

## 6. Windowing procedure and feature schema (Layer 2)

Implemented in `windowing.py` (pure, in-memory, independent of the simulator) and `features.py` (per-window statistics).

**Warm-up removal:** discard the first **2 cardiac cycles** (`cycle_s = 60 / heart_rate_bpm`), found via the actual time array rather than an assumed samples-per-cycle count. Raises `ValueError` if too little data remains rather than silently returning an empty series. Note the Phase 2 flow waveform is a pure sinusoid with no per-cycle state (no real transient exists to "warm up" from) — this discard is applied anyway to follow the approved preprocessing pipeline uniformly.

**Windowing:** fixed **2-cycle windows on a 1-cycle step**, both computed from each run's actual `heart_rate_bpm` (never a hardcoded second count). Only complete windows are emitted — a window is included only if the time array actually covers its full span; incomplete trailing data is silently dropped (this is expected, not an error), but if **zero** complete windows would result, a `ValueError` is raised rather than returning an empty list. Windows are exact sub-slices of the original samples — no interpolation, resampling, or padding anywhere in the module. `n_cycles_in_window` is computed from each window's *actual* elapsed time (`end_s − start_s`) divided by the cycle duration, not from a sample count — confirmed in the range 1.9869–2.0122 across all 2,758 Medium feature rows.

**Statistics** (`features.py`): `mean` = arithmetic mean; `std` = **population** standard deviation (ddof=0, `statistics.pstdev`, equivalent to `numpy.std(..., ddof=0)`) — never the sample/ddof=1 variant; `pulsatility_index = (max − min) / mean`, which raises `ValueError` for a zero-mean signal rather than silently producing NaN/Inf.

**Feature schema** (`schema.FEATURE_COLUMNS`, 22 columns, exact order, mechanically enforced — see [Section 8](#8-leakage-prevention-policy)):

`run_id, window_index, flow_mean, flow_std, flow_pulsatility_index, pressure_mean, pressure_std, pressure_pulsatility_index, pressure_drop_total_mean, pressure_drop_total_std, pressure_drop_total_max, velocity_baseline_mean, velocity_stenosis_mean, velocity_stenosis_max, velocity_stenosis_std, heart_rate_bpm, baseline_radius_mm, mean_flow_ml_s, waveform_amplitude, window_start_s, window_end_s, n_cycles_in_window`

## 7. Metadata schema (Layer 3) and the metadata/feature distinction

One metadata record per run (`schema.METADATA_COLUMNS`, 25 columns):

`run_id, case_id, stent_state, stenosis_percentage, severity_class, pre_stent_stenosis_percentage, stent_effectiveness, resistance_total_pa_s_m3, effective_radius_m, effective_area_m2, heart_rate_bpm, mean_flow_ml_s, baseline_radius_mm, waveform_amplitude, vessel_length_mm, stenosis_length_mm, blood_viscosity_pa_s, reference_pressure_mmhg, sim_engine_version, generator_version, dataset_version, seed, sampling_index, generated_at, split`

Metadata exists to make every run **fully reproducible and auditable** (every resolved scenario parameter, plus the sampling identity that produced it) and to carry the **ground-truth label and derived-geometry fields** that a classifier must never see directly. The known-configuration columns that legitimately overlap between metadata and features (`heart_rate_bpm`, `baseline_radius_mm`, `mean_flow_ml_s`, `waveform_amplitude`) are operating parameters a real observer could plausibly know when running a scenario — they are not derived from the ground-truth stenosis and are intentionally present in both layers.

## 8. Leakage-prevention policy

`schema.LEAKAGE_COLUMNS` names the ground-truth/label-source fields that must **never** appear in a feature row:

`stenosis_percentage, resistance_total_pa_s_m3, effective_radius_m, effective_area_m2, stent_effectiveness, pre_stent_stenosis_percentage, stent_state`

(`severity_class` — the classification target itself — is likewise never assembled into a feature record, though it is not part of the `LEAKAGE_COLUMNS` tuple specifically, since it is the label being predicted rather than a leaked *input*.)

This is enforced **mechanically**, not just by convention, at two independent layers:

1. `features.py`'s `_finalize_record()` builds every feature record from an explicit, hand-written key set and asserts `set(record) == set(FEATURE_COLUMNS)` before returning it — an accidentally-added leakage column would raise `ValueError` immediately, at generation time, not silently pass through.
2. `validation.py`'s `check_leakage_columns()` independently re-checks any feature table (including one read back from a persisted Parquet file) against `LEAKAGE_COLUMNS`, and `check_required_feature_columns()` does an **exact** column-set match against `FEATURE_COLUMNS` (rejecting missing *or* extra columns).

**Opaque identity:** `run_id` and `case_id` are 16-character lowercase-hex SHA-256 prefixes (see [Section 11](#11-reproducibility-strategy)) — they never encode severity, stenosis percentage, or any other parameter in a human-readable way. Verified by regex + substring checks against every generated run's identifiers (Step 7 audit).

**Grouped case splitting** ([Section 10](#10-trainvalidationtest-strategy)) is itself a leakage-prevention measure: splitting at the row or window level would let two windows from the same run — or, worse, the pre- and post-stent runs of the same case — land in different splits, leaking case-level information across the boundary a model is supposed to generalize past.

## 9. Pre/post-stent strategy and its structural limitation

Pre-stent cases are sampled restricted to `moderate`/`severe` severity only (`sampling.STENT_ELIGIBLE_SEVERITY_CLASSES`) — stenting a `healthy`/`mild` case is not part of this dataset. The post-stent run is produced through the **real** Phase 2 API, `simulate_after_stent(pre_stenosis_percentage, stent_effectiveness, ...)`, which internally calls the real `apply_stent()` transform and then the identical `simulate()` code path used everywhere else — Phase 3 never reimplements or duplicates this formula.

**Structural limitation (inherited from Phase 2, not fixable within Phase 3):** `apply_stent()` is explicitly documented in Phase 2 as *"NOT a mechanical simulation of a real stent: no strut geometry, no deployment/expansion mechanics, no tissue interaction... The only thing modeled is the net conceptual effect of a successful stenting procedure: a lower residual effective stenosis percentage feeding into the same geometry/resistance/pressure equations used everywhere else."* Concretely, this means a post-stent run at residual stenosis X% is simulated by the **exact same physics code path** as a standalone/natural run sampled directly at X% — there is no mechanical stent signature (no strut-induced flow disruption, no distinct pressure/velocity artifact) anywhere in the raw trajectory or the resulting features. A classifier trained only on the approved feature columns therefore **cannot** learn to distinguish "this vessel was stented down to X%" from "this vessel was naturally at X%" — that distinction only exists in the metadata (`stent_state`, `pre_stent_stenosis_percentage`, `stent_effectiveness`), which is deliberately excluded from the feature matrix. This is a known, honest limitation of the dataset's stent-signal identity, not an oversight in Phase 3's leakage policy.

Pre and post runs of one pair always share one `case_id` (derived from the pre-stent run's own `run_id`), which — combined with grouped splitting — guarantees they are never separated across train/val/test.

## 10. Train/validation/test strategy

Implemented in `splitting.py`. The split unit is the **case** (`case_id`), never a row, run, or window — a pre/post pair, sharing one `case_id`, is therefore structurally inseparable across splits. Stratification key is `severity_class`, resolved from each case's **pre-stent (or standalone) run** — never the post-stent residual, which is a different severity by construction.

Since `sklearn` was confirmed not actually importable in this environment (declared in `pyproject.toml` but not installed — see [Section 15](#15-environment--dependency-note)), and `StratifiedGroupKFold` in any case only produces K-fold partitions rather than a direct three-way split, `splitting.py` implements its own dependency-free deterministic allocator (stdlib `random`/`hashlib`/`math` only):

For each severity class independently: (1) collect that class's `case_id`s, (2) deterministically shuffle them (seeded via `sha256(seed : severity_class)`), (3) allocate them to train/val/test using the **largest-remainder (Hamilton) apportionment method** against the requested fractions (default **70% / 15% / 15%**) — this always assigns every case to exactly one split and always sums to the exact case count for that class, with no rounding error ever leaving a split silently over- or under-full. Deterministic tie-break order: train, then val, then test.

Once case-level splits are assigned, `run_id_to_split_map()` propagates the split to every run via its case membership, and `with_split_column()` stamps `split` onto metadata rows. **Raw and feature rows deliberately do not carry a `split` column** — `schema.RAW_COLUMNS`/`FEATURE_COLUMNS` have no such field, and `validation.py`'s exact-column-set checks would reject one if added — but every raw/feature row's split is always fully and unambiguously determined via its `run_id → metadata['split']` lookup.

## 11. Reproducibility strategy

Implemented in `manifest.py`. No randomness anywhere in identity: `run_id = sha256(seed, sampling_index, sorted resolved parameters)[:16]` (hex); `case_id = sha256(f"case:{anchor_run_id}")[:16]`, where the anchor is the pre-stent run for a pair or the run itself for a standalone case. No random UUIDs, no timestamps, and no parameter values embedded in either ID — they are opaque hashes, verified in Step 7 to contain no severity-name substrings.

`generated_at` (a real wall-clock ISO-8601 timestamp) is metadata-only and is **never** an input to `run_id`/`case_id`/sampling — two independent generations with the same seed produce different `generated_at` values but otherwise byte-for-byte identical output.

Version provenance carried in every metadata record and experiment manifest, via the existing single mechanism (no second versioning scheme introduced):

- `sim_engine_version` = `simulation.stentguard_sim.results.MODEL_VERSION` = `"phase2-physics-inspired-0.1.0"` — the real Phase 2 constant, never re-typed.
- `generator_version` = `"stentguard-datasets-0.1.0"` (this dataset package's own version).
- `dataset_version` = `"0.1.0"` (the schema/spec version defined alongside `schema.py`).

**Regeneration check:** the Medium dataset generated and persisted in Step 8 was independently re-generated in memory (same seed, same size) and compared against the *persisted* files — run_ids, case_ids, all metadata fields excluding `generated_at`, severity labels, and split assignments were identical, and raw/feature rows were byte-for-byte identical (0 mismatches across 280,280 raw rows and 2,758 feature rows). This determinism was additionally confirmed across **three separate OS processes with randomized `PYTHONHASHSEED`** (Step 7), ruling out hash-seed-dependent nondeterminism, not just same-process reproducibility.

## 12. Validation checks

Implemented in `validation.py` as individual, independently-testable functions (each raising a plain `ValueError` with an actionable message on failure, matching the existing Phase 2 style), plus one aggregate:

| Check | Function |
|---|---|
| No NaN/±Inf in any numeric field | `check_finite()` |
| `severity_class` is a real `SEVERITY_CLASSES` key *and* matches `classify_severity(stenosis_percentage)` exactly | `check_severity_labels()` |
| Every sampled/fixed parameter inside its declared range (imported from `sampling.py`, never re-declared) | `check_parameter_ranges()` |
| Unique/non-empty `run_id`/`case_id`; no orphan raw/feature rows; no duplicate `(run_id, window_index)` | `check_referential_integrity()` |
| `split` is a known value; no case (and therefore no run, including a pre/post pair) spans more than one split | `check_split_integrity()` |
| Class proportions within a documented absolute tolerance of target (default 10 percentage points; the generator itself uses a looser 20-point tolerance to accommodate the honest skew from moderate/severe-only stent-pair sampling) | `check_class_balance()` / `check_metadata_class_balance()` |
| No `LEAKAGE_COLUMNS` key present in any feature record | `check_leakage_columns()` |
| Feature/raw table columns match the schema **exactly** (missing or extra both rejected) | `check_required_feature_columns()` / `check_required_raw_columns()` |
| Metadata/raw/feature run counts internally consistent, and against an optional expected count | `check_run_counts()` |
| Spot-check that increasing stenosis strictly increases pressure drop, holding other parameters fixed (dataset-level physical sanity, never reimplements or calls the simulator) | `assert_monotonic_relationship()` |
| Two metadata records / two raw-or-feature rows compare as reproducibility-equivalent (exact for identity fields, tolerance-based for numeric ones, `generated_at` ignored) | `compare_metadata_records()` / `compare_numeric_rows()` |

`validate_dataset()` runs every applicable check, collects **all** failures (not just the first), and by default raises `DatasetValidationError` (a `ValueError` subclass carrying every individual failure message); `raise_on_error=False` returns a `ValidationReport` instead. `scripts/generate_dataset.py` calls this by default (`validate=True`) — a generated dataset that fails validation is never persisted.

## 13. Dataset persistence layout

Implemented in `write_dataset()` (`scripts/generate_dataset.py`, Phase 3 Step 8). Layer 1 (raw trajectory) and Layer 2 (features) are written as **Parquet** via `pyarrow` (imported lazily, only inside `write_dataset()`, so in-memory generation/validation never requires it to be installed); Layer 3 (metadata) and the experiment manifest are plain **JSON** (stdlib only):

```
data/generated/<dataset_version>/<size>_seed<seed>/raw.parquet
data/processed/<dataset_version>/<size>_seed<seed>/features.parquet
data/processed/<dataset_version>/<size>_seed<seed>/metadata.json
<output_root.parent>/experiments/exp_<dataset_version>_<size>_seed<seed>/manifest.json
```

**`--output-root` refers to the `data/` persistence root — not `data/generated/`.** `generated/` and `processed/` are created underneath it; `experiments/` is written as a **sibling** of `--output-root` (`output_root.parent / "experiments"`), not nested inside it. With the CLI default `--output-root=data`, this resolves to the repository's real top-level `experiments/` directory, exactly as used for the Medium run below. (This sibling-of-root design is also what makes `write_dataset()` fully testable under `tmp_path` without ever touching the real repository.)

`data/raw/` is never written to by this pipeline — it is reserved for a possible future public-dataset ingestion path and is untouched by synthetic generation.

Per `.gitignore` (already correct, confirmed via `git check-ignore` before this dataset was ever written, no changes required): the bulk artifacts under `data/generated/*` and `data/processed/*` are ignored (only the placeholder `.gitkeep` files are tracked); `experiments/` is **intentionally not** ignored, matching the project's own convention that small reproducibility manifests are meant to be committed — though nothing has been committed as part of Phase 3 so far.

The CLI (`python -m scripts.generate_dataset --size {small,medium,large} --seed SEED [--write] [--output-root PATH]`) runs generation + validation entirely in memory unless `--write` is passed. Note: invoking the script directly (`python scripts/generate_dataset.py ...`) fails with `ModuleNotFoundError` because Python puts the script's own directory, not the repository root, on `sys.path` — `python -m scripts.generate_dataset ...` (run from the repository root) is the working, documented invocation.

## 14. Actual Medium dataset generation result

Generated and persisted in Phase 3 Step 8, using exactly the pipeline described above (`python -m scripts.generate_dataset --size medium --seed 20260823 --write`):

| Metric | Value |
|---|---|
| Seed | 20260823 |
| Total simulation runs | 280 |
| Unique cases | 240 |
| Standalone runs | 200 |
| Pre/post-stent pairs | 40 (40 pre + 40 post) |
| Raw trajectory rows | 280,280 |
| Feature rows | 2,758 |
| Train / val / test **case** counts | 167 / 37 / 36 |
| Train / val / test **run** counts | 196 / 43 / 41 |
| Validation result | **21/21 categories PASS** |
| Reproducibility (persisted vs. independent in-memory regeneration) | run_ids, case_ids, metadata (excl. `generated_at`), severity labels, and split assignments identical; raw and feature rows **byte-for-byte identical** (0 mismatches) |
| Generation + validation + persistence time | 2.41 s wall clock |
| Peak resident memory | ≈283 MB |

Every one of the 21 validation categories checked in Section 12 passed against this dataset, including the raw/feature schemas read back from the persisted Parquet files (not just the in-memory objects), and the leakage check re-run directly against the persisted `features.parquet`.

## 15. Environment / dependency note

`pyarrow` was explicitly approved and installed (Step 8) solely to write Parquet files for Layer 1/2 persistence — no other package was installed as part of Phase 3. `pandas`, `numpy`, and `scikit-learn` — all declared as dependencies in `pyproject.toml` — were confirmed **not installed** in this environment at every step where it mattered (Steps 2, 4, 6, 7, 8). As a direct consequence:

- `splitting.py` implements its own dependency-free, deterministic grouped-stratified case allocator (largest-remainder method, [Section 10](#10-trainvalidationtest-strategy)) instead of `sklearn.model_selection.StratifiedGroupKFold`.
- All statistics in `features.py` use the Python standard library (`statistics.fmean`, `statistics.pstdev`) rather than `numpy`.
- `windowing.py`, `sampling.py`, `manifest.py`, and `validation.py` operate on plain Python lists/dicts throughout — no `pandas`/`numpy` dependency anywhere in the dataset pipeline except the lazy, write-path-only `pyarrow` import.

## 16. Known limitations and risks

- **Noise-free, deterministic physics.** Phase 2's model is a purely algebraic, closed-form evaluation per timestep (a sinusoidal flow waveform driving linear resistance/pressure relationships) — no ODE integration, no vessel compliance, no turbulence, no measurement noise, and no genuine transient (the flow waveform is exactly periodic from `t=0`; see `docs/mathematical_model.md` and `simulation/stentguard_sim/physics/waveform.py`). Every run at identical parameters is bit-identical; there is no natural variability within a "class" beyond what the sampled parameter ranges introduce.
- **Low-dimensional parameter space.** Only five parameters vary per run (`stenosis_percentage`, `heart_rate_bpm`, `mean_flow_ml_s`, `waveform_amplitude`, `baseline_radius_mm`); vessel geometry, blood viscosity, reference pressure, and the time grid are fixed constants for every single run in the dataset. Real coronary hemodynamics has substantially more degrees of freedom.
- **Synthetic, non-clinical labels.** `severity_class` boundaries (0–9/10–49/50–69/70–99) are, in Phase 2's own words, "loosely informed by commonly published angiographic severity conventions... adapted here purely as a synthetic labeling convention," not derived from patient outcome data or any diagnostic standard.
- **Unclassified boundary gap.** The (9, 10) interval is undefined by `classify_severity()`; Phase 3 handles it via deterministic reject/resample for post-stent residuals ([Section 3](#3-severity-classes)), but the gap itself is inherited, unmodified, Phase 2 behavior.
- **Pre/post-stent signal-identity limitation.** As detailed in [Section 9](#9-prepost-stent-strategy-and-its-structural-limitation): a post-stent run's raw trajectory and features are physically indistinguishable from a standalone run at the same residual stenosis. A model trained on this dataset's feature columns cannot learn a "was this vessel stented" signal — only a "what does this stenosis percentage look like" signal, applied to both natural and post-stent cases alike.
- **Approximate, not exact, class/split balance.** Both `check_class_balance()`'s tolerance (documented, not zero) and the largest-remainder split allocation are explicitly designed around "approximately" correct proportions, not exact ones — this is more visible at small sample sizes (the Small dataset's case-level split was 68.8/16.7/14.6% vs. the 70/15/15 target; Medium tightened to 69.6/15.4/15.0%) and is expected to continue improving at Large scale, never to become exact.
- **Stent-pair severity skew.** Because pre-stent sampling is restricted to `moderate`/`severe`, and post-stent residuals trend toward lower severity, the overall (standalone + pair) severity distribution is not perfectly flat across the four classes even though standalone sampling alone targets equal probability — reflected in the generator's own looser (20-point) class-balance tolerance versus `validation.py`'s general-purpose default (10 points).
