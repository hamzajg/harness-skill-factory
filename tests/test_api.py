"""Contract tests for the M4.5 local REST service.

These exercise the FastAPI surface end to end through :class:`TestClient`
against an isolated HSF runtime (``HSF_HOME``/``HSF_CONTENT_ROOT`` point at a
temporary directory and the bundled content root). They cover the M4.5
acceptance criteria: the versioned endpoint list and loopback default, delegation
to application use cases, stable DTOs and OpenAPI, consistent error mapping, the
local CORS/origin/token write protections, the preserved M4.1/M4.2 check and
submit invariants, isolated runtime dependencies, and that the CLI stays free of
the optional web stack.

FastAPI is an optional dependency (the ``hsf[serve]`` extra) installed for
development and CI. When it is absent these tests skip rather than fail; the
architectural guarantees that must hold without it live in
:mod:`tests.test_architecture`.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

pytest.importorskip("fastapi", reason="the web framework is an optional extra (hsf[serve])")
pytest.importorskip("httpx", reason="TestClient needs httpx")

from fastapi.testclient import TestClient
from typer.testing import CliRunner

from hsf import resources
from hsf.api.app import create_app
from hsf.api.binding import DEFAULT_SERVE_HOST, DEFAULT_SERVE_PORT, is_loopback_host
from hsf.cli.app import app
from hsf.config.settings import load_settings
from hsf.domain.assessment import Assessment, AssessmentEvaluator
from hsf.runtime import Runtime
from tests import support

SKILL_ID = support.REAL_SKILL_ID
FIRST = support.REAL_FIRST_CHALLENGE
SECOND = support.REAL_SECOND_CHALLENGE
THIRD = support.REAL_THIRD_CHALLENGE
FOURTH = support.REAL_FOURTH_CHALLENGE
FIFTH = support.REAL_FIFTH_CHALLENGE
SIXTH = support.REAL_SIXTH_CHALLENGE
SEVENTH = support.REAL_SEVENTH_CHALLENGE
EIGHTH = support.REAL_EIGHTH_CHALLENGE
RUNNER = support.REAL_RUNNER_CHALLENGE

#: The versioned endpoints M4.5 ships.
EXPECTED_PATHS = {
    "/api/v1/health",
    "/api/v1/skills",
    "/api/v1/skills/{skill_id}",
    "/api/v1/challenges/{challenge_id}",
    "/api/v1/challenges/{challenge_id}/start",
    "/api/v1/paths/current",
    "/api/v1/assignments",
    "/api/v1/assignments/current",
    "/api/v1/assignments/{assignment_id}",
    "/api/v1/assignments/{assignment_id}/workspace",
    "/api/v1/assignments/{assignment_id}/checks",
    "/api/v1/assignments/{assignment_id}/submissions",
    "/api/v1/submissions/{submission_id}",
    "/api/v1/submissions/{submission_id}/assessment",
    "/api/v1/assessments/{assessment_id}",
    "/api/v1/assignments/{assignment_id}/decisions",
    "/api/v1/progress",
}

CORRECT_SOLUTION = (
    "def linear_search(values: list[int], target: int) -> int:\n"
    "    for index, value in enumerate(values):\n"
    "        if value == target:\n"
    "            return index\n"
    "    return -1\n"
)

TOKEN = "test-bearer-token"
_BIND = ("127.0.0.1", 8722)
BASE_URL = f"http://{_BIND[0]}:{_BIND[1]}"
AUTH = {"Authorization": f"Bearer {TOKEN}"}

runner = CliRunner()


@pytest.fixture(autouse=True)
def _isolate_settings(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("HSF_HOME", str(tmp_path / "home"))
    monkeypatch.setenv("HSF_CONTENT_ROOT", str(resources.content_root()))
    monkeypatch.setattr("hsf.api.server.run", lambda *args, **kwargs: None)


# -- Helpers ---------------------------------------------------------------


def _runtime() -> Runtime:
    """Build the shared composition root from the isolated environment."""
    return Runtime(load_settings())


def _client(runtime: Runtime, *, base_url: str = BASE_URL, web_root: Path | None = None) -> TestClient:
    app = create_app(runtime, token=TOKEN, host=_BIND[0], port=_BIND[1], web_root=web_root)
    return TestClient(app, base_url=base_url)


def _activate_runner_challenge() -> None:
    """Select the skill and advance past the manual challenges to the runner challenge."""
    assert runner.invoke(app, ["path", "use", SKILL_ID]).exit_code == 0
    assert runner.invoke(app, ["challenge", "next"]).exit_code == 0
    assert runner.invoke(app, ["continue"]).exit_code == 0
    assert runner.invoke(app, ["continue"]).exit_code == 0


def _provisioned_workspace() -> Path:
    opened = runner.invoke(app, ["open", "--print"])
    assert opened.exit_code == 0
    page = Path(opened.stdout.split("Open this page in your browser: ", 1)[1].strip())
    return page.parent


def _active_assignment_id(runtime: Runtime) -> str:
    return runtime.practice_service().active().assignment.id


# -- Endpoint list and loopback default (acceptance 1, 3) -------------------


def test_binding_defaults_to_loopback() -> None:
    assert DEFAULT_SERVE_HOST == "127.0.0.1"
    assert is_loopback_host(DEFAULT_SERVE_HOST)
    assert not is_loopback_host("0.0.0.0")
    assert not is_loopback_host("10.0.0.5")


def test_openapi_publishes_exactly_the_versioned_endpoints() -> None:
    client = _client(_runtime())
    document = client.get("/openapi.json").json()
    assert set(document["paths"]) == EXPECTED_PATHS
    # The interactive docs are served.
    assert client.get("/docs").status_code == 200
    assert client.get("/openapi.json").status_code == 200


def test_openapi_document_never_contains_the_token() -> None:
    client = _client(_runtime())
    body = client.get("/openapi.json").text
    assert TOKEN not in body


def test_serve_command_defaults_to_loopback(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    calls: dict[str, Any] = {}

    def _fake_run(runtime: Runtime, *, host: str, port: int, token: str) -> None:
        calls.update(host=host, port=port, token=token)

    monkeypatch.setattr("hsf.api.server.run", _fake_run)

    result = runner.invoke(app, ["serve"])

    assert result.exit_code == 0
    assert calls["host"] == "127.0.0.1"
    assert calls["port"] == DEFAULT_SERVE_PORT
    assert calls["token"]
    token_file = Path(tmp_path / "home" / "serve-token")
    assert token_file.exists()
    assert token_file.stat().st_mode & 0o777 == 0o600


def test_serve_command_accepts_explicit_host_and_port(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: dict[str, Any] = {}

    def _fake_run(runtime: Runtime, *, host: str, port: int, token: str) -> None:
        calls.update(host=host, port=port)

    monkeypatch.setattr("hsf.api.server.run", _fake_run)

    result = runner.invoke(app, ["serve", "--host", "127.0.0.1", "--port", "9001"])

    assert result.exit_code == 0
    assert calls == {"host": "127.0.0.1", "port": 9001}


def test_serve_command_warns_on_a_non_loopback_bind(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("hsf.api.server.run", lambda *args, **kwargs: None)

    result = runner.invoke(app, ["serve", "--host", "0.0.0.0"])

    assert result.exit_code == 0
    assert "WARNING" in result.output


# -- Health and catalogue ---------------------------------------------------


def test_health_reports_a_stable_shape() -> None:
    client = _client(_runtime())
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    assert set(response.json()) == {"status", "version", "database_ok"}
    assert response.json()["status"] == "ok"
    assert response.json()["database_ok"] is True


def test_list_skills_returns_structured_summaries() -> None:
    client = _client(_runtime())
    body = client.get("/api/v1/skills").json()
    assert body["total"] == 3
    item = body["items"][0]
    assert item["id"] == SKILL_ID
    assert item["challenge_count"] == 8


def test_get_skill_detail_lists_challenges() -> None:
    client = _client(_runtime())
    body = client.get(f"/api/v1/skills/{SKILL_ID}").json()
    assert body["id"] == SKILL_ID
    assert [challenge["id"] for challenge in body["challenges"]] == [
        FIRST,
        SECOND,
        THIRD,
        FOURTH,
        FIFTH,
        SIXTH,
        SEVENTH,
        EIGHTH,
    ]
    assert body["progression_strategy"] == "ordered"


def test_unknown_skill_is_a_structured_404() -> None:
    client = _client(_runtime())
    response = client.get("/api/v1/skills/does-not-exist")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "content_not_found"


# -- Paths and assignments --------------------------------------------------


def test_current_path_without_a_selection_is_a_structured_404() -> None:
    client = _client(_runtime())
    response = client.get("/api/v1/paths/current")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "no_selected_path"


def test_current_path_returns_the_selected_skill() -> None:
    assert runner.invoke(app, ["path", "use", SKILL_ID]).exit_code == 0
    client = _client(_runtime())
    body = client.get("/api/v1/paths/current").json()
    assert body["skill"]["id"] == SKILL_ID


def test_current_assignment_reports_status_and_consent_scope() -> None:
    _activate_runner_challenge()
    client = _client(_runtime())
    body = client.get("/api/v1/assignments/current").json()
    assert body["challenge_id"] == RUNNER
    assert body["status"] == "created"
    assert body["consent"]["adapter"] == "python-pytest"
    assert body["consent"]["checks_source"] == "canonical"


def test_current_assignment_without_one_is_a_structured_404() -> None:
    assert runner.invoke(app, ["path", "use", SKILL_ID]).exit_code == 0
    client = _client(_runtime())
    response = client.get("/api/v1/assignments/current")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "no_active_assignment"


def test_current_path_without_one_is_a_structured_404() -> None:
    client = _client(_runtime())
    response = client.get("/api/v1/paths/current")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "no_selected_path"


def test_assignment_lookup_by_id_includes_only_the_active_consent_scope() -> None:
    _activate_runner_challenge()
    runtime = _runtime()
    history = runtime.progression_service().history()
    earlier = next(assignment for assignment in history if assignment.challenge_id == FIRST)

    client = _client(runtime)
    response = client.get(f"/api/v1/assignments/{earlier.id}")
    assert response.status_code == 200
    body = response.json()
    assert body["assignment_id"] == earlier.id
    assert body["challenge_id"] == FIRST
    # A non-active assignment exposes no consent scope.
    assert body["consent"] is None


def test_unknown_assignment_lookup_is_a_structured_404() -> None:
    client = _client(_runtime())
    response = client.get("/api/v1/assignments/asg-unknown")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "assignment_not_found"


# -- Checks: consent and integrity (acceptance 6) ---------------------------


def test_checks_without_confirmation_reports_scope_without_recording() -> None:
    _activate_runner_challenge()
    _provisioned_workspace()
    runtime = _runtime()
    client = _client(runtime)

    response = client.post(f"/api/v1/assignments/{_active_assignment_id(runtime)}/checks", json={}, headers=AUTH)

    assert response.status_code == 200
    body = response.json()
    assert body["ran"] is False
    assert body["consent_required"] is True
    assert body["consent"]["adapter"] == "python-pytest"
    assert runtime.practice_service().record_for(_active_assignment_id(runtime)).evidence == ()


def test_checks_with_confirmation_run_and_record_evidence() -> None:
    _activate_runner_challenge()
    workspace = _provisioned_workspace()
    (workspace / "starter" / "solution.py").write_text(CORRECT_SOLUTION, encoding="utf-8")
    runtime = _runtime()
    client = _client(runtime)

    response = client.post(
        f"/api/v1/assignments/{_active_assignment_id(runtime)}/checks", json={"confirm": True}, headers=AUTH
    )

    assert response.status_code == 200
    body = response.json()
    assert body["ran"] is True
    assert body["checks"][0]["status"] == "passed"
    assert body["checks"][0]["authoritative"] is True


def test_checks_reject_a_stale_consent_scope() -> None:
    _activate_runner_challenge()
    _provisioned_workspace()
    runtime = _runtime()
    client = _client(runtime)
    scope = client.get("/api/v1/assignments/current").json()["consent"]
    scope["checks_digest"] = "stale-" + "0" * 60

    response = client.post(
        f"/api/v1/assignments/{_active_assignment_id(runtime)}/checks",
        json={"confirm": True, "expected_consent": scope},
        headers=AUTH,
    )

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "consent_stale"


def test_checks_on_a_manual_challenge_report_no_checks() -> None:
    assert runner.invoke(app, ["path", "use", SKILL_ID]).exit_code == 0
    assert runner.invoke(app, ["challenge", "next"]).exit_code == 0
    runtime = _runtime()
    client = _client(runtime)

    response = client.post(
        f"/api/v1/assignments/{_active_assignment_id(runtime)}/checks", json={"confirm": True}, headers=AUTH
    )

    assert response.status_code == 200
    body = response.json()
    assert body["ran"] is False
    assert body["consent_required"] is False
    assert "no automated checks" in body["message"]


def test_checks_on_a_non_active_assignment_are_rejected() -> None:
    _activate_runner_challenge()
    _provisioned_workspace()
    runtime = _runtime()
    earlier = next(
        assignment for assignment in runtime.progression_service().history() if assignment.challenge_id == FIRST
    )
    client = _client(runtime)

    response = client.post(f"/api/v1/assignments/{earlier.id}/checks", json={"confirm": True}, headers=AUTH)

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "assignment_not_active"


# -- Submissions (acceptance 6) ---------------------------------------------


def test_submit_without_confirmation_does_not_capture() -> None:
    _activate_runner_challenge()
    _provisioned_workspace()
    runtime = _runtime()
    client = _client(runtime)

    response = client.post(f"/api/v1/assignments/{_active_assignment_id(runtime)}/submissions", json={}, headers=AUTH)

    assert response.status_code == 200
    body = response.json()
    assert body["captured"] is False
    assert body["submission"] is None
    assert runtime.practice_service().record_for(_active_assignment_id(runtime)).submissions == ()


def test_submit_captures_an_immutable_snapshot() -> None:
    _activate_runner_challenge()
    _provisioned_workspace()
    runtime = _runtime()
    client = _client(runtime)

    response = client.post(
        f"/api/v1/assignments/{_active_assignment_id(runtime)}/submissions", json={"confirm": True}, headers=AUTH
    )

    assert response.status_code == 200
    body = response.json()
    assert body["captured"] is True
    assert body["challenge_id"] == RUNNER
    assert body["submission"]["attempt_number"] == 1
    assert body["submission"]["recoverable"] is True


def test_submit_rejects_a_stale_content_digest() -> None:
    _activate_runner_challenge()
    _provisioned_workspace()
    runtime = _runtime()
    client = _client(runtime)

    response = client.post(
        f"/api/v1/assignments/{_active_assignment_id(runtime)}/submissions",
        json={"confirm": True, "expected_content_digest": "b" * 64},
        headers=AUTH,
    )

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "content_digest_stale"


def test_submission_lookup_and_assessment_report_existing_evidence_only() -> None:
    _activate_runner_challenge()
    workspace = _provisioned_workspace()
    (workspace / "starter" / "solution.py").write_text(CORRECT_SOLUTION, encoding="utf-8")
    assert runner.invoke(app, ["test", "--yes"]).exit_code == 0

    runtime = _runtime()
    client = _client(runtime)
    submission_id = client.post(
        f"/api/v1/assignments/{_active_assignment_id(runtime)}/submissions", json={"confirm": True}, headers=AUTH
    ).json()["submission"]["submission_id"]

    detail = client.get(f"/api/v1/submissions/{submission_id}").json()
    assert detail["submission_id"] == submission_id
    assert detail["challenge_id"] == RUNNER

    assessment = client.get(f"/api/v1/submissions/{submission_id}/assessment").json()
    assert assessment["submission_id"] == submission_id
    assert len(assessment["submissions"]) == 1
    assert len(assessment["evidence"]) == 1
    assert assessment["evidence"][0]["status"] == "passed"
    # No assessment has been recorded yet, so the read path derives no verdict.
    assert assessment["assessments"] == []
    assert "verdict" not in assessment
    assert "score" not in assessment
    assert "stored assessments" in assessment["note"].lower()


def test_recorded_assessment_is_readable_through_the_api() -> None:
    """The CLI records an assessment; the API returns that same stored result (M5)."""
    _activate_runner_challenge()
    workspace = _provisioned_workspace()
    (workspace / "starter" / "solution.py").write_text(CORRECT_SOLUTION, encoding="utf-8")
    assert runner.invoke(app, ["test", "--yes"]).exit_code == 0
    submitted = runner.invoke(app, ["submit", "--json"])
    assert submitted.exit_code == 0
    review = runner.invoke(app, ["review", "--json"])
    assert review.exit_code == 0
    recorded = json.loads(review.stdout)
    assessment_id = recorded["id"]
    submission_id = recorded["submission_id"]

    client = _client(_runtime())

    listing = client.get(f"/api/v1/submissions/{submission_id}/assessment").json()
    assert [item["assessment_id"] for item in listing["assessments"]] == [assessment_id]

    detail = client.get(f"/api/v1/assessments/{assessment_id}").json()
    # The REST view agrees with the CLI result on the same stored record.
    assert detail["assessment_id"] == assessment_id
    assert detail["submission_id"] == submission_id
    assert detail["status"] == recorded["status"]
    assert detail["verdict"] == recorded["verdict"]
    assert {item["criterion_id"] for item in detail["criteria"]} == {
        item["criterion_id"] for item in recorded["criteria"]
    }
    assert detail["rubric_id"] == recorded["rubric_id"]


def _assessment_with_evaluator(evaluator: AssessmentEvaluator) -> Assessment:
    return Assessment(
        id="asm-provenance",
        submission_id="sub-1",
        assignment_id="asg-1",
        challenge_id=FIRST,
        challenge_version="1.0.0",
        content_digest="content-digest",
        manifest_digest="manifest-digest",
        rubric_id="rubric",
        rubric_version="1.0.0",
        rubric_digest="rubric-digest",
        assessed_at="2026-01-01T00:00:00+00:00",
        status="complete",
        verdict="meets_expectations",
        evaluator=evaluator,
        criteria=(),
        competencies=(),
        findings=(),
        limitations=(),
    )


def test_assessment_detail_surfaces_ai_evaluator_provenance() -> None:
    """An AI-produced assessment stays distinguishable from a deterministic one (F-04)."""
    from hsf.api.app import _assessment_detail

    detail = _assessment_detail(
        _assessment_with_evaluator(
            AssessmentEvaluator(
                deterministic_engine_version="engine-1",
                provider="openai-compatible",
                model="gpt-4o-mini",
                prompt_version="assessment/1",
            )
        )
    )

    assert detail.engine_version == "engine-1"
    assert detail.provider == "openai-compatible"
    assert detail.model == "gpt-4o-mini"
    assert detail.prompt_version == "assessment/1"


def test_assessment_detail_leaves_provenance_empty_for_deterministic_reviews() -> None:
    """A deterministic review carries no provider identity (F-04)."""
    from hsf.api.app import _assessment_detail

    detail = _assessment_detail(
        _assessment_with_evaluator(AssessmentEvaluator(deterministic_engine_version="engine-1"))
    )

    assert detail.engine_version == "engine-1"
    assert detail.provider is None
    assert detail.model is None
    assert detail.prompt_version is None


def test_unknown_assessment_lookup_is_a_structured_404() -> None:
    client = _client(_runtime())
    response = client.get("/api/v1/assessments/asm-unknown")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "assessment_not_found"


def test_unknown_submission_lookup_is_a_structured_404() -> None:
    client = _client(_runtime())
    response = client.get("/api/v1/submissions/sub-unknown")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "submission_not_found"


# -- Decisions and progress -------------------------------------------------


def test_decision_records_and_resolves_the_next_challenge() -> None:
    _activate_runner_challenge()
    runtime = _runtime()
    client = _client(runtime)

    response = client.post(
        f"/api/v1/assignments/{_active_assignment_id(runtime)}/decisions",
        json={"action": "continue", "reason": "ready for the next one"},
        headers=AUTH,
    )

    assert response.status_code == 200
    body = response.json()
    assert body["action"] == "continue"
    assert body["next_challenge_id"] == FOURTH
    assert body["path_complete"] is False


def test_decision_rejects_an_unknown_action() -> None:
    _activate_runner_challenge()
    runtime = _runtime()
    client = _client(runtime)

    response = client.post(
        f"/api/v1/assignments/{_active_assignment_id(runtime)}/decisions", json={"action": "nope"}, headers=AUTH
    )

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "invalid_request"


def test_progress_reports_per_challenge_states() -> None:
    _activate_runner_challenge()
    client = _client(_runtime())
    body = client.get("/api/v1/progress").json()
    states = {entry["challenge_id"]: entry["state"] for entry in body["challenges"]}
    assert states[FIRST] == "continued"
    assert states[SECOND] == "continued"
    assert states[THIRD] == "active"
    assert states[FOURTH] == "not_started"
    assert body["active_assignment_id"]


# -- Local security (acceptance 5) ------------------------------------------


def test_reads_are_open_on_loopback_without_a_token() -> None:
    client = _client(_runtime())
    assert client.get("/api/v1/health").status_code == 200


def test_writes_require_a_bearer_token() -> None:
    _activate_runner_challenge()
    runtime = _runtime()
    client = _client(runtime)
    response = client.post(f"/api/v1/assignments/{_active_assignment_id(runtime)}/checks", json={"confirm": True})
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "unauthorized"


def test_writes_reject_a_wrong_bearer_token() -> None:
    _activate_runner_challenge()
    runtime = _runtime()
    client = _client(runtime)
    response = client.post(
        f"/api/v1/assignments/{_active_assignment_id(runtime)}/checks",
        json={"confirm": True},
        headers={"Authorization": "Bearer not-the-token"},
    )
    assert response.status_code == 401


def test_writes_require_a_json_media_type() -> None:
    _activate_runner_challenge()
    runtime = _runtime()
    client = _client(runtime)
    response = client.post(
        f"/api/v1/assignments/{_active_assignment_id(runtime)}/checks",
        headers={**AUTH, "Content-Type": "text/plain"},
        content=b"confirm=true",
    )
    assert response.status_code == 415
    assert response.json()["error"]["code"] == "unsupported_media_type"


def test_a_disallowed_host_is_rejected() -> None:
    client = _client(_runtime(), base_url="http://evil.example.com")
    response = client.get("/api/v1/health")
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "host_not_allowed"


def test_a_cross_origin_request_is_rejected() -> None:
    client = _client(_runtime())
    response = client.get("/api/v1/health", headers={"Origin": "http://evil.example.com"})
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "origin_not_allowed"


def test_no_wildcard_cors_headers_are_emitted() -> None:
    client = _client(_runtime())
    response = client.get("/api/v1/health", headers={"Origin": f"http://{_BIND[0]}:{_BIND[1]}"})
    assert response.status_code == 200
    assert "access-control-allow-origin" not in response.headers
    preflight = client.options("/api/v1/health", headers={"Origin": f"http://{_BIND[0]}:{_BIND[1]}"})
    assert "access-control-allow-origin" not in preflight.headers


# -- Correlation ids and error envelope (acceptance 4) ----------------------


def test_responses_carry_a_correlation_id() -> None:
    client = _client(_runtime())
    response = client.get("/api/v1/health")
    assert response.headers["X-Request-ID"]


def test_error_envelope_carries_a_correlation_id_and_code() -> None:
    client = _client(_runtime())
    response = client.get("/api/v1/paths/current")
    assert response.status_code == 404
    body = response.json()
    assert set(body) == {"error", "correlation_id"}
    assert set(body["error"]) == {"code", "message"}
    assert body["correlation_id"] == response.headers["X-Request-ID"]


def test_unknown_route_uses_the_standard_envelope() -> None:
    client = _client(_runtime())
    response = client.get("/api/v1/does-not-exist")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"


# -- Delegation and output hygiene (acceptance 2) ---------------------------


def test_the_rest_adapter_contains_no_direct_persistence_access() -> None:
    import hsf.api.app as module

    source = Path(module.__file__).read_text(encoding="utf-8")

    # Routes delegate to runtime services; they never touch SQL or the concrete
    # persistence package directly.
    assert "sqlite3" not in source
    assert "hsf.persistence" not in source
    assert "Runtime" in source


def test_responses_never_leak_workspace_paths_or_the_token(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("HSF_API_TEST_SECRET", "s3cr3t-value-do-not-leak")
    _activate_runner_challenge()
    workspace = _provisioned_workspace()
    (workspace / "starter" / "solution.py").write_text(CORRECT_SOLUTION, encoding="utf-8")
    runtime = _runtime()
    client = _client(runtime)
    active = _active_assignment_id(runtime)

    responses = (
        client.get("/api/v1/health"),
        client.get("/api/v1/skills"),
        client.get(f"/api/v1/challenges/{RUNNER}"),
        client.get("/api/v1/assignments/current"),
        client.get(f"/api/v1/assignments/{active}"),
        client.get("/api/v1/progress"),
        client.post("/api/v1/assignments", json={}, headers=AUTH),
        client.post(f"/api/v1/assignments/{active}/workspace", json={}, headers=AUTH),
        client.post(f"/api/v1/assignments/{active}/checks", json={"confirm": True}, headers=AUTH),
        client.post(f"/api/v1/assignments/{active}/submissions", json={"confirm": True}, headers=AUTH),
        client.get("/openapi.json"),
    )

    blob = "\n".join(response.text for response in responses)
    assert "s3cr3t-value-do-not-leak" not in blob
    assert str(tmp_path) not in blob
    assert str(Path.home()) not in blob
    assert TOKEN not in blob
