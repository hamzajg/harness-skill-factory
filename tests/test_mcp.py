"""Integration tests for the M4.4 MCP delivery adapter.

These exercise the MCP server end to end through the in-memory MCP client and
the real local STDIO transport, against an isolated HSF runtime. They cover the
M4.4 acceptance criteria: the tool/resource/prompt surface, input validation and
delegation to application use cases, read-only tools that never mutate progress,
M4.1/M4.2 integrity and consent (including the explicit ``confirm`` gate and
stale-scope rejection), structured and bounded outputs that leak no machine
details, and a protocol stdout that logs never corrupt.

The ``mcp`` SDK is an optional dependency (the ``hsf[mcp]`` extra). When it is
absent these tests skip rather than fail; the architectural guarantees that must
hold without the SDK live in :mod:`tests.test_architecture`.
"""

from __future__ import annotations

import asyncio
import contextlib
import io
import json
import os
import sys
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

import pytest

pytest.importorskip("mcp", reason="the MCP SDK is an optional extra (hsf[mcp])")

from mcp import Client, ClientSession
from mcp.client.stdio import StdioServerParameters, stdio_client
from mcp.shared.exceptions import MCPError
from mcp.types import ReadResourceResult, TextContent, TextResourceContents
from typer.testing import CliRunner

from hsf import resources
from hsf.cli.app import app
from hsf.config.settings import load_settings
from hsf.domain.assessment import Assessment, AssessmentEvaluator
from hsf.mcp.contracts import ConsentScope
from hsf.mcp.server import _OUTPUT_LIMIT, _assessment_detail, build_server
from hsf.runtime import Runtime
from tests import support

SKILL_ID = support.REAL_SKILL_ID
FIRST = support.REAL_FIRST_CHALLENGE
RUNNER = support.REAL_RUNNER_CHALLENGE
FOURTH = support.REAL_FOURTH_CHALLENGE

#: The tools the adapter ships. M6 adds the host-managed assessment flow
#: (``hsf_request_assessment_consent`` supply the disclosure and scope,
#: ``hsf_get_assessment_package`` supply the exact artifacts, then
#: ``hsf_record_assessment`` validate and record a structured draft). This set is
#: asserted exactly so a generic tool can never slip in.
EXPECTED_TOOLS = {
    "hsf_list_skills",
    "hsf_select_path",
    "hsf_start_challenge",
    "hsf_get_current_assignment",
    "hsf_get_challenge",
    "hsf_run_checks",
    "hsf_submit",
    "hsf_get_assessment_context",
    "hsf_get_assessment",
    "hsf_request_assessment_consent",
    "hsf_get_assessment_package",
    "hsf_record_assessment",
    "hsf_continue",
}

CORRECT_SOLUTION = (
    "def linear_search(values: list[int], target: int) -> int:\n"
    "    for index, value in enumerate(values):\n"
    "        if value == target:\n"
    "            return index\n"
    "    return -1\n"
)

runner = CliRunner()


@pytest.fixture(autouse=True)
def _isolate_settings(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("HSF_HOME", str(tmp_path / "home"))
    monkeypatch.setenv("HSF_CONTENT_ROOT", str(resources.content_root()))


# -- Helpers ---------------------------------------------------------------


def _runtime() -> Runtime:
    """Build the shared composition root from the isolated environment."""
    return Runtime(load_settings())


def _session(runtime: Runtime, script: Callable[[Client], Awaitable[Any]]) -> Any:
    """Run ``script`` against an in-memory client bound to ``runtime``."""
    server = build_server(runtime)

    async def go() -> Any:
        async with Client(server) as client:
            return await script(client)

    return asyncio.run(go())


def _activate_runner_challenge() -> None:
    """Select the skill and advance past the manual challenges to the runner challenge."""
    assert runner.invoke(app, ["path", "use", SKILL_ID]).exit_code == 0
    assert runner.invoke(app, ["challenge", "next"]).exit_code == 0
    assert runner.invoke(app, ["continue"]).exit_code == 0
    assert runner.invoke(app, ["continue"]).exit_code == 0


def _activate_first_challenge() -> None:
    """Select the skill and pin cs-fnd-007, which declares no automated checks."""
    assert runner.invoke(app, ["path", "use", SKILL_ID]).exit_code == 0
    assert runner.invoke(app, ["challenge", "next"]).exit_code == 0


def _provisioned_workspace() -> Path:
    opened = runner.invoke(app, ["open", "--print"])
    assert opened.exit_code == 0
    page = Path(opened.stdout.split("Open this page in your browser: ", 1)[1].strip())
    return page.parent


def _capture_submission() -> None:
    """Activate the runner challenge, write a solution, and capture an immutable submission."""
    _activate_runner_challenge()
    workspace = _provisioned_workspace()
    (workspace / "starter" / "solution.py").write_text(CORRECT_SOLUTION, encoding="utf-8")
    assert runner.invoke(app, ["submit"]).exit_code == 0


def _resource_text(result: ReadResourceResult) -> str:
    """Return a text resource's body, asserting it is not binary."""
    content = result.contents[0]
    assert isinstance(content, TextResourceContents)
    return content.text


def _block_text(block: Any) -> str:
    """Return a content block's text, or its JSON form when it is not text."""
    return block.text if isinstance(block, TextContent) else json.dumps(block.model_dump())


# -- Tool surface (acceptance 2, 3) ----------------------------------------


def test_server_exposes_exactly_the_intended_tools() -> None:
    async def script(client: Client) -> set[str]:
        result = await client.list_tools()
        return {tool.name for tool in result.tools}

    names = _session(_runtime(), script)

    assert names == EXPECTED_TOOLS
    # No generic shell, filesystem, SQL, or process tool is exposed.
    assert not any(token in name for name in names for token in ("shell", "exec", "file", "sql", "process"))


def test_every_tool_declares_a_narrow_input_schema() -> None:
    async def script(client: Client) -> dict[str, Any]:
        result = await client.list_tools()
        return {tool.name: tool.input_schema for tool in result.tools}

    schemas = _session(_runtime(), script)

    for name, schema in schemas.items():
        assert schema["type"] == "object", name
        # No tool accepts a free-form argument bag or an arbitrary path.
        for prop in schema.get("properties", {}).values():
            assert prop.get("type") != "object", name


def test_the_adapter_module_contains_no_direct_persistence_or_delivery_imports() -> None:
    import hsf.mcp.server as module

    source = Path(module.__file__).read_text(encoding="utf-8")

    # Acceptance 3: handlers delegate to runtime services; they never touch SQL
    # or the concrete persistence/delivery packages directly.
    assert "sqlite3" not in source
    assert "hsf.persistence" not in source
    assert "import typer" not in source


# -- Read-only catalogue tools ---------------------------------------------


def test_list_skills_returns_structured_summaries() -> None:
    async def script(client: Client) -> Any:
        return await client.call_tool("hsf_list_skills", {})

    result = _session(_runtime(), script)

    assert result.is_error is False
    assert [block.type for block in result.content] == ["text"]
    structured = result.structured_content
    assert structured is not None
    assert structured["total"] == 3
    item = structured["items"][0]
    assert item["id"] == SKILL_ID
    assert item["challenge_count"] == 8
    # The structured payload and the text block agree.
    assert json.loads(result.content[0].text) == structured


def test_get_challenge_defaults_to_the_active_challenge() -> None:
    _activate_runner_challenge()

    async def script(client: Client) -> Any:
        return await client.call_tool("hsf_get_challenge", {})

    result = _session(_runtime(), script)

    assert result.is_error is False
    info = result.structured_content
    assert info is not None
    assert info["id"] == RUNNER
    assert info["has_checks"] is True
    assert info["adapter"] == "python-pytest"
    assert info["checks_source"] == "canonical"


def test_get_challenge_accepts_an_explicit_id() -> None:
    async def script(client: Client) -> Any:
        return await client.call_tool("hsf_get_challenge", {"challenge_id": FIRST})

    result = _session(_runtime(), script)

    assert result.is_error is False
    info = result.structured_content
    assert info is not None
    assert info["id"] == FIRST
    assert info["has_checks"] is False


def test_unknown_challenge_is_an_actionable_error() -> None:
    async def script(client: Client) -> Any:
        return await client.call_tool("hsf_get_challenge", {"challenge_id": "does-not-exist"})

    result = _session(_runtime(), script)

    assert result.is_error is True
    assert "does-not-exist" in result.content[0].text


# -- Active assignment tools ------------------------------------------------


def test_get_current_assignment_without_a_path_is_an_actionable_error() -> None:
    async def script(client: Client) -> Any:
        return await client.call_tool("hsf_get_current_assignment", {})

    result = _session(_runtime(), script)

    assert result.is_error is True
    assert "path use" in result.content[0].text


def test_get_current_assignment_reports_status_and_consent_scope() -> None:
    _activate_runner_challenge()

    async def script(client: Client) -> Any:
        return await client.call_tool("hsf_get_current_assignment", {})

    result = _session(_runtime(), script)

    assert result.is_error is False
    status = result.structured_content
    assert status is not None
    assert status["challenge_id"] == RUNNER
    assert status["status"] == "created"
    consent = status["consent"]
    assert consent["challenge_id"] == RUNNER
    assert consent["adapter"] == "python-pytest"
    assert consent["checks_source"] == "canonical"
    assert consent["checks_digest"]


# -- Learner bootstrap (Prompt 04, acceptance 1, 2, 3) ----------------------


def test_select_path_records_the_choice_without_creating_an_assignment() -> None:
    async def script(client: Client) -> Any:
        return await client.call_tool("hsf_select_path", {"skill_id": SKILL_ID})

    result = _session(_runtime(), script)

    assert result.is_error is False
    selection = result.structured_content
    assert selection is not None
    assert selection["skill_id"] == SKILL_ID
    assert selection["challenge_count"] == 8
    # Selecting a path is not a progression decision: no assignment exists yet.
    assert _runtime().progression_service().history() == ()


def test_select_path_is_idempotent() -> None:
    async def script(client: Client) -> tuple[Any, Any]:
        first = await client.call_tool("hsf_select_path", {"skill_id": SKILL_ID})
        second = await client.call_tool("hsf_select_path", {"skill_id": SKILL_ID})
        return first, second

    first, second = _session(_runtime(), script)

    assert first.structured_content == second.structured_content


def test_start_challenge_bootstraps_without_any_cli_command() -> None:
    """A learner reaches an active assignment using only MCP tools (acceptance 1)."""

    async def script(client: Client) -> Any:
        skills = await client.call_tool("hsf_list_skills", {})
        assert skills.structured_content["total"] == 3
        await client.call_tool("hsf_select_path", {"skill_id": SKILL_ID})
        return await client.call_tool("hsf_start_challenge", {})

    result = _session(_runtime(), script)

    assert result.is_error is False
    started = result.structured_content
    assert started is not None
    assert started["created"] is True
    assert started["challenge_id"] == FIRST
    assert started["workspace_prepared"] is True
    # The response carries the assignment and the challenge instructions.
    assert started["challenge"]["id"] == FIRST
    assert started["challenge"]["objectives"]
    # ...but never an absolute workspace path.
    assert "workspace" not in started
    assert str(Path.home()) not in json.dumps(started)


def test_start_challenge_reuses_the_active_assignment_on_retry() -> None:
    """A retried start request reuses the open assignment instead of duplicating it (acceptance 3)."""
    runtime = _runtime()

    async def first(client: Client) -> Any:
        await client.call_tool("hsf_select_path", {"skill_id": SKILL_ID})
        return await client.call_tool("hsf_start_challenge", {})

    created = _session(runtime, first)

    async def second(client: Client) -> Any:
        return await client.call_tool("hsf_start_challenge", {})

    reused = _session(runtime, second)

    assert created.structured_content["created"] is True
    assert reused.structured_content["created"] is False
    assert reused.structured_content["assignment_id"] == created.structured_content["assignment_id"]
    # Exactly one assignment exists; the retry created no duplicate.
    assert len(runtime.progression_service().history()) == 1


def test_start_challenge_without_a_selected_path_is_actionable() -> None:
    async def script(client: Client) -> Any:
        return await client.call_tool("hsf_start_challenge", {})

    result = _session(_runtime(), script)

    assert result.is_error is True
    assert "path" in result.content[0].text.lower()


def test_start_challenge_rejects_an_unknown_practice_mode() -> None:
    async def script(client: Client) -> Any:
        await client.call_tool("hsf_select_path", {"skill_id": SKILL_ID})
        return await client.call_tool("hsf_start_challenge", {"practice_mode": "telepathy"})

    result = _session(_runtime(), script)

    assert result.is_error is True
    assert "practice mode" in result.content[0].text.lower()


def test_start_challenge_accepts_a_supported_practice_mode() -> None:
    async def script(client: Client) -> Any:
        await client.call_tool("hsf_select_path", {"skill_id": SKILL_ID})
        return await client.call_tool("hsf_start_challenge", {"practice_mode": "pure-craft"})

    result = _session(_runtime(), script)

    assert result.is_error is False
    assert result.structured_content["practice_mode"] == "pure-craft"


def test_cli_and_mcp_share_the_same_use_cases() -> None:
    """MCP bootstrap state is exactly what the CLI reads back (acceptance 2)."""

    async def script(client: Client) -> Any:
        await client.call_tool("hsf_select_path", {"skill_id": SKILL_ID})
        return await client.call_tool("hsf_start_challenge", {})

    started = _session(_runtime(), script)

    status = runner.invoke(app, ["path", "status", "--json"])
    assert status.exit_code == 0
    payload = json.loads(status.stdout)
    assert payload["skill"] == SKILL_ID
    assert payload["active_assignment"] == started.structured_content["assignment_id"]


# -- Read-only tools never mutate progress (acceptance 5) -------------------


def test_read_only_tools_do_not_mutate_progress() -> None:
    _activate_runner_challenge()
    runtime = _runtime()

    def snapshot() -> tuple[str, int, int]:
        service = runtime.practice_service()
        view = service.active()
        record = service.record()
        return view.assignment.status, len(record.submissions), len(record.evidence)

    before = snapshot()

    async def script(client: Client) -> None:
        await client.call_tool("hsf_list_skills", {})
        await client.call_tool("hsf_get_current_assignment", {})
        await client.call_tool("hsf_get_challenge", {})
        await client.call_tool("hsf_get_assessment_context", {})
        await client.read_resource("hsf://skill/computer-science/fundamentals")
        await client.read_resource("hsf://challenge/cs-fnd-002")
        await client.read_resource("hsf://rubric/cs-fnd-002")
        await client.read_resource("hsf://assignment/current")

    _session(runtime, script)

    assert snapshot() == before


# -- Check execution: consent and integrity (acceptance 4) ------------------


def test_run_checks_without_confirmation_reports_the_consent_scope() -> None:
    _activate_runner_challenge()
    _provisioned_workspace()

    async def script(client: Client) -> Any:
        return await client.call_tool("hsf_run_checks", {})

    result = _session(_runtime(), script)

    assert result.is_error is False
    outcome = result.structured_content
    assert outcome is not None
    assert outcome["ran"] is False
    assert outcome["consent_required"] is True
    assert outcome["consent"]["adapter"] == "python-pytest"


def test_run_checks_without_confirmation_does_not_record_evidence() -> None:
    _activate_runner_challenge()
    _provisioned_workspace()
    runtime = _runtime()

    async def script(client: Client) -> Any:
        return await client.call_tool("hsf_run_checks", {})

    _session(runtime, script)

    assert runtime.practice_service().record().evidence == ()


def test_run_checks_runs_the_declared_checks_when_confirmed() -> None:
    _activate_runner_challenge()
    workspace = _provisioned_workspace()
    (workspace / "starter" / "solution.py").write_text(CORRECT_SOLUTION, encoding="utf-8")

    async def script(client: Client) -> Any:
        return await client.call_tool("hsf_run_checks", {"confirm": True})

    result = _session(_runtime(), script)

    assert result.is_error is False
    outcome = result.structured_content
    assert outcome is not None
    assert outcome["ran"] is True
    assert outcome["consent_required"] is False
    check = outcome["checks"][0]
    assert check["status"] == "passed"
    assert check["authoritative"] is True
    assert check["checks_source"] == "canonical"


def test_run_checks_rejects_a_stale_consent_scope() -> None:
    _activate_runner_challenge()
    _provisioned_workspace()

    async def script(client: Client) -> Any:
        assignment = await client.call_tool("hsf_get_current_assignment", {})
        scope = dict(assignment.structured_content["consent"])
        scope["checks_digest"] = "stale-" + "0" * 60
        return await client.call_tool("hsf_run_checks", {"confirm": True, "expected_consent": scope})

    result = _session(_runtime(), script)

    assert result.is_error is True
    assert "consent scope" in result.content[0].text.lower()


def test_run_checks_accepts_a_matching_consent_scope() -> None:
    _activate_runner_challenge()
    workspace = _provisioned_workspace()
    (workspace / "starter" / "solution.py").write_text(CORRECT_SOLUTION, encoding="utf-8")

    async def script(client: Client) -> Any:
        assignment = await client.call_tool("hsf_get_current_assignment", {})
        scope = ConsentScope(**assignment.structured_content["consent"])
        return await client.call_tool("hsf_run_checks", {"confirm": True, "expected_consent": scope.model_dump()})

    result = _session(_runtime(), script)

    assert result.is_error is False
    assert result.structured_content["ran"] is True


def test_run_checks_on_a_manual_challenge_reports_no_checks() -> None:
    _activate_first_challenge()

    async def script(client: Client) -> Any:
        return await client.call_tool("hsf_run_checks", {"confirm": True})

    result = _session(_runtime(), script)

    assert result.is_error is False
    outcome = result.structured_content
    assert outcome is not None
    assert outcome["ran"] is False
    assert outcome["consent_required"] is False
    assert "no automated checks" in outcome["message"]


# -- Submission capture: consent and integrity (acceptance 4) ---------------


def test_submit_without_confirmation_does_not_capture() -> None:
    _activate_runner_challenge()
    _provisioned_workspace()
    runtime = _runtime()

    async def script(client: Client) -> Any:
        return await client.call_tool("hsf_submit", {})

    result = _session(runtime, script)

    assert result.is_error is False
    assert result.structured_content["captured"] is False
    assert result.structured_content["submission"] is None
    assert runtime.practice_service().record().submissions == ()


def test_submit_captures_an_immutable_snapshot_when_confirmed() -> None:
    _activate_runner_challenge()
    _provisioned_workspace()

    async def script(client: Client) -> Any:
        return await client.call_tool("hsf_submit", {"confirm": True})

    result = _session(_runtime(), script)

    assert result.is_error is False
    outcome = result.structured_content
    assert outcome is not None
    assert outcome["captured"] is True
    assert outcome["challenge_id"] == RUNNER
    assert outcome["submission"]["attempt_number"] == 1
    assert outcome["submission"]["recoverable"] is True


def test_submit_rejects_a_stale_content_digest() -> None:
    _activate_runner_challenge()
    _provisioned_workspace()

    async def script(client: Client) -> Any:
        return await client.call_tool("hsf_submit", {"confirm": True, "expected_content_digest": "b" * 64})

    result = _session(_runtime(), script)

    assert result.is_error is True
    assert "content digest" in result.content[0].text.lower()


def test_submit_appends_a_second_attempt_rather_than_overwriting() -> None:
    _activate_runner_challenge()
    _provisioned_workspace()

    async def script(client: Client) -> tuple[Any, Any]:
        first = await client.call_tool("hsf_submit", {"confirm": True})
        second = await client.call_tool("hsf_submit", {"confirm": True})
        return first, second

    first, second = _session(_runtime(), script)

    assert first.structured_content["submission"]["attempt_number"] == 1
    assert second.structured_content["submission"]["attempt_number"] == 2
    # M4.1: history is preserved, not overwritten.
    assert (
        second.structured_content["submission"]["submission_id"]
        != (first.structured_content["submission"]["submission_id"])
    )


# -- Assessment context: existing evidence only (acceptance 6) --------------


def test_get_assessment_context_reports_only_existing_evidence() -> None:
    _activate_runner_challenge()
    workspace = _provisioned_workspace()

    async def script(client: Client) -> Any:
        empty = await client.call_tool("hsf_get_assessment_context", {})
        assert empty.structured_content["evidence"] == []
        assert empty.structured_content["submissions"] == []
        assert empty.structured_content["assessments"] == []
        return empty

    empty = _session(_runtime(), script)
    assert "stored assessments" in empty.structured_content["note"].lower()

    (workspace / "starter" / "solution.py").write_text(CORRECT_SOLUTION, encoding="utf-8")
    assert runner.invoke(app, ["test", "--yes"]).exit_code == 0

    async def script2(client: Client) -> Any:
        return await client.call_tool("hsf_get_assessment_context", {})

    result = _session(_runtime(), script2)

    assert result.is_error is False
    context = result.structured_content
    assert context is not None
    assert context["challenge_id"] == RUNNER
    assert len(context["evidence"]) == 1
    assert context["evidence"][0]["status"] == "passed"
    assert context["evidence"][0]["authoritative"] is True
    # No assessment recorded yet, so the context carries evidence only.
    assert context["assessments"] == []
    assert "verdict" not in context
    assert "score" not in context


def test_recorded_assessment_is_readable_through_mcp() -> None:
    """The CLI records an assessment; MCP returns that same stored result (acceptance 9)."""
    _activate_runner_challenge()
    workspace = _provisioned_workspace()
    (workspace / "starter" / "solution.py").write_text(CORRECT_SOLUTION, encoding="utf-8")
    assert runner.invoke(app, ["test", "--yes"]).exit_code == 0
    assert runner.invoke(app, ["submit"]).exit_code == 0
    review = runner.invoke(app, ["review", "--json"])
    assert review.exit_code == 0
    recorded = json.loads(review.stdout)
    assessment_id = recorded["id"]

    async def script(client: Client) -> Any:
        return await client.call_tool("hsf_get_assessment", {"assessment_id": assessment_id})

    result = _session(_runtime(), script)

    assert result.is_error is False
    detail = result.structured_content
    assert detail is not None
    assert detail["assessment_id"] == assessment_id
    assert detail["submission_id"] == recorded["submission_id"]
    # MCP and the CLI agree on the same stored result.
    assert detail["status"] == recorded["status"]
    assert detail["verdict"] == recorded["verdict"]
    assert {item["criterion_id"] for item in detail["criteria"]} == {
        item["criterion_id"] for item in recorded["criteria"]
    }


def test_assessment_detail_surfaces_ai_evaluator_provenance() -> None:
    """An AI-produced assessment stays distinguishable from a deterministic one (F-04)."""
    assessment = Assessment(
        id="asm-provenance",
        submission_id="sub-1",
        assignment_id="asg-1",
        challenge_id=RUNNER,
        challenge_version="1.0.0",
        content_digest="content-digest",
        manifest_digest="manifest-digest",
        rubric_id="rubric",
        rubric_version="1.0.0",
        rubric_digest="rubric-digest",
        assessed_at="2026-01-01T00:00:00+00:00",
        status="complete",
        verdict="meets_expectations",
        evaluator=AssessmentEvaluator(
            deterministic_engine_version="engine-1",
            provider="host-agent",
            model="host-model",
            prompt_version="host/1",
        ),
        criteria=(),
        competencies=(),
        findings=(),
        limitations=(),
    )

    detail = _assessment_detail(assessment)

    assert detail.engine_version == "engine-1"
    assert detail.provider == "host-agent"
    assert detail.model == "host-model"
    assert detail.prompt_version == "host/1"


# -- Host-managed assessment consent (Prompt 03) ----------------------------


def test_request_assessment_consent_is_metadata_only() -> None:
    _capture_submission()

    async def script(client: Client) -> Any:
        return await client.call_tool("hsf_request_assessment_consent", {})

    result = _session(_runtime(), script)

    assert result.is_error is False
    payload = result.structured_content
    assert payload is not None
    disclosure = payload["disclosure"].lower()
    assert "remote" in disclosure
    assert "cannot" in disclosure
    scope = payload["consent"]
    assert scope["purpose"] == "host_managed_assessment"
    assert scope["submission_id"]
    assert scope["manifest_digest"]
    assert scope["rubric_version"]
    # No submission source is present in the metadata-only response.
    assert "linear_search" not in json.dumps(payload)


def test_assessment_package_without_confirmation_is_denied() -> None:
    _capture_submission()

    async def script(client: Client) -> Any:
        return await client.call_tool("hsf_get_assessment_package", {})

    result = _session(_runtime(), script)

    assert result.is_error is True
    message = result.content[0].text.lower()
    assert "consent" in message
    assert "hsf_request_assessment_consent" in message


def test_assessment_package_requires_the_echoed_scope() -> None:
    _capture_submission()

    async def script(client: Client) -> Any:
        return await client.call_tool("hsf_get_assessment_package", {"confirm": True})

    result = _session(_runtime(), script)

    assert result.is_error is True
    assert "consent scope" in result.content[0].text.lower()


def test_assessment_package_rejects_a_stale_scope() -> None:
    _capture_submission()

    async def script(client: Client) -> Any:
        request = await client.call_tool("hsf_request_assessment_consent", {})
        scope = dict(request.structured_content["consent"])
        scope["manifest_digest"] = "0" * 64
        return await client.call_tool("hsf_get_assessment_package", {"confirm": True, "expected_consent": scope})

    result = _session(_runtime(), script)

    assert result.is_error is True
    assert "consent scope" in result.content[0].text.lower()


def test_a_new_submission_invalidates_prior_consent() -> None:
    _capture_submission()

    async def script(client: Client) -> Any:
        request = await client.call_tool("hsf_request_assessment_consent", {})
        scope = request.structured_content["consent"]
        # A later capture becomes the active submission, so the earlier scope is stale.
        assert runner.invoke(app, ["submit"]).exit_code == 0
        return await client.call_tool("hsf_get_assessment_package", {"confirm": True, "expected_consent": scope})

    result = _session(_runtime(), script)

    assert result.is_error is True


def test_assessment_package_is_released_with_matching_consent(tmp_path: Path) -> None:
    _capture_submission()

    async def script(client: Client) -> Any:
        request = await client.call_tool("hsf_request_assessment_consent", {})
        scope = request.structured_content["consent"]
        return await client.call_tool("hsf_get_assessment_package", {"confirm": True, "expected_consent": scope})

    result = _session(_runtime(), script)

    assert result.is_error is False
    package = result.structured_content
    assert package is not None
    assert package["submission_id"]
    assert package["rubric_digest"]
    assert any(item["path"].endswith("solution.py") for item in package["files"])
    # The released package still leaks no absolute path or secret.
    blob = json.dumps(package)
    assert str(tmp_path) not in blob
    assert str(Path.home()) not in blob


def test_assessment_package_translates_artifact_integrity_error() -> None:
    _capture_submission()
    runtime = _runtime()
    stored = runtime.practice_service().record().submissions[0]
    assert stored.artifact_reference is not None
    artifact_file = runtime.settings.artifacts_root / stored.artifact_reference / "files" / "starter" / "solution.py"
    artifact_file.write_text("tampered\n", encoding="utf-8")

    async def script(client: Client) -> Any:
        request = await client.call_tool("hsf_request_assessment_consent", {})
        scope = request.structured_content["consent"]
        return await client.call_tool("hsf_get_assessment_package", {"confirm": True, "expected_consent": scope})

    result = _session(runtime, script)

    assert result.is_error is True
    message = result.content[0].text.lower()
    assert "does not match" in message
    assert "tampered" not in message


def test_submit_before_workspace_prepared_returns_bounded_error(tmp_path: Path) -> None:
    runtime = _runtime()

    async def script(client: Client) -> Any:
        await client.call_tool("hsf_select_path", {"skill_id": SKILL_ID})
        await client.call_tool("hsf_start_challenge", {})
        await client.call_tool("hsf_continue", {})
        return await client.call_tool("hsf_submit", {"confirm": True})

    result = _session(runtime, script)

    assert result.is_error is True
    message = result.content[0].text
    assert "hsf_start_challenge" in message
    assert str(tmp_path) not in message
    assert str(Path.home()) not in message


# -- Continuation -----------------------------------------------------------


def test_continue_resolves_the_next_challenge() -> None:
    _activate_runner_challenge()

    async def script(client: Client) -> Any:
        return await client.call_tool("hsf_continue", {"reason": "ready for the next one"})

    result = _session(_runtime(), script)

    assert result.is_error is False
    outcome = result.structured_content
    assert outcome is not None
    assert outcome["action"] == "continue"
    assert outcome["next_challenge_id"] == FOURTH
    assert outcome["path_complete"] is False


# -- Resources and prompts --------------------------------------------------


def test_resources_are_readable_and_structured() -> None:
    _activate_runner_challenge()

    async def script(client: Client) -> dict[str, str]:
        skill = await client.read_resource(f"hsf://skill/{SKILL_ID}")
        challenge = await client.read_resource(f"hsf://challenge/{RUNNER}")
        rubric = await client.read_resource(f"hsf://rubric/{RUNNER}")
        assignment = await client.read_resource("hsf://assignment/current")
        return {
            "skill": _resource_text(skill),
            "challenge": _resource_text(challenge),
            "rubric": _resource_text(rubric),
            "assignment": _resource_text(assignment),
        }

    contents = _session(_runtime(), script)

    assert json.loads(contents["skill"])["id"] == SKILL_ID
    assert json.loads(contents["challenge"])["id"] == RUNNER
    assert contents["rubric"].strip()
    assert json.loads(contents["assignment"])["challenge_id"] == RUNNER


def _leaf_errors(error: BaseException) -> list[BaseException]:
    """Flatten a (possibly nested) exception group into its leaf exceptions."""
    if isinstance(error, BaseExceptionGroup):
        return [leaf for nested in error.exceptions for leaf in _leaf_errors(nested)]
    return [error]


def test_assignment_resource_without_a_path_is_an_actionable_error() -> None:
    async def script(client: Client) -> None:
        await client.read_resource("hsf://assignment/current")

    # A resource failure may surface bare or wrapped in the client's task group.
    with pytest.raises((MCPError, BaseExceptionGroup)) as excinfo:
        _session(_runtime(), script)

    messages = " | ".join(str(leaf) for leaf in _leaf_errors(excinfo.value))
    assert "No skill path is selected" in messages


def test_rubric_resource_is_bounded(tmp_path: Path) -> None:
    root = support.write_demo_catalogue(tmp_path / "content")
    rubric = root / "skills" / "demo" / "skill" / "challenges" / support.DEMO_CHALLENGE_ID / "rubric.yaml"
    rubric.write_text(
        "version: 1.0.0\n"
        "scale:\n"
        "  min: 0\n"
        "  max: 4\n"
        "criteria:\n"
        "  - id: criterion-one\n"
        "    title: Criterion one\n"
        "    competency_id: comp\n"
        "    weight: 1.0\n"
        f"    expectation: {'x' * (_OUTPUT_LIMIT + 500)}\n",
        encoding="utf-8",
    )
    runtime = Runtime(load_settings({"HSF_HOME": str(tmp_path / "home"), "HSF_CONTENT_ROOT": str(root)}))

    async def script(client: Client) -> str:
        result = await client.read_resource(f"hsf://rubric/{support.DEMO_CHALLENGE_ID}")
        return _resource_text(result)

    text = _session(runtime, script)

    assert len(text) == _OUTPUT_LIMIT


def test_practice_briefing_prompt_describes_the_boundary() -> None:
    _activate_runner_challenge()

    async def script(client: Client) -> str:
        prompt = await client.get_prompt("hsf-practice-briefing")
        return _block_text(prompt.messages[0].content)

    text = _session(_runtime(), script)

    assert "not an enforced sandbox" in text
    assert "MCP cannot disable" in text
    assert RUNNER in text


# -- Output hygiene (acceptance 6) ------------------------------------------


def test_outputs_never_leak_paths_or_secrets(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("HSF_MCP_TEST_SECRET", "s3cr3t-value-do-not-leak")
    _activate_runner_challenge()
    workspace = _provisioned_workspace()
    (workspace / "starter" / "solution.py").write_text(CORRECT_SOLUTION, encoding="utf-8")

    async def script(client: Client) -> str:
        payloads: list[str] = []
        for name, arguments in (
            ("hsf_list_skills", {}),
            ("hsf_get_current_assignment", {}),
            ("hsf_get_challenge", {}),
            ("hsf_run_checks", {"confirm": True}),
            ("hsf_submit", {"confirm": True}),
            ("hsf_get_assessment_context", {}),
        ):
            result = await client.call_tool(name, arguments)
            payloads.append(json.dumps(result.structured_content))
            payloads.append("".join(_block_text(block) for block in result.content))
        return "\n".join(payloads)

    blob = _session(_runtime(), script)

    assert "s3cr3t-value-do-not-leak" not in blob
    assert str(tmp_path) not in blob
    assert str(Path.home()) not in blob


# -- STDIO transport (acceptance 1, 7) --------------------------------------


def _stdio_environment(tmp_path: Path) -> dict[str, str]:
    environment = dict(os.environ)
    environment["HSF_HOME"] = str(tmp_path / "home")
    environment["HSF_CONTENT_ROOT"] = str(resources.content_root())
    return environment


def test_stdio_transport_keeps_protocol_stdout_clean(tmp_path: Path) -> None:
    """A real subprocess round trip proves logs never corrupt protocol stdout.

    The server is spawned as ``python -m hsf mcp serve``; if any log line were
    written to stdout the JSON-RPC framing would break and the handshake would
    fail. Diagnostics must instead appear on stderr, which ``errlog`` captures.
    """

    async def run(errlog: io.TextIOWrapper) -> list[str]:
        params = StdioServerParameters(
            command=sys.executable,
            args=["-m", "hsf", "mcp", "serve"],
            env=_stdio_environment(tmp_path),
        )
        async with stdio_client(params, errlog=errlog) as (read, write), ClientSession(read, write) as session:
            await session.initialize()
            tools = await session.list_tools()
            # A fresh home has no active assignment, so this fails and the
            # server logs the failure to stderr.
            with contextlib.suppress(Exception):
                await session.call_tool("hsf_get_current_assignment", {})
            # Give the stderr reader a moment to drain before shutdown.
            await asyncio.sleep(0.2)
        return [tool.name for tool in tools.tools]

    errlog_path = tmp_path / "stderr.log"
    with errlog_path.open("w", encoding="utf-8") as errlog:
        names = asyncio.run(run(errlog))
    diagnostics = errlog_path.read_text(encoding="utf-8")

    assert set(names) == EXPECTED_TOOLS
    assert "hsf_get_current_assignment" in diagnostics
    assert "No skill path is selected" in diagnostics
