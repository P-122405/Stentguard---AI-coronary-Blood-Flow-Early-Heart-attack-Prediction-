# StentGuard

**Intelligent Monitoring of Coronary Blood Flow**

StentGuard is an academic/research software prototype that simulates,
visualizes, and analyzes coronary blood-flow behavior across healthy,
stenosed, and stented scenarios.

> **StentGuard is not a medical device.** It does not diagnose patients,
> does not provide clinically validated predictions, and must never be
> used or presented as a substitute for a qualified clinician's judgment.
> All values are outputs of a simplified, reduced-order simulation.

## Status

Phase 1 — repository scaffolding. No simulation, ML, API, or dashboard
functionality exists yet.

The full architecture — mathematical model, ML design, API design,
repository structure, and phased implementation plan — is documented in
[`docs/STENTGUARD_ARCHITECTURE_DRAFT.md`](docs/STENTGUARD_ARCHITECTURE_DRAFT.md).

## Repository layout

| Directory | Purpose |
|---|---|
| `simulation/` | 0D lumped-parameter hemodynamic simulation engine |
| `ml/` | Flow-state / stenosis-severity classification pipeline |
| `backend/` | FastAPI application (REST + WebSocket) |
| `frontend/` | React + TypeScript + Vite dashboard |
| `data/` | Synthetic and (optionally) public datasets |
| `models/` | Trained model artifacts |
| `config/` | Scenario and application configuration |
| `experiments/` | Reproducibility manifests for simulation/dataset/model runs |
| `scripts/` | CLIs for dataset generation, training, and evaluation |
| `tests/` | Unit, simulation-validation, ML, backend, and integration tests |
| `docs/` | Architecture and methodology documentation |

## Development environment

- Ubuntu Linux, Python 3.12.3, Node.js 24.18.0 / npm 11.16.0
- Python virtual environment at `.venv/` (gitignored — not committed)
- Backend dependencies are declared in `pyproject.toml`; frontend
  dependencies in `frontend/package.json`. Neither is installed yet.
