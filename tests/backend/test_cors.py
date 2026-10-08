"""Tests for Phase 6 Step 1: backend settings (``backend.app.core.settings``)
and CORS (Section 25/38: "core/ (settings)"; "CORS restricted to the
known frontend origin").

Settings-level tests construct ``Settings()`` directly against an
isolated environment (never touching the already-imported, already
middleware-wired ``backend.app.main.app``) -- this is what lets tests
2-6 below exercise multiple/blank/unrelated env-var combinations
without needing to reconstruct the FastAPI app per case. App-level
tests exercise the real, already-wired ``CORSMiddleware`` against its
default configuration (``http://localhost:5173``, matching
``.env.example``), the same "test the real app" convention every other
backend test module in this repository already uses.
"""
from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.app.core.settings import Settings, get_settings, reset_settings_cache
from backend.app.main import app
from ml.stentguard_ml.features.loader import MODEL_FEATURE_COLUMNS

_REPO_ROOT = Path(__file__).resolve().parents[2]
_ALLOWED_ORIGIN = "http://localhost:5173"
_DISALLOWED_ORIGIN = "http://evil.example.com"


@pytest.fixture(autouse=True)
def _isolated_settings_env(monkeypatch):
    """Every STENTGUARD_* variable is cleared before each test, and the
    settings singleton is reset before and after, so no test can leak
    environment state to another test or to the developer's real shell
    (Section 8: "Tests must not permanently mutate the developer's
    environment")."""
    for key in list(__import__("os").environ):
        if key.startswith("STENTGUARD_"):
            monkeypatch.delenv(key, raising=False)
    reset_settings_cache()
    yield
    reset_settings_cache()


@pytest.fixture()
def client() -> TestClient:
    return TestClient(app)


# --------------------------------------------------------------------------
# Settings: defaults, env parsing, isolation from unrelated variables.
# --------------------------------------------------------------------------


def test_default_settings_load_successfully():
    settings = Settings()
    assert settings.cors_origins == ["http://localhost:5173"]


def test_cors_origins_is_read_from_the_environment(monkeypatch):
    monkeypatch.setenv("STENTGUARD_CORS_ORIGINS", "http://localhost:3000")
    settings = Settings()
    assert settings.cors_origins == ["http://localhost:3000"]


def test_a_single_origin_is_parsed_correctly(monkeypatch):
    monkeypatch.setenv("STENTGUARD_CORS_ORIGINS", _ALLOWED_ORIGIN)
    settings = Settings()
    assert settings.cors_origins == [_ALLOWED_ORIGIN]


def test_multiple_comma_separated_origins_are_parsed_correctly(monkeypatch):
    monkeypatch.setenv(
        "STENTGUARD_CORS_ORIGINS", "http://localhost:5173,http://localhost:3000"
    )
    settings = Settings()
    assert settings.cors_origins == ["http://localhost:5173", "http://localhost:3000"]


def test_multiple_origins_with_surrounding_whitespace_are_trimmed(monkeypatch):
    monkeypatch.setenv(
        "STENTGUARD_CORS_ORIGINS", " http://localhost:5173 , http://localhost:3000 "
    )
    settings = Settings()
    assert settings.cors_origins == ["http://localhost:5173", "http://localhost:3000"]


def test_a_blank_cors_origins_value_falls_back_to_the_safe_default(monkeypatch):
    monkeypatch.setenv("STENTGUARD_CORS_ORIGINS", "   ")
    settings = Settings()
    assert settings.cors_origins == ["http://localhost:5173"]


def test_unrelated_environment_variables_do_not_alter_cors_configuration(monkeypatch):
    monkeypatch.setenv("STENTGUARD_ENV", "production")
    monkeypatch.setenv("STENTGUARD_LOG_LEVEL", "DEBUG")
    monkeypatch.setenv("STENTGUARD_HOST", "0.0.0.0")
    monkeypatch.setenv("STENTGUARD_PORT", "9999")
    settings = Settings()
    assert settings.cors_origins == ["http://localhost:5173"]


def test_settings_does_not_declare_any_filesystem_model_or_dataset_field():
    forbidden_field_names = {
        "model_path",
        "model_version",
        "dataset_path",
        "dataset_version",
        "scenarios_dir",
        "training_config",
    }
    assert not (forbidden_field_names & set(Settings.model_fields))


def test_unrelated_stentguard_variables_do_not_raise(monkeypatch):
    # extra="ignore": an undeclared STENTGUARD_* var (ENV/HOST/PORT were
    # removed from .env.example -- nothing ever read them) must never
    # break settings construction. STENTGUARD_LOG_LEVEL is a real,
    # modeled field now (see test_log_level_* below) -- included here
    # too, to confirm it coexists fine with a genuinely unrelated one.
    monkeypatch.setenv("STENTGUARD_ENV", "development")
    monkeypatch.setenv("STENTGUARD_LOG_LEVEL", "INFO")
    Settings()  # must not raise


def test_log_level_defaults_to_info():
    settings = Settings()
    assert settings.log_level == "INFO"


def test_log_level_is_read_from_the_environment(monkeypatch):
    monkeypatch.setenv("STENTGUARD_LOG_LEVEL", "DEBUG")
    settings = Settings()
    assert settings.log_level == "DEBUG"


def test_log_level_is_case_insensitive(monkeypatch):
    monkeypatch.setenv("STENTGUARD_LOG_LEVEL", "debug")
    settings = Settings()
    assert settings.log_level == "DEBUG"


def test_invalid_log_level_raises(monkeypatch):
    from pydantic import ValidationError

    monkeypatch.setenv("STENTGUARD_LOG_LEVEL", "NOT_A_LEVEL")
    with pytest.raises(ValidationError):
        Settings()


def test_get_settings_is_a_cached_singleton():
    first = get_settings()
    second = get_settings()
    assert first is second


def test_reset_settings_cache_forces_a_reread(monkeypatch):
    first = get_settings()
    monkeypatch.setenv("STENTGUARD_CORS_ORIGINS", "http://localhost:4000")
    reset_settings_cache()
    second = get_settings()
    assert first is not second
    assert second.cors_origins == ["http://localhost:4000"]


# --------------------------------------------------------------------------
# CORS behavior against the real, already-wired app (default settings).
# --------------------------------------------------------------------------


def test_allowed_origin_receives_the_allow_origin_header(client):
    response = client.get("/health", headers={"Origin": _ALLOWED_ORIGIN})
    assert response.headers.get("access-control-allow-origin") == _ALLOWED_ORIGIN


def test_disallowed_origin_does_not_receive_an_allow_origin_header(client):
    response = client.get("/health", headers={"Origin": _DISALLOWED_ORIGIN})
    assert response.status_code == 200  # not blocked server-side; just no CORS header
    assert "access-control-allow-origin" not in {k.lower() for k in response.headers}


def test_preflight_from_allowed_origin_succeeds(client):
    response = client.options(
        "/ml/predict",
        headers={
            "Origin": _ALLOWED_ORIGIN,
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "content-type",
        },
    )
    assert response.status_code == 200
    assert response.headers.get("access-control-allow-origin") == _ALLOWED_ORIGIN


def test_preflight_from_disallowed_origin_is_rejected(client):
    response = client.options(
        "/ml/predict",
        headers={
            "Origin": _DISALLOWED_ORIGIN,
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "content-type",
        },
    )
    assert response.status_code == 400
    assert "access-control-allow-origin" not in {k.lower() for k in response.headers}


def test_cors_response_does_not_expose_filesystem_paths(client):
    response = client.get("/health", headers={"Origin": _ALLOWED_ORIGIN})
    assert str(_REPO_ROOT) not in response.text
    for value in response.headers.values():
        assert str(_REPO_ROOT) not in value


def test_cors_does_not_affect_a_request_with_no_origin_header(client):
    # Same-origin/non-browser (e.g. server-to-server, curl) requests
    # send no Origin header; CORSMiddleware must not interfere with them.
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_credentials_are_not_allowed():
    # No auth/session cookies exist anywhere in the MVP (Section 4) --
    # allow_credentials must stay False.
    from starlette.middleware.cors import CORSMiddleware as StarletteCORSMiddleware

    cors_middleware = next(
        m for m in app.user_middleware if m.cls is StarletteCORSMiddleware
    )
    assert cors_middleware.kwargs.get("allow_credentials", False) is False


def test_wildcard_origin_is_not_configured():
    from starlette.middleware.cors import CORSMiddleware as StarletteCORSMiddleware

    cors_middleware = next(
        m for m in app.user_middleware if m.cls is StarletteCORSMiddleware
    )
    assert "*" not in cors_middleware.kwargs.get("allow_origins", [])


# --------------------------------------------------------------------------
# Existing API regression: every previously implemented route still works.
# --------------------------------------------------------------------------


def test_health_still_works(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_ml_predict_still_works(client):
    payload = {name: 1.0 for name in MODEL_FEATURE_COLUMNS}
    response = client.post("/ml/predict", json=payload)
    assert response.status_code == 200
    assert "flow_state" in response.json()


def test_ml_models_still_works(client):
    response = client.get("/ml/models")
    assert response.status_code == 200
    assert response.json()["models"]


def test_datasets_still_works(client):
    response = client.get("/datasets")
    assert response.status_code == 200
    assert response.json()["datasets"]


def test_scenarios_route_still_registered(client):
    response = client.get("/scenarios")
    assert response.status_code == 200
    assert response.json()["scenarios"]


def test_simulation_start_route_still_registered(client):
    openapi = client.get("/openapi.json").json()
    assert "/simulation/start" in openapi["paths"]
    assert "post" in openapi["paths"]["/simulation/start"]


def test_simulation_stop_route_still_registered(client):
    openapi = client.get("/openapi.json").json()
    assert "/simulation/{session_id}/stop" in openapi["paths"]


def test_websocket_stream_route_still_registered(client):
    # WebSocket routes aren't part of the HTTP OpenAPI paths; a
    # connect attempt to an unknown session id reaching the documented
    # 4404 close code (Section 24, `simulation_stream.py`) proves the
    # route is registered and dispatching into the real handler, the
    # same convention `tests/backend/test_simulation_stream.py` uses.
    #
    # Red-team QA fix: the unknown-session path now calls `accept()`
    # before `close(code=4404, ...)` (see `simulation_stream.py`'s own
    # fix docstring -- a WS close code can only exist on a real Close
    # frame, which the protocol only permits after a successful opening
    # handshake). With the handshake now genuinely accepted,
    # `websocket_connect(...)`'s own `__enter__` no longer raises on
    # connect by itself -- the close frame is only observed on an
    # explicit receive, exactly like `test_simulation_stream.py`'s own
    # `test_connect_to_unknown_session_closes_with_4404` already does.
    # A bare `with ...: pass` (no receive) silently misses the close
    # entirely and would false-pass this assertion no matter what code
    # the server sent.
    from starlette.websockets import WebSocketDisconnect

    with pytest.raises(WebSocketDisconnect) as exc_info:
        with client.websocket_connect("/simulation/does-not-exist/stream") as ws:
            ws.receive_json()
    assert exc_info.value.code == 4404


def test_metrics_route_still_registered(client):
    openapi = client.get("/openapi.json").json()
    assert "/metrics/{session_id}" in openapi["paths"]


# --------------------------------------------------------------------------
# Security: CORS configuration cannot select a model/dataset/training path.
# --------------------------------------------------------------------------


def test_origin_header_cannot_select_a_model_version(client):
    payload = {name: 1.0 for name in MODEL_FEATURE_COLUMNS}
    response = client.post(
        "/ml/predict",
        json=payload,
        headers={"Origin": _ALLOWED_ORIGIN, "X-Model-Version": "../../etc/passwd"},
    )
    assert response.status_code == 200
    assert response.json()["model_version"] == "random_forest_v1"


def test_origin_header_cannot_select_a_dataset(client):
    response = client.get(
        "/datasets", headers={"Origin": _ALLOWED_ORIGIN, "X-Dataset-Version": "9.9.9"}
    )
    assert response.status_code == 200
    assert response.json()["datasets"][0]["dataset_version"] == "0.1.0"


def test_cors_configuration_never_binds_a_training_symbol():
    import backend.app.core.settings as settings_module

    forbidden = (
        "train_baseline",
        "train_random_forest",
        "train_gradient_boosting",
        "generate_dataset",
        "write_dataset",
    )
    for name in forbidden:
        assert not hasattr(settings_module, name)


def test_settings_request_does_not_modify_frozen_model_artifact(client):
    import hashlib

    model_path = _REPO_ROOT / "models" / "random_forest_v1" / "model.joblib"
    before = hashlib.sha256(model_path.read_bytes()).hexdigest()
    client.get("/health", headers={"Origin": _ALLOWED_ORIGIN})
    client.options(
        "/ml/predict",
        headers={
            "Origin": _ALLOWED_ORIGIN,
            "Access-Control-Request-Method": "POST",
        },
    )
    after = hashlib.sha256(model_path.read_bytes()).hexdigest()
    assert before == after
