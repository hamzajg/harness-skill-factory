"""Cross-layer integration regression tests for the hardening contracts (Prompt 05).

These tests exercise the real SQLite database, filesystem artifact store,
composition root (:class:`hsf.runtime.Runtime`), CLI, MCP SDK adapter, and
FastAPI REST service together against isolated temporary homes. They verify:

1. **Artifact integrity** — tampering with stored bytes after submission makes
   storage verification/restore, deterministic and AI assessment
   (``review``/``assess``/``package``), and MCP ``hsf_get_assessment_package``
   fail closed with a typed integrity error without returning unverified bytes.
2. **Host-managed assessment consent** — metadata-only scope retrieval leaks no
   source bytes, missing or altered consent scopes are rejected across every
   bound field, exact echoed consent succeeds, and a new submission or changed
   rubric invalidates prior consent.
3. **Submission consistency** — DB trigger failure rolls back submission and
   assignment together with no artifact left behind; a simulated crash between
   artifact publication and DB commit leaves an orphan that idempotent
   reconciliation across a restarted runtime reclaims without ever touching a
   committed submission's artifact.
4. **MCP bootstrap lifecycle** — starting from a clean ``HSF_HOME`` with no CLI
   commands, an MCP host can discover/select a path, start a challenge
   idempotently, and handle no-path, invalid-path, active-assignment, and
   exhausted-path cases cleanly.
5. **CLI / MCP / REST parity** — all three adapters share one learner database,
   observe identical state transitions, and enforce the same confirmation,
   stale-consent, stale-digest, and active-assignment rules.
"""

from __future__ import annotations

import asyncio
import json
import sqlite3
from collections.abc import Awaitable, Callable
from contextlib import closing
from pathlib import Path
from typing import Any

import pytest

pytest.importorskip("mcp", reason="the MCP SDK is an optional extra (hsf[mcp])")
pytest.importorskip("fastapi", reason="the web framework is an optional extra (hsf[serve])")
pytest.importorskip("httpx", reason="TestClient needs httpx")

from fastapi.testclient import TestClient
from mcp import Client
from typer.testing import CliRunner

from hsf import resources
from hsf.api.app import create_app
from hsf.application.ai import AiService
from hsf.application.errors import HostAssessmentConsentRequiredError, SubmissionNotAssessableError
from hsf.artifacts.errors import ArtifactIntegrityError
from hsf.artifacts.store import FileSystemArtifactStore
from hsf.cli.app import app as cli_app
from hsf.config.settings import load_settings
from hsf.domain.ai import AiCompletionRequest, AiCompletionResponse
from hsf.mcp.server import build_server
from hsf.persistence.submissions import SqliteSubmissionRecorder
from hsf.runtime import Runtime
from hsf.submission.capture import SubmissionCapture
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

SOLUTION = (
    "def linear_search(values: list[int], target: int) -> int:\n"
    "    for index, value in enumerate(values):\n"
    "        if value == target:\n"
    "            return index\n"
    "    return -1\n"
)

TOKEN = "integration-test-token"
_BIND = ("127.0.0.1", 8722)
BASE_URL = f"http://{_BIND[0]}:{_BIND[1]}"
AUTH = {"Authorization": f"Bearer {TOKEN}"}

runner = CliRunner()


class _RecordingProvider:
    """Minimal AiProvider fake that records calls so fail-closed tests can assert zero sends."""

    def __init__(self) -> None:
        self.calls: list[AiCompletionRequest] = []

    def name(self) -> str:
        return "test-provider"

    def model(self) -> str:
        return "test-model"

    def complete(self, request: AiCompletionRequest) -> AiCompletionResponse:
        self.calls.append(request)
        raise AssertionError("Provider must not be called when artifact verification fails.")


@pytest.fixture(autouse=True)
def _isolate_home(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("HSF_HOME", str(tmp_path / "home"))
    monkeypatch.setenv("HSF_CONTENT_ROOT", str(resources.content_root()))


def _runtime() -> Runtime:
    return Runtime(load_settings())


def _mcp_call(runtime: Runtime, script: Callable[[Client], Awaitable[Any]]) -> Any:
    server = build_server(runtime)

    async def go() -> Any:
        async with Client(server) as client:
            return await script(client)

    return asyncio.run(go())


def _rest_client(runtime: Runtime) -> TestClient:
    return TestClient(create_app(runtime, token=TOKEN, host=_BIND[0], port=_BIND[1]), base_url=BASE_URL)


def _setup_runner_challenge_with_submission() -> tuple[Runtime, str, str]:
    """Select the skill, advance to cs-fnd-002, write a solution, and submit it."""
    assert runner.invoke(cli_app, ["path", "use", SKILL_ID]).exit_code == 0
    assert runner.invoke(cli_app, ["challenge", "next"]).exit_code == 0
    assert runner.invoke(cli_app, ["continue"]).exit_code == 0
    assert runner.invoke(cli_app, ["continue"]).exit_code == 0
    assert runner.invoke(cli_app, ["open", "--print"]).exit_code == 0

    runtime = _runtime()
    active = runtime.progression_service().active().assignment
    solution = Path(active.workspace) / "starter" / "solution.py"
    solution.write_text(SOLUTION, encoding="utf-8")

    result = runtime.practice_service().submit()
    return runtime, active.id, result.submission.id


def _ai_service_with_provider(runtime: Runtime, provider: _RecordingProvider) -> AiService:
    settings = runtime.settings
    return AiService(
        runtime.catalogue,
        runtime.progression_service(),
        runtime.practice_service()._submissions,
        runtime.assessment_service()._assignments,
        runtime.assessment_service(),
        FileSystemArtifactStore(settings.artifacts_root),
        provider=provider,
    )


# -- 1. Artifact integrity --------------------------------------------------


def test_tampered_artifact_fails_closed_across_storage_ai_and_mcp(tmp_path: Path) -> None:
    runtime, _assignment_id, submission_id = _setup_runner_challenge_with_submission()
    storage = runtime.storage_service()
    stored = runtime.practice_service().submission(submission_id)
    assert stored.artifact_reference is not None

    # Healthy restore produces the exact submitted bytes.
    good_out = tmp_path / "good-restore"
    restored = storage.restore(submission_id, good_out)
    assert any(item.path == "starter/solution.py" for item in restored)
    assert (good_out / "starter" / "solution.py").read_text(encoding="utf-8") == SOLUTION

    # Tamper with stored artifact bytes after submission.
    tampered_file = runtime.settings.artifacts_root / stored.artifact_reference / "files" / "starter" / "solution.py"
    tampered_file.write_text("TAMPERED_SENTINEL = True\n", encoding="utf-8")

    # Storage layer fails closed and exposes nothing on disk.
    bad_out = tmp_path / "bad-restore"
    assert storage.verify(submission_id) is False
    assert [item.state for item in storage.status().submissions] == ["missing"]
    with pytest.raises(ArtifactIntegrityError):
        storage.restore(submission_id, bad_out)
    assert not bad_out.exists()

    # AI preparation (review, assess, and host-managed package) fails closed without calling provider.
    provider = _RecordingProvider()
    ai = _ai_service_with_provider(runtime, provider)
    with pytest.raises(ArtifactIntegrityError):
        ai.review(consent=ai.consent_request("review", submission_id=submission_id), submission_id=submission_id)
    with pytest.raises(ArtifactIntegrityError):
        ai.assess(consent=ai.consent_request("assessment", submission_id=submission_id), submission_id=submission_id)
    with pytest.raises(ArtifactIntegrityError):
        ai.package(consent=ai.host_consent_request(submission_id=submission_id), submission_id=submission_id)
    assert provider.calls == []

    # MCP package retrieval fails closed with a bounded error even with valid consent.
    async def script(client: Client) -> Any:
        req = await client.call_tool("hsf_request_assessment_consent", {})
        scope = req.structured_content["consent"]
        return await client.call_tool("hsf_get_assessment_package", {"confirm": True, "expected_consent": scope})

    mcp_result = _mcp_call(runtime, script)
    assert mcp_result.is_error is True
    assert "TAMPERED_SENTINEL" not in json.dumps(mcp_result.content[0].text)

    # Deterministic assessment verifies the immutable artifact before recording a
    # verdict, so tampered bytes fail closed with no assessment appended.
    with pytest.raises(ArtifactIntegrityError):
        runtime.assessment_service().review(submission_id)
    assert runtime.assessment_service().history_for_submission(submission_id) == ()

    # A submission whose recorded manifest identity is missing is also refused.
    with closing(sqlite3.connect(runtime.database.path)) as connection:
        connection.execute("UPDATE submissions SET manifest_digest = NULL WHERE id = ?", (submission_id,))
        connection.commit()
    with pytest.raises(SubmissionNotAssessableError):
        runtime.assessment_service().review(submission_id)


# -- 2. Consent -------------------------------------------------------------


def test_mcp_host_assessment_consent_lifecycle_and_scope_invalidation() -> None:
    runtime, _assignment_id, submission_id = _setup_runner_challenge_with_submission()

    async def script(client: Client) -> dict[str, Any]:
        req = await client.call_tool("hsf_request_assessment_consent", {})
        denied_no_args = await client.call_tool("hsf_get_assessment_package", {})
        denied_no_scope = await client.call_tool("hsf_get_assessment_package", {"confirm": True})
        scope = dict(req.structured_content["consent"])

        mutated_denials = {}
        for field, bad_value in (
            ("submission_id", "sub-other"),
            ("manifest_digest", "0" * 64),
            ("content_digest", "0" * 64),
            ("challenge_version", "9.9.9"),
            ("rubric_id", "other-rubric.yaml"),
            ("rubric_version", "9.9.9"),
            ("rubric_digest", "0" * 64),
            ("purpose", "something_else"),
        ):
            bad_scope = dict(scope)
            bad_scope[field] = bad_value
            mutated_denials[field] = await client.call_tool(
                "hsf_get_assessment_package", {"confirm": True, "expected_consent": bad_scope}
            )

        allowed = await client.call_tool("hsf_get_assessment_package", {"confirm": True, "expected_consent": scope})

        # Capturing a new submission invalidates the earlier scope.
        await client.call_tool("hsf_submit", {"confirm": True})
        stale_after_submit = await client.call_tool(
            "hsf_get_assessment_package", {"confirm": True, "expected_consent": scope}
        )
        return {
            "req": req,
            "denied_no_args": denied_no_args,
            "denied_no_scope": denied_no_scope,
            "mutated_denials": mutated_denials,
            "allowed": allowed,
            "stale_after_submit": stale_after_submit,
        }

    outcomes = _mcp_call(runtime, script)

    req = outcomes["req"]
    assert req.is_error is False
    assert "linear_search" not in json.dumps(req.structured_content)
    disclosure = req.structured_content["disclosure"].lower()
    assert "remote" in disclosure
    assert "cannot" in disclosure
    assert req.structured_content["consent"]["submission_id"] == submission_id

    assert outcomes["denied_no_args"].is_error is True
    assert outcomes["denied_no_scope"].is_error is True
    for field, res in outcomes["mutated_denials"].items():
        assert res.is_error is True, f"Expected denial when {field} changed"

    allowed = outcomes["allowed"]
    assert allowed.is_error is False
    assert allowed.structured_content["submission_id"] == submission_id
    assert any(item["path"] == "starter/solution.py" for item in allowed.structured_content["files"])

    assert outcomes["stale_after_submit"].is_error is True


def test_changed_rubric_in_catalogue_invalidates_prior_host_consent(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    content_root = tmp_path / "content"
    support.write_demo_catalogue(content_root)
    monkeypatch.setenv("HSF_CONTENT_ROOT", str(content_root))

    runtime = _runtime()
    runtime.progression_service().use_path(support.DEMO_SKILL_ID)
    view = runtime.progression_service().next_challenge()
    workspace = Path(view.assignment.workspace)
    workspace.mkdir(parents=True, exist_ok=True)
    (workspace / "answer.py").write_text("x = 1\n", encoding="utf-8")
    runtime.practice_service().submit()

    old_consent = runtime.ai_service().host_consent_request()

    # Mutate the rubric version on disk and load a fresh runtime (simulating catalogue update).
    rubric_path = content_root / "skills" / "demo" / "skill" / "challenges" / support.DEMO_CHALLENGE_ID / "rubric.yaml"
    rubric_path.write_text(
        rubric_path.read_text(encoding="utf-8").replace("version: 1.0.0", "version: 2.0.0"),
        encoding="utf-8",
    )
    reloaded = _runtime()
    with pytest.raises(HostAssessmentConsentRequiredError):
        reloaded.ai_service().package(consent=old_consent)


# -- 3. Submission consistency ----------------------------------------------


def test_submission_failure_recovery_and_idempotent_reconciliation(monkeypatch: pytest.MonkeyPatch) -> None:
    assert runner.invoke(cli_app, ["path", "use", SKILL_ID]).exit_code == 0
    assert runner.invoke(cli_app, ["challenge", "next"]).exit_code == 0
    assert runner.invoke(cli_app, ["continue"]).exit_code == 0
    assert runner.invoke(cli_app, ["continue"]).exit_code == 0
    assert runner.invoke(cli_app, ["open", "--print"]).exit_code == 0

    runtime = _runtime()
    active = runtime.progression_service().active().assignment
    (Path(active.workspace) / "starter" / "solution.py").write_text(SOLUTION, encoding="utf-8")
    store = FileSystemArtifactStore(runtime.settings.artifacts_root)

    # Fault 1: SQLite trigger aborts the assignment UPDATE after submission INSERT.
    with closing(runtime.database.connect()) as connection:
        connection.execute(
            "CREATE TRIGGER deny_assignment_update BEFORE UPDATE ON assignments "
            "BEGIN SELECT RAISE(ABORT, 'simulated assignment update failure'); END"
        )
        connection.commit()

    with pytest.raises(sqlite3.IntegrityError):
        runtime.practice_service().submit()

    assert runtime.practice_service().record().submissions == ()
    assert runtime.progression_service().active().assignment.active_submission_id is None
    assert runtime.progression_service().active().assignment.status != "submitted"
    assert store.references() == ()

    # Drop trigger, then simulate crash between artifact publish and DB commit.
    with closing(runtime.database.connect()) as connection:
        connection.execute("DROP TRIGGER deny_assignment_update")
        connection.commit()

    real_record = SqliteSubmissionRecorder.record
    real_discard = SubmissionCapture.discard
    monkeypatch.setattr(
        SqliteSubmissionRecorder,
        "record",
        lambda self, submission, *, updated_at: (_ for _ in ()).throw(RuntimeError("crash before commit")),
    )
    monkeypatch.setattr(SubmissionCapture, "discard", lambda self, submission: False)

    with pytest.raises(RuntimeError, match="crash before commit"):
        runtime.practice_service().submit()

    assert len(store.references()) == 1
    assert runtime.practice_service().record().submissions == ()
    assert runtime.progression_service().active().assignment.active_submission_id is None

    # Restart runtime and run reconciliation twice (idempotency).
    restarted = _runtime()
    first_status = restarted.storage_service().status()
    assert len(first_status.orphaned_artifacts) == 1
    assert first_status.submissions == ()

    first_prune = restarted.storage_service().prune()
    assert len(first_prune.pruned_artifacts) == 1
    assert store.references() == ()

    second_prune = restarted.storage_service().prune()
    assert second_prune.pruned_artifacts == ()
    assert second_prune.orphaned_artifacts == ()

    # Restore real methods and confirm a subsequent submit succeeds cleanly and survives prune.
    monkeypatch.setattr(SqliteSubmissionRecorder, "record", real_record)
    monkeypatch.setattr(SubmissionCapture, "discard", real_discard)
    committed = restarted.practice_service().submit()
    assert restarted.progression_service().active().assignment.active_submission_id == committed.submission.id
    assert restarted.storage_service().verify(committed.submission.id) is True

    after_prune = restarted.storage_service().prune()
    assert after_prune.pruned_artifacts == ()
    assert restarted.storage_service().verify(committed.submission.id) is True


# -- 4. MCP bootstrap lifecycle ---------------------------------------------


def test_mcp_bootstrap_lifecycle_idempotency_and_edge_cases() -> None:
    runtime = _runtime()

    async def script(client: Client) -> dict[str, Any]:
        no_path_assignment = await client.call_tool("hsf_get_current_assignment", {})
        no_path_start = await client.call_tool("hsf_start_challenge", {})
        invalid_path = await client.call_tool("hsf_select_path", {"skill_id": "nonexistent/skill"})
        skills = await client.call_tool("hsf_list_skills", {})
        selected = await client.call_tool("hsf_select_path", {"skill_id": SKILL_ID})
        no_active_yet = await client.call_tool("hsf_get_current_assignment", {})
        started = await client.call_tool("hsf_start_challenge", {})
        retried = await client.call_tool("hsf_start_challenge", {})
        history_after_retry = len(runtime.progression_service().history())

        contours = [await client.call_tool("hsf_continue", {}) for _ in range(8)]
        after_exhaust = await client.call_tool("hsf_start_challenge", {})
        return {
            "no_path_assignment": no_path_assignment,
            "no_path_start": no_path_start,
            "invalid_path": invalid_path,
            "skills": skills,
            "selected": selected,
            "no_active_yet": no_active_yet,
            "started": started,
            "retried": retried,
            "history_after_retry": history_after_retry,
            "contours": contours,
            "after_exhaust": after_exhaust,
        }

    out = _mcp_call(runtime, script)

    assert out["no_path_assignment"].is_error is True
    assert out["no_path_start"].is_error is True
    assert out["invalid_path"].is_error is True
    assert any(item["id"] == SKILL_ID for item in out["skills"].structured_content["items"])
    assert out["selected"].is_error is False
    assert out["no_active_yet"].is_error is True

    started = out["started"].structured_content
    retried = out["retried"].structured_content
    assert started["created"] is True
    assert started["workspace_prepared"] is True
    assert started["challenge_id"] == FIRST
    assert retried["created"] is False
    assert retried["assignment_id"] == started["assignment_id"]
    assert out["history_after_retry"] == 1
    assert len(runtime.progression_service().history()) == 8

    contours = out["contours"]
    assert [item.structured_content["next_challenge_id"] for item in contours[:7]] == [
        SECOND,
        THIRD,
        FOURTH,
        FIFTH,
        SIXTH,
        SEVENTH,
        EIGHTH,
    ]
    assert contours[7].structured_content["next_challenge_id"] is None
    assert contours[7].structured_content["path_complete"] is True
    assert contours[7].structured_content["next_assignment_id"] is None
    assert out["after_exhaust"].is_error is True


# -- 5. CLI / MCP / REST parity ---------------------------------------------


def test_rest_mcp_and_cli_share_state_and_enforce_same_rules() -> None:
    mcp_runtime = _runtime()

    async def bootstrap(client: Client) -> dict[str, Any]:
        await client.call_tool("hsf_select_path", {"skill_id": SKILL_ID})
        await client.call_tool("hsf_start_challenge", {})
        await client.call_tool("hsf_continue", {})
        await client.call_tool("hsf_continue", {})
        await client.call_tool("hsf_start_challenge", {})
        current = await client.call_tool("hsf_get_current_assignment", {})
        submitted = await client.call_tool("hsf_submit", {"confirm": True})
        return {"current": current.structured_content, "submitted": submitted.structured_content}

    seeded = _mcp_call(mcp_runtime, bootstrap)
    assignment_id = seeded["current"]["assignment_id"]
    first_sub_id = seeded["submitted"]["submission"]["submission_id"]
    content_digest = seeded["current"]["content_digest"]

    # Fresh runtime for REST reads identical state from the shared SQLite DB.
    rest = _rest_client(_runtime())
    assert rest.get("/api/v1/paths/current").json()["skill"]["id"] == SKILL_ID
    current_rest = rest.get("/api/v1/assignments/current").json()
    assert current_rest["assignment_id"] == assignment_id
    assert current_rest["active_submission_id"] == first_sub_id
    assert current_rest["submission_count"] == 1
    assert (
        rest.get(f"/api/v1/submissions/{first_sub_id}").json()["manifest_digest"]
        == (seeded["submitted"]["submission"]["manifest_digest"])
    )

    # Confirm gate and stale-digest check on REST match MCP semantics.
    dry_run = rest.post(f"/api/v1/assignments/{assignment_id}/submissions", headers=AUTH, json={"confirm": False})
    assert dry_run.status_code == 200
    assert dry_run.json()["captured"] is False

    stale_digest = rest.post(
        f"/api/v1/assignments/{assignment_id}/submissions",
        headers=AUTH,
        json={"confirm": True, "expected_content_digest": "0" * 64},
    )
    assert stale_digest.status_code == 409
    assert stale_digest.json()["error"]["code"] == "content_digest_stale"

    # Stale execution consent is rejected on REST.
    stale_scope = dict(current_rest["consent"])
    stale_scope["checks_digest"] = "0" * 64
    stale_check = rest.post(
        f"/api/v1/assignments/{assignment_id}/checks",
        headers=AUTH,
        json={"confirm": True, "expected_consent": stale_scope},
    )
    assert stale_check.status_code == 409
    assert stale_check.json()["error"]["code"] == "consent_stale"

    # Confirmed REST submission advances state visible to MCP and CLI.
    rest_submit = rest.post(
        f"/api/v1/assignments/{assignment_id}/submissions",
        headers=AUTH,
        json={"confirm": True, "expected_content_digest": content_digest},
    )
    assert rest_submit.status_code == 200
    second_sub_id = rest_submit.json()["submission"]["submission_id"]

    async def check_mcp(client: Client) -> Any:
        return await client.call_tool("hsf_get_current_assignment", {})

    mcp_after = _mcp_call(_runtime(), check_mcp).structured_content
    assert mcp_after["active_submission_id"] == second_sub_id
    assert mcp_after["submission_count"] == 2

    cli_status = runner.invoke(cli_app, ["path", "status", "--json"])
    assert cli_status.exit_code == 0
    cli_payload = json.loads(cli_status.stdout)
    assert cli_payload["active_assignment"] == assignment_id

    # Decision against a non-active (resolved) assignment is rejected.
    first_assignment_id = _runtime().progression_service().history()[0].id
    non_active = rest.post(
        f"/api/v1/assignments/{first_assignment_id}/decisions",
        headers=AUTH,
        json={"action": "continue"},
    )
    assert non_active.status_code == 409
    assert non_active.json()["error"]["code"] == "assignment_not_active"
