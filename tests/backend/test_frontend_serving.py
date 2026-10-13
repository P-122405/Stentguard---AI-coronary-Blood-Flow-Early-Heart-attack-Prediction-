"""The backend serves the production frontend build from the same origin.

Covers: index.html at "/", the fallback for unknown non-API paths, API and
WebSocket routes and /docs being unaffected by the fallback, and the clear
message when the build is missing.
"""
from __future__ import annotations

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from backend.app.api.frontend import MISSING_BUILD_MESSAGE, register_frontend
from backend.app.api.health import router as health_router


@pytest.fixture
def built_dist(tmp_path):
    dist = tmp_path / "dist"
    (dist / "assets").mkdir(parents=True)
    (dist / "index.html").write_text("<!doctype html><html><body>StentGuard dashboard</body></html>", encoding="utf-8")
    (dist / "assets" / "app.js").write_text("console.log('stentguard');", encoding="utf-8")
    (tmp_path / "secret.txt").write_text("not part of the build", encoding="utf-8")
    return dist


@pytest.fixture
def client_for_build(built_dist):
    app = FastAPI()
    app.include_router(health_router)
    register_frontend(app, built_dist)
    return TestClient(app)


def test_index_is_served_at_root(client_for_build):
    response = client_for_build.get("/")
    assert response.status_code == 200
    assert "StentGuard dashboard" in response.text
    assert response.headers["content-type"].startswith("text/html")


def test_unknown_non_api_path_returns_index_so_refresh_never_404s(client_for_build):
    for path in ("/dashboard", "/analysis/deep/link", "/no-such-page"):
        response = client_for_build.get(path)
        assert response.status_code == 200, path
        assert "StentGuard dashboard" in response.text, path


def test_built_asset_is_served_as_a_file(client_for_build):
    response = client_for_build.get("/assets/app.js")
    assert response.status_code == 200
    assert "console.log('stentguard');" in response.text


def test_path_traversal_outside_the_build_is_not_served(client_for_build):
    response = client_for_build.get("/..%2Fsecret.txt")
    assert response.status_code == 200
    assert "not part of the build" not in response.text
    assert "StentGuard dashboard" in response.text


def test_api_route_still_answers_with_json(client_for_build):
    response = client_for_build.get("/health")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("application/json")
    assert "StentGuard dashboard" not in response.text


def test_real_api_routes_are_not_taken_over_by_the_fallback():
    from backend.app.main import app

    with TestClient(app) as client:
        response = client.get("/scenarios")
        assert response.status_code == 200
        assert response.headers["content-type"].startswith("application/json")
        assert "scenarios" in response.json()


def test_unknown_path_under_an_api_prefix_is_a_json_404_not_index(client_for_build):
    response = client_for_build.get("/scenarios/no-such-scenario/extra")
    assert response.status_code == 404
    assert response.headers["content-type"].startswith("application/json")
    assert "StentGuard dashboard" not in response.text


def test_docs_are_still_served_by_fastapi():
    from backend.app.main import app

    with TestClient(app) as client:
        response = client.get("/docs")
        assert response.status_code == 200
        assert response.headers["content-type"].startswith("text/html")
        assert "swagger" in response.text.lower()
        assert "StentGuard dashboard" not in response.text


def test_websocket_route_is_unaffected_by_the_fallback():
    from backend.app.main import app

    with TestClient(app) as client:
        with pytest.raises(WebSocketDisconnect) as excinfo:
            with client.websocket_connect("/simulation/no-such-session/stream") as ws:
                ws.receive_json()
        assert excinfo.value.code == 4404


def test_missing_build_returns_a_clear_message_and_the_api_still_works(tmp_path):
    app = FastAPI()
    app.include_router(health_router)
    register_frontend(app, tmp_path / "does-not-exist")
    client = TestClient(app)

    response = client.get("/")
    assert response.status_code == 503
    assert response.text == MISSING_BUILD_MESSAGE
    assert "start.bat" in response.text
    assert "npm run build" in response.text

    assert client.get("/some/page").status_code == 503
    assert client.get("/health").status_code == 200


def test_build_folder_without_index_html_is_treated_as_missing(tmp_path):
    dist = tmp_path / "dist"
    dist.mkdir()
    (dist / "assets.txt").write_text("partial build", encoding="utf-8")
    app = FastAPI()
    register_frontend(app, dist)
    response = TestClient(app).get("/")
    assert response.status_code == 503
    assert "has not been built" in response.text


def test_wrong_method_on_a_real_route_still_answers_405_with_allow():
    from backend.app.main import app

    with TestClient(app) as client:
        response = client.get("/simulation/start")
        assert response.status_code == 405
        assert "POST" in response.headers.get("allow", "")
        assert "StentGuard dashboard" not in response.text


def test_post_to_an_unknown_path_is_a_json_404_not_405(client_for_build):
    response = client_for_build.post("/no-such-page/deeper/stop")
    assert response.status_code == 404
    assert response.headers["content-type"].startswith("application/json")
