"""Minimal scaffold test — verifies the Phase 1 repository structure and
pytest configuration. Superseded by real simulation/ML/backend/integration
tests as each phase lands.
"""
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]

EXPECTED_DIRS = [
    "backend/app",
    "simulation/stentguard_sim",
    "ml/stentguard_ml",
    "frontend",
    "data",
    "config",
    "scripts",
    "experiments",
    "docs",
    "models",
]


def test_expected_directories_exist():
    for rel_path in EXPECTED_DIRS:
        assert (REPO_ROOT / rel_path).is_dir(), f"missing expected directory: {rel_path}"


def test_pytest_is_configured():
    assert True
