"""Tests for declared project environments and the Java/Maven JUnit adapter (ADR-008).

The Maven executable is replaced by a small script so the adapter's phases,
offline flag, test selection, and toolchain checks run deterministically without
requiring Maven on the test machine.
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest
import yaml

from hsf import resources
from hsf.artifacts.snapshot import scan_workspace
from hsf.catalogue.errors import ContentValidationError
from hsf.catalogue.repository import ContentCatalogue
from hsf.domain.assignment import Assignment
from hsf.domain.models import Environment
from hsf.runner.adapters import JavaMavenJunitAdapter, default_registry
from hsf.runner.errors import AdapterNotFoundError, ConsentRequiredError, RunnerError
from hsf.runner.service import EvaluationService
from tests import support

pytestmark = pytest.mark.skipif(os.name != "posix", reason="fake Maven executable is a POSIX shell script")

JAVA_CHECK = "src/test/java/AppTest.java"


def _maven_script(tmp_path: Path, run_body: str = "exit 0\n", *, java_version: str = "17.0.2") -> Path:
    """Write a fake ``mvn`` that answers ``-v`` and runs ``run_body`` otherwise."""
    script = tmp_path / "mvn"
    script.write_text(
        "#!/bin/sh\n"
        'if [ "$1" = "-v" ]; then\n'
        "  echo 'Apache Maven 3.9.6'\n"
        f"  echo 'Java version: {java_version}'\n"
        "  exit 0\n"
        "fi\n" + run_body,
        encoding="utf-8",
    )
    script.chmod(0o755)
    return script


def _workspace(tmp_path: Path) -> Path:
    workspace = tmp_path / "ws"
    workspace.mkdir()
    (workspace / "pom.xml").write_text("<project/>\n", encoding="utf-8")
    (workspace / JAVA_CHECK).parent.mkdir(parents=True)
    # A weakened learner copy that the canonical check must replace.
    (workspace / JAVA_CHECK).write_text("class AppTest { /* weakened */ }\n", encoding="utf-8")
    return workspace


def _checks(tmp_path: Path, body: str = "class AppTest { /* canonical */ }\n") -> Path:
    checks = tmp_path / "checks"
    (checks / JAVA_CHECK).parent.mkdir(parents=True)
    (checks / JAVA_CHECK).write_text(body, encoding="utf-8")
    return checks


def _catalogue(tmp_path: Path, *, environment: str | None = None) -> Path:
    """Write a demo catalogue with one Maven challenge and the declared environment."""
    root = support.write_demo_catalogue(tmp_path / "content")
    challenge_dir = root / "skills" / "demo" / "skill" / "challenges" / support.DEMO_CHALLENGE_ID
    manifest = yaml.safe_load((challenge_dir / "challenge.yaml").read_text(encoding="utf-8"))
    manifest["assets"] = ["problem.md", "pom.xml", JAVA_CHECK]
    if environment is not None:
        manifest["environment"] = yaml.safe_load(environment)
    manifest["execution"] = {
        "mode": "adapter",
        "adapter": "java-maven-junit",
        "checks_source": "canonical",
        "checks": [JAVA_CHECK],
        "timeout_seconds": 60,
    }
    (challenge_dir / "challenge.yaml").write_text(yaml.safe_dump(manifest, sort_keys=False), encoding="utf-8")
    (challenge_dir / "pom.xml").write_text("<project/>\n", encoding="utf-8")
    (challenge_dir / JAVA_CHECK).parent.mkdir(parents=True)
    (challenge_dir / JAVA_CHECK).write_text("class AppTest {}\n", encoding="utf-8")
    return root


def _assignment(workspace: Path) -> Assignment:
    return support.make_assignment(workspace, skill_id=support.DEMO_SKILL_ID, challenge_id=support.DEMO_CHALLENGE_ID)


def _evaluation(tmp_path: Path, environment: str) -> tuple[EvaluationService, Path]:
    catalogue = ContentCatalogue.load(_catalogue(tmp_path, environment=environment))
    workspace = _workspace(tmp_path)
    service = EvaluationService(catalogue, default_registry(), tmp_path)
    return service, workspace


def test_registry_lists_the_maven_adapter() -> None:
    registry = default_registry()

    assert registry.names() == ("java-maven-junit", "python-pytest")
    assert registry.get("java-maven-junit").ecosystem == "java-maven"
    with pytest.raises(AdapterNotFoundError):
        registry.get("mvn")


def test_maven_adapter_reports_not_run_when_maven_is_missing(tmp_path: Path) -> None:
    workspace = _workspace(tmp_path)
    checks = _checks(tmp_path)
    adapter = JavaMavenJunitAdapter(maven_executable="/nonexistent/mvn")

    assert adapter.available() is False
    outcome = adapter.run(workspace=workspace, cwd=checks, check_paths=[JAVA_CHECK], timeout_seconds=30)

    assert outcome.status == "not_run"
    assert outcome.exit_code is None
    assert "Maven" in outcome.stderr
    # Nothing was staged into the workspace image before the toolchain probe.
    assert "weakened" in (workspace / JAVA_CHECK).read_text(encoding="utf-8")


def test_maven_adapter_copies_canonical_tests_and_runs_offline(tmp_path: Path) -> None:
    workspace = _workspace(tmp_path)
    checks = _checks(tmp_path)
    # The script runs from the workspace image; missing pom.xml proves the wrong cwd.
    script = _maven_script(tmp_path, "test -f pom.xml || exit 3\nexit 0\n")
    adapter = JavaMavenJunitAdapter(maven_executable=str(script))

    assert adapter.available() is True
    outcome = adapter.run(
        workspace=workspace,
        cwd=checks,
        check_paths=[JAVA_CHECK],
        timeout_seconds=30,
        environment=Environment(ecosystem="java-maven", toolchain_version="17"),
    )

    assert outcome.status == "passed"
    assert outcome.exit_code == 0
    assert "-o" in outcome.argv
    assert "-Dtest=AppTest" in outcome.argv
    assert "canonical" in (workspace / JAVA_CHECK).read_text(encoding="utf-8")


def test_maven_adapter_reports_failed_test_run(tmp_path: Path) -> None:
    workspace = _workspace(tmp_path)
    checks = _checks(tmp_path, "class AppTest {}\n")
    script = _maven_script(tmp_path, "echo 'Tests run: 1, Failures: 1'\nexit 1\n")

    outcome = JavaMavenJunitAdapter(maven_executable=str(script)).run(
        workspace=workspace, cwd=checks, check_paths=[JAVA_CHECK], timeout_seconds=30
    )

    assert outcome.status == "failed"
    assert outcome.exit_code == 1


def test_maven_adapter_reports_not_run_when_java_is_too_old(tmp_path: Path) -> None:
    workspace = _workspace(tmp_path)
    checks = _checks(tmp_path, "class AppTest {}\n")
    script = _maven_script(tmp_path, java_version="11.0.2")

    outcome = JavaMavenJunitAdapter(maven_executable=str(script)).run(
        workspace=workspace,
        cwd=checks,
        check_paths=[JAVA_CHECK],
        timeout_seconds=30,
        environment=Environment(ecosystem="java-maven", toolchain_version="17"),
    )

    assert outcome.status == "not_run"
    assert "Java 17" in outcome.stderr
    assert "11" in outcome.stderr


def test_maven_adapter_reports_offline_missing_dependency_as_error(tmp_path: Path) -> None:
    workspace = _workspace(tmp_path)
    checks = _checks(tmp_path, "class AppTest {}\n")
    script = _maven_script(
        tmp_path,
        "echo 'Cannot access central in offline mode and the artifact has not been downloaded from it before.' >&2\n"
        "exit 1\n",
    )

    outcome = JavaMavenJunitAdapter(maven_executable=str(script)).run(
        workspace=workspace,
        cwd=checks,
        check_paths=[JAVA_CHECK],
        timeout_seconds=30,
        environment=Environment(ecosystem="java-maven", offline=True),
    )

    assert outcome.status == "error"
    assert "offline mode" in outcome.stderr


def test_maven_adapter_omits_offline_flag_when_declared_online(tmp_path: Path) -> None:
    workspace = _workspace(tmp_path)
    checks = _checks(tmp_path, "class AppTest {}\n")
    script = _maven_script(tmp_path)

    outcome = JavaMavenJunitAdapter(maven_executable=str(script)).run(
        workspace=workspace,
        cwd=checks,
        check_paths=[JAVA_CHECK],
        timeout_seconds=30,
        environment=Environment(ecosystem="java-maven", offline=False),
    )

    assert outcome.status == "passed"
    assert "-o" not in outcome.argv


def test_maven_adapter_rejects_checks_outside_the_maven_test_tree(tmp_path: Path) -> None:
    workspace = _workspace(tmp_path)
    checks = tmp_path / "checks"
    (checks / "tests").mkdir(parents=True)
    (checks / "tests" / "test_solution.py").write_text("def test_x(): pass\n", encoding="utf-8")

    outcome = JavaMavenJunitAdapter(maven_executable=str(_maven_script(tmp_path))).run(
        workspace=workspace,
        cwd=checks,
        check_paths=["tests/test_solution.py"],
        timeout_seconds=30,
    )

    assert outcome.status == "error"
    assert "src/test/java/" in outcome.stderr


def test_environment_must_match_the_adapter_ecosystem(tmp_path: Path) -> None:
    service, workspace = _evaluation(tmp_path, "ecosystem: java-gradle\n")

    with pytest.raises(RunnerError, match="environment ecosystem"):
        service.target(_assignment(workspace))


def test_environment_change_invalidates_consent(tmp_path: Path) -> None:
    service, workspace = _evaluation(tmp_path, "ecosystem: java-maven\noffline: true\n")
    consent = service.consent_request(_assignment(workspace))

    changed_service, _ = _evaluation(tmp_path / "changed", "ecosystem: java-maven\noffline: false\n")

    with pytest.raises(ConsentRequiredError):
        changed_service.run(_assignment(workspace), consent=consent)


@pytest.mark.parametrize(
    "environment",
    [
        "ecosystem: cobol\n",
        "ecosystem: java-maven\ntoolchain_version: latest\n",
        "ecosystem: java-maven\nunknown_field: true\n",
        "toolchain_version: '17'\n",
    ],
)
def test_schema_rejects_invalid_environment_declarations(tmp_path: Path, environment: str) -> None:
    root = _catalogue(tmp_path, environment=environment)

    with pytest.raises(ContentValidationError):
        ContentCatalogue.load(root)


def test_maven_target_output_is_excluded_from_snapshots(tmp_path: Path) -> None:
    workspace = tmp_path / "ws"
    (workspace / "target").mkdir(parents=True)
    (workspace / "target" / "App.class").write_text("bytecode", encoding="utf-8")
    (workspace / "src").mkdir()
    (workspace / "src" / "App.java").write_text("class App {}\n", encoding="utf-8")

    scan = scan_workspace(workspace)

    assert scan.included == ("src/App.java",)
    assert "target" in scan.excluded


def test_published_catalogue_has_no_environment_mismatches() -> None:
    catalogue = ContentCatalogue.load(resources.content_root())

    for skill in catalogue.list_skills():
        for record in catalogue.list_challenges(skill.id):
            challenge = record.challenge
            environment = challenge.environment
            execution = challenge.execution
            if environment is None or execution is None or execution.adapter is None:
                continue
            assert default_registry().get(execution.adapter).ecosystem == environment.ecosystem
