"""Contract tests for the web UI slice of the local REST service.

These cover the endpoints the browser interface uses to browse skill paths and
challenges, select a path, assign the next challenge, and prepare a workspace,
plus static serving of the built web app from the FastAPI origin.
"""

from __future__ import annotations

import pytest

pytest.importorskip("fastapi", reason="the web framework is an optional extra (hsf[serve])")
pytest.importorskip("httpx", reason="TestClient needs httpx")

from pathlib import Path

from fastapi.testclient import TestClient
from typer.testing import CliRunner

from hsf import resources
from hsf.api.app import create_app
from hsf.cli.app import app
from hsf.config.settings import load_settings
from hsf.runtime import Runtime
from tests import support

SKILL_ID = support.REAL_SKILL_ID
FIRST = support.REAL_FIRST_CHALLENGE
SECOND = support.REAL_SECOND_CHALLENGE
RUNNER = support.REAL_RUNNER_CHALLENGE

TOKEN = "test-bearer-token"
_BIND = ("127.0.0.1", 8722)
BASE_URL = f"http://{_BIND[0]}:{_BIND[1]}"
AUTH = {"Authorization": f"Bearer {TOKEN}"}

runner = CliRunner()


@pytest.fixture(autouse=True)
def _isolate_settings(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("HSF_HOME", str(tmp_path / "home"))
    monkeypatch.setenv("HSF_CONTENT_ROOT", str(resources.content_root()))


def _runtime() -> Runtime:
    return Runtime(load_settings())


def _client(runtime: Runtime, *, web_root: Path | None = None) -> TestClient:
    app = create_app(runtime, token=TOKEN, host=_BIND[0], port=_BIND[1], web_root=web_root)
    return TestClient(app, base_url=BASE_URL)


def _activate_second_challenge() -> None:
    assert runner.invoke(app, ["path", "use", SKILL_ID]).exit_code == 0
    assert runner.invoke(app, ["challenge", "next"]).exit_code == 0
    assert runner.invoke(app, ["continue"]).exit_code == 0


# -- Path selection ---------------------------------------------------------


def test_select_path_through_the_api() -> None:
    client = _client(_runtime())
    response = client.post("/api/v1/paths/current", json={"skill_id": SKILL_ID}, headers=AUTH)
    assert response.status_code == 200
    assert response.json()["skill"]["id"] == SKILL_ID
    assert client.get("/api/v1/paths/current").json()["skill"]["id"] == SKILL_ID


def test_select_path_requires_a_token_and_json() -> None:
    client = _client(_runtime())
    assert client.post("/api/v1/paths/current", json={"skill_id": SKILL_ID}).status_code == 401
    response = client.post(
        "/api/v1/paths/current",
        headers={**AUTH, "Content-Type": "text/plain"},
        content=b"skill_id=x",
    )
    assert response.status_code == 415


def test_select_unknown_path_is_a_structured_404() -> None:
    client = _client(_runtime())
    response = client.post("/api/v1/paths/current", json={"skill_id": "does/not-exist"}, headers=AUTH)
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "content_not_found"


# -- Assigning a challenge --------------------------------------------------


def test_assign_next_challenge_creates_then_reuses_the_active_assignment() -> None:
    assert runner.invoke(app, ["path", "use", SKILL_ID]).exit_code == 0
    client = _client(_runtime())

    first = client.post("/api/v1/assignments", json={}, headers=AUTH)
    assert first.status_code == 200
    body = first.json()
    assert body["challenge_id"] == FIRST
    assert body["skill_id"] == SKILL_ID
    assert body["status"] == "created"

    second = client.post("/api/v1/assignments", json={}, headers=AUTH)
    assert second.status_code == 200
    assert second.json()["assignment_id"] == body["assignment_id"]


def test_assign_without_a_selected_path_is_a_structured_404() -> None:
    client = _client(_runtime())
    response = client.post("/api/v1/assignments", json={}, headers=AUTH)
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "no_selected_path"


def test_assign_rejects_an_unknown_practice_mode() -> None:
    assert runner.invoke(app, ["path", "use", SKILL_ID]).exit_code == 0
    client = _client(_runtime())
    response = client.post("/api/v1/assignments", json={"practice_mode": "nope"}, headers=AUTH)
    assert response.status_code == 422


# -- Starting any challenge individually ------------------------------------


def test_start_any_challenge_selects_its_path_and_creates_the_assignment() -> None:
    client = _client(_runtime())

    response = client.post(f"/api/v1/challenges/{SECOND}/start", json={}, headers=AUTH)

    assert response.status_code == 200
    body = response.json()
    assert body["challenge_id"] == SECOND
    assert body["skill_id"] == SKILL_ID
    assert body["status"] == "created"
    assert client.get("/api/v1/paths/current").json()["skill"]["id"] == SKILL_ID

    prepared = client.post(f"/api/v1/assignments/{body['assignment_id']}/workspace", json={}, headers=AUTH)
    assert prepared.status_code == 200
    assert prepared.json()["challenge_id"] == SECOND


def test_start_same_challenge_reuses_the_active_assignment() -> None:
    client = _client(_runtime())
    first = client.post(f"/api/v1/challenges/{SECOND}/start", json={}, headers=AUTH).json()

    second = client.post(f"/api/v1/challenges/{SECOND}/start", json={}, headers=AUTH)

    assert second.status_code == 200
    assert second.json()["assignment_id"] == first["assignment_id"]


def test_start_another_challenge_keeps_the_previous_status_and_becomes_active() -> None:
    client = _client(_runtime())
    first = client.post(f"/api/v1/challenges/{FIRST}/start", json={}, headers=AUTH).json()

    second = client.post(f"/api/v1/challenges/{SECOND}/start", json={}, headers=AUTH)

    assert second.status_code == 200
    body = second.json()
    assert body["assignment_id"] != first["assignment_id"]
    assert body["challenge_id"] == SECOND
    previous = client.get(f"/api/v1/assignments/{first['assignment_id']}").json()
    assert previous["status"] == "created"
    assert previous["decisions"] == []
    assert client.get("/api/v1/assignments/current").json()["assignment_id"] == body["assignment_id"]


def test_start_challenge_requires_a_token() -> None:
    client = _client(_runtime())
    response = client.post(f"/api/v1/challenges/{SECOND}/start", json={})
    assert response.status_code == 401


def test_start_unknown_challenge_is_a_structured_404() -> None:
    client = _client(_runtime())
    response = client.post("/api/v1/challenges/nope/start", json={}, headers=AUTH)
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "content_not_found"


def test_progress_can_be_read_for_an_unselected_skill() -> None:
    assert runner.invoke(app, ["path", "use", SKILL_ID]).exit_code == 0
    assert runner.invoke(app, ["challenge", "next"]).exit_code == 0
    client = _client(_runtime())

    response = client.get("/api/v1/progress", params={"skill_id": SKILL_ID})

    assert response.status_code == 200
    body = response.json()
    assert body["skill_id"] == SKILL_ID
    assert body["challenges"][0]["state"] == "active"


def test_progress_for_an_unknown_skill_is_a_structured_404() -> None:
    client = _client(_runtime())
    response = client.get("/api/v1/progress", params={"skill_id": "does/not-exist"})
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "content_not_found"


# -- Challenge detail -------------------------------------------------------


def test_challenge_detail_returns_contract_and_safe_problem_html() -> None:
    client = _client(_runtime())
    response = client.get(f"/api/v1/challenges/{RUNNER}")
    assert response.status_code == 200
    body = response.json()
    assert body["id"] == RUNNER
    assert body["skill_id"] == SKILL_ID
    assert any("linear scan" in objective for objective in body["objectives"])
    assert body["deliverables"][0]["path"] == "starter/solution.py"
    assert body["problem_html"] is not None
    assert "<h1>" in body["problem_html"]
    assert "<script" not in body["problem_html"]


def test_unknown_challenge_is_a_structured_404() -> None:
    client = _client(_runtime())
    response = client.get("/api/v1/challenges/nope")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "content_not_found"


# -- Preparing the workspace ("take it") ------------------------------------


def test_prepare_workspace_through_the_api_copies_starter_files() -> None:
    assert runner.invoke(app, ["path", "use", SKILL_ID]).exit_code == 0
    client = _client(_runtime())
    assignment_id = client.post("/api/v1/assignments", json={}, headers=AUTH).json()["assignment_id"]

    response = client.post(f"/api/v1/assignments/{assignment_id}/workspace", json={}, headers=AUTH)

    assert response.status_code == 200
    body = response.json()
    assert body["assignment_id"] == assignment_id
    assert body["challenge_id"] == FIRST
    assert body["prepared"] is True
    assert "problem.md" in body["copied"]
    assert str(Path.home()) not in response.text


def test_prepare_workspace_for_a_non_active_assignment_is_rejected() -> None:
    _activate_second_challenge()
    runtime = _runtime()
    earlier = next(item for item in runtime.progression_service().history() if item.challenge_id == FIRST)
    client = _client(runtime)

    response = client.post(f"/api/v1/assignments/{earlier.id}/workspace", json={}, headers=AUTH)

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "assignment_not_active"


def test_prepare_workspace_requires_a_bearer_token() -> None:
    assert runner.invoke(app, ["path", "use", SKILL_ID]).exit_code == 0
    client = _client(_runtime())
    assignment_id = client.post("/api/v1/assignments", json={}, headers=AUTH).json()["assignment_id"]

    response = client.post(f"/api/v1/assignments/{assignment_id}/workspace", json={})

    assert response.status_code == 401


# -- Static web UI serving --------------------------------------------------


def _write_web(tmp_path: Path) -> Path:
    web = tmp_path / "web"
    (web / "assets").mkdir(parents=True)
    (web / "index.html").write_text("<!doctype html><div id='root'>HSF UI</div>", encoding="utf-8")
    (web / "assets" / "app.js").write_text("console.log('hsf');", encoding="utf-8")
    return web


def test_built_web_ui_is_served_from_the_same_origin(tmp_path: Path) -> None:
    web = _write_web(tmp_path)
    client = _client(_runtime(), web_root=web)

    index = client.get("/")
    assert index.status_code == 200
    assert "HSF UI" in index.text

    script = client.get("/assets/app.js")
    assert script.status_code == 200
    assert "console.log" in script.text


def test_web_ui_falls_back_to_index_but_never_shadows_the_api(tmp_path: Path) -> None:
    web = _write_web(tmp_path)
    client = _client(_runtime(), web_root=web)

    deep_link = client.get("/practice")
    assert deep_link.status_code == 200
    assert "HSF UI" in deep_link.text

    health = client.get("/api/v1/health")
    assert health.status_code == 200
    assert health.json()["status"] == "ok"

    missing_api = client.get("/api/v1/does-not-exist")
    assert missing_api.status_code == 404
    assert missing_api.json()["error"]["code"] == "not_found"


def test_web_ui_never_serves_files_outside_the_web_root(tmp_path: Path) -> None:
    web = _write_web(tmp_path)
    (tmp_path / "secret.txt").write_text("do-not-serve", encoding="utf-8")
    client = _client(_runtime(), web_root=web)

    for path in ("/../secret.txt", "/assets/../../secret.txt", "/..%2Fsecret.txt"):
        response = client.get(path)
        assert "do-not-serve" not in response.text


def test_api_still_works_without_a_built_web_ui(tmp_path: Path) -> None:
    client = _client(_runtime(), web_root=tmp_path / "missing")
    assert client.get("/").status_code == 404
    assert client.get("/api/v1/health").status_code == 200
