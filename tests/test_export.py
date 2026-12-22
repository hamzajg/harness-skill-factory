"""Tests for ``hsf export`` and ``hsf site``."""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any

import pytest
from typer.testing import CliRunner

from hsf import resources
from hsf.cli.app import app
from hsf.cli.console import EXIT_CONSENT_REQUIRED, EXIT_STATE_ERROR
from hsf.config.settings import load_settings

runner = CliRunner()

SKILL_ID = "computer-science/fundamentals"
SOLUTION = (
    "def linear_search(values: list[int], target: int) -> int:\n"
    "    for index, value in enumerate(values):\n"
    "        if value == target:\n"
    "            return index\n"
    "    return -1\n"
)


@pytest.fixture(autouse=True)
def _isolate(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("HSF_HOME", str(tmp_path / "home"))
    monkeypatch.setenv("HSF_CONTENT_ROOT", str(resources.content_root()))


def _ok(args: list[str]) -> Any:
    result = runner.invoke(app, args)
    assert result.exit_code == 0, f"command {' '.join(args)} failed:\n{result.output}"
    return result


def _prepare_submission() -> str:
    """Create one passed, submitted, and reviewed attempt; return its submission id."""
    _ok(["path", "use", SKILL_ID])
    _ok(["challenge", "next"])
    _ok(["continue"])
    _ok(["continue"])
    _ok(["challenge", "next"])
    page = _ok(["open", "--print"]).stdout.split("Open this page in your browser: ", 1)[1].strip()
    workspace = Path(page).parent
    (workspace / "starter" / "solution.py").write_text(SOLUTION + "\n# <script>alert(1)</script>\n", encoding="utf-8")
    (workspace / "explanation.md").write_text("Linear scan, O(n) time, O(1) space.\n", encoding="utf-8")
    _ok(["test", "--yes"])
    submission = json.loads(_ok(["submit", "--json"]).stdout)
    _ok(["review"])
    return str(submission["id"])


def test_export_writes_readable_metadata_and_captured_files(tmp_path: Path) -> None:
    submission_id = _prepare_submission()
    out = tmp_path / "bundle"

    result = _ok(["export", "--out", str(out), "--json"])

    summary = json.loads(result.stdout)
    assert summary["assignments"] == 3
    assert summary["submissions"] == 1
    assert summary["assessments"] == 1
    assert summary["files"] >= 2
    payload = json.loads((out / "progress.json").read_text(encoding="utf-8"))
    assert payload["schema_version"] == "1.1.0"
    exported = [item for item in payload["assignments"] if item["submissions"]]
    assert len(exported) == 1
    challenge = exported[0]["challenge"]
    assert challenge["id"] == "cs-fnd-002"
    assert "Implement Linear Search" in challenge["problem"]
    assert any("Preserve the function signature" in item for item in challenge["constraints"])
    assert challenge["deliverables"][0]["path"] == "starter/solution.py"
    entry = exported[0]["submissions"][0]
    assert entry["submission"]["id"] == submission_id
    assert entry["evidence"][0]["status"] == "passed"
    assert entry["assessments"][0]["challenge_id"] == "cs-fnd-002"
    assert "starter/solution.py" in entry["exported_files"]
    saved = out / "submissions" / submission_id / "files" / "starter" / "solution.py"
    assert "<script>alert(1)</script>" in saved.read_text(encoding="utf-8")


def test_export_refuses_a_non_empty_output_directory(tmp_path: Path) -> None:
    _prepare_submission()
    out = tmp_path / "bundle"
    out.mkdir()
    (out / "notes.txt").write_text("keep me", encoding="utf-8")

    result = runner.invoke(app, ["export", "--out", str(out)])

    assert result.exit_code == EXIT_STATE_ERROR
    assert (out / "notes.txt").read_text(encoding="utf-8") == "keep me"


def test_export_survives_missing_captured_artifact(tmp_path: Path) -> None:
    submission_id = _prepare_submission()
    artifacts = load_settings().artifacts_root / "submissions" / submission_id
    shutil.rmtree(artifacts)
    out = tmp_path / "bundle"

    _ok(["export", "--out", str(out)])

    payload = json.loads((out / "progress.json").read_text(encoding="utf-8"))
    exported = next(item for item in payload["assignments"] if item["submissions"])["submissions"][0]
    assert exported["exported_files"] == []
    assert not (out / "submissions" / submission_id).exists()


def test_site_requires_confirmation_and_writes_nothing_without_it(tmp_path: Path) -> None:
    _prepare_submission()
    out = tmp_path / "site"

    result = runner.invoke(app, ["site", "--out", str(out)])

    assert result.exit_code == EXIT_CONSENT_REQUIRED
    assert "confirmation" in result.output.lower()
    assert not out.exists()


def test_site_escapes_content_and_shows_feedback(tmp_path: Path) -> None:
    submission_id = _prepare_submission()
    out = tmp_path / "site"

    result = _ok(["site", "--out", str(out), "--yes", "--json"])

    summary = json.loads(result.stdout)
    assert summary["pages"] == 4
    index = (out / "index.html").read_text(encoding="utf-8")
    assert "cs-fnd-002" in index and "cs-fnd-001" in index
    pages = list((out / "assignments").glob("*.html"))
    entry_page = next(path for path in pages if submission_id in path.read_text(encoding="utf-8"))
    html = entry_page.read_text(encoding="utf-8")
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in html
    assert "<script>alert(1)</script>" not in html
    assert "Check evidence" in html
    assert "Findings" in html
    assert "Assessment" in html
    assert "Problem statement" in html
    assert "Required behaviour" in html
    assert "Work progress" in html
    assert "Attempt 1" in html
    assert "Latest verdict" in html


def test_export_redacts_home_directory_in_workspace_path(monkeypatch: pytest.MonkeyPatch) -> None:
    from pathlib import Path as RealPath

    from hsf.cli.export import _redact_home

    home = RealPath("/home/learner")
    monkeypatch.setattr(RealPath, "home", classmethod(lambda cls: home))

    assert _redact_home("/home/learner/hsf-progress/workspaces/a") == "~/hsf-progress/workspaces/a"
    assert _redact_home("/home/learner") == "~"
    assert _redact_home("/other/path") == "/other/path"


def test_site_refuses_a_non_empty_output_directory_without_writing(tmp_path: Path) -> None:
    _prepare_submission()
    out = tmp_path / "site"
    out.mkdir()
    (out / "index.html").write_text("old", encoding="utf-8")

    result = runner.invoke(app, ["site", "--out", str(out), "--yes"])

    assert result.exit_code == EXIT_STATE_ERROR
    assert (out / "index.html").read_text(encoding="utf-8") == "old"
