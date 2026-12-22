"""End-to-end learner journey against a temporary HSF home (M7).

This drives the CLI only, with AI disabled and network access blocked, through:
init, discovery, path selection, assignment creation, HTML page rendering,
working in the workspace, deterministic checks, submission capture, review,
revision, re-submission, report, history, and continuation.
"""

from __future__ import annotations

import json
import urllib.request
from pathlib import Path
from typing import Any

import pytest
from typer.testing import CliRunner

from hsf import resources
from hsf.cli.app import app
from hsf.cli.console import EXIT_RUNTIME_UNAVAILABLE

runner = CliRunner()

SKILL_ID = "computer-science/fundamentals"
SECOND_SKILL_ID = "programming-languages/python-engineering"
CODE_READING_SKILL_ID = "programming-languages/code-reading"
SOLUTION = (
    "def linear_search(values: list[int], target: int) -> int:\n"
    "    for index, value in enumerate(values):\n"
    "        if value == target:\n"
    "            return index\n"
    "    return -1\n"
)


@pytest.fixture(autouse=True)
def _isolate_journey(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("HSF_HOME", str(tmp_path / "home"))
    monkeypatch.setenv("HSF_CONTENT_ROOT", str(resources.content_root()))
    for name in ("HSF_AI_PROVIDER", "HSF_AI_MODEL", "HSF_AI_API_KEY", "HSF_AI_BASE_URL"):
        monkeypatch.delenv(name, raising=False)

    def _forbidden(*args: object, **kwargs: object) -> Any:
        raise AssertionError("the deterministic journey must not access the network")

    monkeypatch.setattr(urllib.request, "urlopen", _forbidden)


def _ok(args: list[str]) -> Any:
    result = runner.invoke(app, args)
    assert result.exit_code == 0, f"command {' '.join(args)} failed:\n{result.output}"
    return result


def _json(args: list[str]) -> Any:
    return json.loads(_ok([*args, "--json"]).stdout)


def test_full_deterministic_learner_journey(tmp_path: Path) -> None:
    _ok(["init"])
    assert (tmp_path / "home" / "hsf.db").is_file()

    skills = _json(["skills", "list"])
    assert {skill["id"] for skill in skills} == {
        SKILL_ID,
        SECOND_SKILL_ID,
        CODE_READING_SKILL_ID,
    }
    code_reading = _json(["skills", "show", CODE_READING_SKILL_ID])
    assert [challenge["id"] for challenge in code_reading["challenges"]] == [
        "read-code-001",
        "read-code-002",
        "read-code-003",
        "read-code-004",
        "read-code-005",
        "read-code-006",
        "read-code-007",
    ]
    shown = _json(["skills", "show", SECOND_SKILL_ID])
    assert [challenge["id"] for challenge in shown["challenges"]] == [
        "py-eng-005",
        "py-eng-001",
        "py-eng-002",
        "py-eng-003",
        "py-eng-004",
        "py-eng-006",
    ]

    _ok(["path", "use", SKILL_ID])
    status = _json(["path", "status"])
    assert status["skill"] == SKILL_ID
    assert status["active_assignment"] is None

    first = _json(["challenge", "next"])
    assert first["challenge"]["id"] == "cs-fnd-007"
    first_assignment = first["assignment"]["id"]
    opened = _ok(["open", "--print"]).stdout
    page = Path(opened.split("Open this page in your browser: ", 1)[1].strip())
    assert page.name == "challenge.html"
    assert page.is_file()
    assert "Foundations Bridge: Count Loop Work" in page.read_text(encoding="utf-8")
    assert "Foundations Bridge: Count Loop Work" in _ok(["challenge", "show"]).stdout

    manual_run = _json(["test", "--yes"])
    assert manual_run["ran"] is False

    _ok(["continue", "--reason", "counted the loop work"])
    second = _json(["challenge", "next"])
    assert second["challenge"]["id"] == "cs-fnd-001"
    assert "Complexity Detective" in _ok(["challenge", "show"]).stdout
    assert _json(["test", "--yes"])["ran"] is False

    _ok(["continue", "--reason", "ready for implementation"])
    third = _json(["challenge", "next"])
    assert third["challenge"]["id"] == "cs-fnd-002"
    workspace = Path(third["assignment"]["workspace"])
    _ok(["open", "--print"])
    assert (workspace / "starter" / "solution.py").is_file()
    assert (workspace / "tests" / "test_solution.py").is_file()

    (workspace / "starter" / "solution.py").write_text(SOLUTION, encoding="utf-8")
    (workspace / "explanation.md").write_text(
        "The left-to-right scan returns the first matching index. Time is O(n) worst case; space is O(1).\n",
        encoding="utf-8",
    )

    checks = _json(["test", "--yes"])
    assert checks["ran"] is True
    assert checks["checks"][0]["status"] == "passed"
    assert checks["checks"][0]["authoritative"] is True

    first_submission = _json(["submit"])
    assert first_submission["attempt_number"] == 1
    assert first_submission["challenge_id"] == "cs-fnd-002"
    assert any(item["path"] == "starter/solution.py" for item in first_submission["files"])
    assert len(first_submission["check_evidence_ids"]) == 1

    first_review = _json(["review"])
    assert first_review["submission_id"] == first_submission["id"]
    first_assessment_id = first_review["id"]
    report = _json(["report", first_assessment_id])
    assert report["id"] == first_assessment_id

    # Revise the workspace, run checks again, and submit a second immutable attempt.
    (workspace / "starter" / "solution.py").write_text(
        SOLUTION + "\n# revised: returns the first match\n", encoding="utf-8"
    )
    (workspace / "explanation.md").write_text(
        "Returns the first matching index; O(n) time, O(1) auxiliary space; input is not mutated.\n",
        encoding="utf-8",
    )
    assert _json(["test", "--yes"])["checks"][0]["status"] == "passed"
    second_submission = _json(["submit"])
    assert second_submission["attempt_number"] == 2
    assert second_submission["id"] != first_submission["id"]

    second_review = _json(["review"])
    assert second_review["id"] != first_assessment_id
    assert second_review["submission_id"] == second_submission["id"]
    latest_report = _json(["report"])
    assert latest_report["id"] == second_review["id"]

    history = _json(["history"])
    assert [entry["challenge_id"] for entry in history] == ["cs-fnd-007", "cs-fnd-001", "cs-fnd-002"]
    assert history[0]["id"] == first_assignment
    assert history[0]["decisions"][0]["action"] == "continue"

    storage = _json(["storage", "verify"])
    assert [item["state"] for item in storage["submissions"]] == ["verified", "verified"]
    assert storage["missing"] == []
    assert storage["orphaned_artifacts"] == []

    _ok(["continue", "--reason", "implementation submitted"])
    fourth = _json(["challenge", "next"])
    assert fourth["challenge"]["id"] == "cs-fnd-004"
    assert len(_json(["history"])) == 4

    # AI stays optional: no provider is configured, so the local journey is complete
    # without any model call.
    mentor = runner.invoke(app, ["mentor", "--question", "explain Big O", "--yes"])
    assert mentor.exit_code == EXIT_RUNTIME_UNAVAILABLE
    assert "unavailable" in mentor.output.lower() or "provider" in mentor.output.lower()
