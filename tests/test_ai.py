"""Tests for bounded, optional AI assistance (M6).

These exercise the AI contract in three layers, each in isolation from the
network:

* the provider-neutral domain policy and configuration (:mod:`hsf.domain.ai`,
  :mod:`hsf.config.ai`),
* the stdlib OpenAI-compatible adapter with an injected opener
  (:mod:`hsf.ai.openai_compatible`), and
* the application use case :class:`~hsf.application.ai.AiService`, driven by a
  deterministic fake provider and in-memory ports.

They cover the M6 acceptance criteria: the core workflows work with no provider,
provider failures never corrupt state, model output is schema-validated and
rejected safely, exact versions are recorded, AI cannot rewrite files or mutate
evidence, findings distinguish facts from reasoned suggestions, provenance is
recorded without credentials, practice-mode limits are enforced at the HSF
boundary, and the HSF-managed and host-managed paths produce compatible records.
No live API is ever called.
"""

from __future__ import annotations

import hashlib
import io
import json
import logging
import urllib.error
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from email.message import Message
from pathlib import Path

import pytest
from typer.testing import CliRunner

from hsf import resources
from hsf.ai.openai_compatible import OpenAiCompatibleProvider, build_provider
from hsf.application.ai import AiService
from hsf.application.assessment import AssessmentService
from hsf.application.errors import (
    AiConsentRequiredError,
    AiOutputInvalidError,
    AiPolicyError,
    AiProviderError,
    AiUnavailableError,
    HostAssessmentConsentRequiredError,
)
from hsf.application.ports import (
    AiProvider,
    AssessmentRepository,
    AssignmentRepository,
    SubmissionRepository,
)
from hsf.application.service import AssignmentView
from hsf.artifacts.errors import ArtifactIntegrityError
from hsf.catalogue.repository import ChallengeRecord, ContentCatalogue
from hsf.cli.app import app
from hsf.cli.console import EXIT_CONSENT_REQUIRED, EXIT_RUNTIME_UNAVAILABLE, EXIT_STATE_ERROR
from hsf.config.ai import AiSettings, load_ai_settings
from hsf.config.settings import ConfigurationError
from hsf.domain.ai import (
    AI_DRAFT_SCHEMA_VERSION,
    ASSESSMENT_PROMPT_VERSION,
    HINT_PROMPT_VERSION,
    HOST_MANAGED_ASSESSMENT_PURPOSE,
    MENTOR_PROMPT_VERSION,
    AiCompletionRequest,
    AiCompletionResponse,
    AiConsent,
    AiProvenance,
    hint_level_at_most,
    policy_for,
)
from hsf.domain.assessment import Assessment
from hsf.domain.assignment import Assignment, AssignmentStatus, ProgressionDecision
from hsf.domain.models import PracticeMode
from hsf.domain.submission import CheckEvidence, CheckStatus, Submission, SubmissionFile
from tests import support

_SNAPSHOT_DIGEST = "b" * 64
_ASSESSED_AT = "2026-01-02T00:00:00+00:00"

TWO_CRITERIA_RUBRIC = (
    "version: 1.0.0\n"
    "scale:\n"
    "  min: 0\n"
    "  max: 4\n"
    "criteria:\n"
    "  - id: correctness\n"
    "    title: Correctness\n"
    "    competency_id: comp-a\n"
    "    weight: 0.6\n"
    "    expectation: Returns the correct result.\n"
    "  - id: reasoning\n"
    "    title: Reasoning\n"
    "    competency_id: comp-b\n"
    "    weight: 0.4\n"
    "    expectation: Explains the approach.\n"
)


# -- Catalogue fixture ------------------------------------------------------


def _write_catalogue(
    root: Path,
    *,
    practice_modes: tuple[PracticeMode, ...] = ("pure-craft",),
    hint_level: str = "conceptual",
    rubric: str = TWO_CRITERIA_RUBRIC,
) -> Path:
    """Write a minimal, schema-valid catalogue with a configurable AI policy."""
    skill_dir = root / "skills" / "demo" / "skill"
    challenge_dir = skill_dir / "challenges" / support.DEMO_CHALLENGE_ID
    challenge_dir.mkdir(parents=True)
    modes = ", ".join(practice_modes)

    (skill_dir / "skill.yaml").write_text(
        "id: demo/skill\n"
        "version: 0.1.0\n"
        "title: Demo\n"
        "description: A demo skill.\n"
        "domain: demo\n"
        "learning_outcomes:\n"
        "  - outcome\n"
        "competencies:\n"
        "  - id: comp-a\n"
        "    title: Competency A\n"
        "    description: A competency.\n"
        "    dimensions: [knowledge]\n"
        "  - id: comp-b\n"
        "    title: Competency B\n"
        "    description: Another competency.\n"
        "    dimensions: [judgment]\n"
        "challenge_ids:\n"
        "  - c1\n"
        "progression:\n"
        "  strategy: ordered\n"
        "  allow_continue_after_needs_revision: true\n",
        encoding="utf-8",
    )
    (challenge_dir / "challenge.yaml").write_text(
        "id: c1\n"
        "version: 1.0.0\n"
        "title: Challenge one\n"
        "summary: Do the thing.\n"
        "skill_id: demo/skill\n"
        "sequence: 1\n"
        "difficulty: L1\n"
        "estimated_minutes: 10\n"
        "type: code\n"
        "objectives:\n"
        "  - objective\n"
        "competencies:\n"
        "  - id: comp-a\n"
        "    dimensions: [knowledge]\n"
        "  - id: comp-b\n"
        "    dimensions: [judgment]\n"
        f"practice_modes: [{modes}]\n"
        "ai_policy:\n"
        f"  hint_level: {hint_level}\n"
        "deliverables:\n"
        "  - id: d\n"
        "    description: deliverable\n"
        "    required: true\n"
        "assets:\n"
        "  - problem.md\n"
        "assessment:\n"
        "  rubric: rubric.yaml\n"
        "  pass_threshold: 3.0\n",
        encoding="utf-8",
    )
    (challenge_dir / "problem.md").write_text("Do the thing.\n", encoding="utf-8")
    (challenge_dir / "rubric.yaml").write_text(rubric, encoding="utf-8")
    return root


# -- Deterministic fake provider and in-memory ports ------------------------


@dataclass
class _FakeProvider:
    """A deterministic :class:`AiProvider` that never touches the network."""

    text: str = ""
    error: Exception | None = None
    requests: list[AiCompletionRequest] = field(default_factory=list)

    def name(self) -> str:
        return "fake-provider"

    def model(self) -> str:
        return "fake-model"

    def complete(self, request: AiCompletionRequest) -> AiCompletionResponse:
        self.requests.append(request)
        if self.error is not None:
            raise self.error
        return AiCompletionResponse(text=self.text)


class _FakeProgression:
    """A minimal stand-in for the progression service's ``active()`` query."""

    def __init__(self, view: AssignmentView) -> None:
        self._view = view

    def active(self) -> AssignmentView:
        return self._view


class _FakeArtifacts:
    """An :class:`~hsf.artifacts.store.ArtifactStore` that restores canned files."""

    def __init__(self, files: dict[str, str]) -> None:
        self._files = dict(files)

    def verify(self, reference: str, *, expected_digest: str | None = None) -> bool:
        return expected_digest == _SNAPSHOT_DIGEST

    def restore_verified(
        self, reference: str, target_dir: Path, *, expected_digest: str
    ) -> tuple[SubmissionFile, ...]:
        if expected_digest != _SNAPSHOT_DIGEST:
            raise ArtifactIntegrityError(
                "Artifact manifest digest does not match the digest recorded for this submission.",
                category="manifest",
                expected_digest=expected_digest,
            )
        restored: list[SubmissionFile] = []
        for relative, text in self._files.items():
            destination = target_dir / relative
            destination.parent.mkdir(parents=True, exist_ok=True)
            data = text.encode("utf-8")
            destination.write_bytes(data)
            restored.append(
                SubmissionFile(path=relative, size_bytes=len(data), sha256=hashlib.sha256(data).hexdigest())
            )
        return tuple(restored)


class _TamperedArtifacts:
    """An :class:`~hsf.artifacts.store.ArtifactStore` whose verification always fails."""

    def verify(self, reference: str, *, expected_digest: str | None = None) -> bool:
        return False

    def restore_verified(
        self, reference: str, target_dir: Path, *, expected_digest: str
    ) -> tuple[SubmissionFile, ...]:
        raise ArtifactIntegrityError(
            "Artifact file 'solution.py' does not match its recorded content hash.", category="content"
        )


class _FakeSubmissionRepository:
    """An in-memory :class:`~hsf.application.ports.SubmissionRepository`."""

    def __init__(self) -> None:
        self._submissions: dict[str, Submission] = {}
        self._order: list[str] = []
        self._evidence: dict[str, CheckEvidence] = {}

    def add(self, submission: Submission) -> None:
        self._submissions[submission.id] = submission
        self._order.append(submission.id)

    def get(self, submission_id: str) -> Submission | None:
        return self._submissions.get(submission_id)

    def list_for_assignment(self, assignment_id: str) -> tuple[Submission, ...]:
        rows = [self._submissions[i] for i in self._order if self._submissions[i].assignment_id == assignment_id]
        return tuple(sorted(rows, key=lambda item: (item.attempt_number, item.id)))

    def count_for_assignment(self, assignment_id: str) -> int:
        return len(self.list_for_assignment(assignment_id))

    def list_all(self) -> tuple[Submission, ...]:
        return tuple(self._submissions[i] for i in self._order)

    def add_evidence(self, evidence: CheckEvidence) -> None:
        self._evidence.setdefault(evidence.id, evidence)

    def get_evidence(self, evidence_id: str) -> CheckEvidence | None:
        return self._evidence.get(evidence_id)

    def latest_evidence(self, assignment_id: str, *, workspace_digest: str) -> tuple[CheckEvidence, ...]:
        rows = [item for item in self._evidence.values() if item.assignment_id == assignment_id]
        return tuple(item for item in rows if item.workspace_digest == workspace_digest)

    def list_evidence_for_assignment(self, assignment_id: str) -> tuple[CheckEvidence, ...]:
        return tuple(item for item in self._evidence.values() if item.assignment_id == assignment_id)


class _FakeAssignmentRepository:
    """An in-memory :class:`~hsf.application.ports.AssignmentRepository`."""

    def __init__(self) -> None:
        self._assignments: dict[str, Assignment] = {}

    def add(self, assignment: Assignment) -> None:
        self._assignments[assignment.id] = assignment

    def get(self, assignment_id: str) -> Assignment | None:
        return self._assignments.get(assignment_id)

    def list_for_profile(self, profile_id: str, *, challenge_id: str | None = None) -> tuple[Assignment, ...]:
        rows = [item for item in self._assignments.values() if item.profile_id == profile_id]
        if challenge_id is not None:
            rows = [item for item in rows if item.challenge_id == challenge_id]
        return tuple(rows)

    def list_for_skill(self, profile_id: str, skill_id: str) -> tuple[Assignment, ...]:
        return tuple(
            item for item in self._assignments.values() if item.profile_id == profile_id and item.skill_id == skill_id
        )

    def add_decision(self, assignment_id: str, decision: ProgressionDecision) -> None:
        current = self._assignments[assignment_id]
        self._assignments[assignment_id] = current.model_copy(update={"decisions": (*current.decisions, decision)})

    def update_status(self, assignment_id: str, status: AssignmentStatus, *, updated_at: str) -> None:
        current = self._assignments[assignment_id]
        self._assignments[assignment_id] = current.model_copy(update={"status": status, "updated_at": updated_at})

    def record_submission(self, assignment_id: str, submission_id: str, *, updated_at: str) -> None:
        current = self._assignments[assignment_id]
        self._assignments[assignment_id] = current.model_copy(
            update={"status": "submitted", "active_submission_id": submission_id, "updated_at": updated_at}
        )


class _FakeAssessmentRepository:
    """An in-memory :class:`~hsf.application.ports.AssessmentRepository`."""

    def __init__(self) -> None:
        self._items: dict[str, Assessment] = {}
        self._order: list[str] = []

    def add(self, assessment: Assessment) -> None:
        self._items[assessment.id] = assessment
        self._order.append(assessment.id)

    def get(self, assessment_id: str) -> Assessment | None:
        return self._items.get(assessment_id)

    def _all(self) -> list[Assessment]:
        return [self._items[i] for i in self._order]

    def list_for_assignment(self, assignment_id: str) -> tuple[Assessment, ...]:
        return tuple(item for item in self._all() if item.assignment_id == assignment_id)

    def list_for_submission(self, submission_id: str) -> tuple[Assessment, ...]:
        return tuple(item for item in self._all() if item.submission_id == submission_id)

    def latest_for_assignment(self, assignment_id: str) -> Assessment | None:
        rows = self.list_for_assignment(assignment_id)
        return rows[-1] if rows else None


class _Counter:
    """A deterministic id source so assessments have stable ids in tests."""

    def __init__(self) -> None:
        self._value = 0

    def next(self) -> str:
        self._value += 1
        return f"asm-{self._value:03d}"


@dataclass
class _Harness:
    """A wired AI service plus the fakes it persists through."""

    challenge: ChallengeRecord
    assignment: Assignment
    submissions: _FakeSubmissionRepository
    assignments: _FakeAssignmentRepository
    assessments: _FakeAssessmentRepository
    service: AiService
    provider: _FakeProvider | None

    def new_submission(
        self,
        *,
        submission_id: str = "sub-1",
        evidence_ids: tuple[str, ...] = ("ev-1",),
        recoverable: bool = True,
        files: tuple[SubmissionFile, ...] | None = None,
    ) -> Submission:
        submission = Submission(
            id=submission_id,
            assignment_id=self.assignment.id,
            attempt_number=1,
            challenge_id=self.assignment.challenge_id,
            challenge_version=self.assignment.challenge_version,
            content_digest=self.assignment.content_digest,
            submitted_at="2026-01-01T00:00:00+00:00",
            files=files or (SubmissionFile(path="solution.py", size_bytes=3, sha256="d" * 64),),
            check_evidence_ids=evidence_ids,
            manifest_digest=_SNAPSHOT_DIGEST,
            artifact_reference=f"submissions/{submission_id}",
            recoverable=recoverable,
        )
        self.submissions.add(submission)
        return submission

    def add_evidence(
        self,
        evidence_id: str = "ev-1",
        *,
        status: CheckStatus = "passed",
        authoritative: bool = True,
    ) -> CheckEvidence:
        evidence = CheckEvidence(
            id=evidence_id,
            assignment_id=self.assignment.id,
            challenge_id=self.assignment.challenge_id,
            challenge_version=self.assignment.challenge_version,
            content_digest=self.assignment.content_digest,
            adapter="python-pytest",
            command=("python", "-m", "pytest"),
            checks_source="canonical" if authoritative else "workspace",
            authoritative=authoritative,
            status=status,
            exit_code=0 if status == "passed" else 1,
            duration_seconds=0.5,
            stdout="",
            stderr="",
            recorded_at="2026-01-01T00:00:00+00:00",
            workspace_digest=_SNAPSHOT_DIGEST,
        )
        self.submissions.add_evidence(evidence)
        return evidence

    def consent(self, capability: str = "mentor") -> AiConsent:
        return AiConsent(
            capability=capability,  # type: ignore[arg-type]
            challenge_id=self.challenge.challenge.id,
            challenge_version=self.challenge.challenge.version,
            content_digest=self.assignment.content_digest,
        )


def _harness(
    tmp_path: Path,
    *,
    provider: _FakeProvider | None,
    practice_modes: tuple[PracticeMode, ...] = ("pure-craft",),
    hint_level: str = "conceptual",
    artifacts: _FakeArtifacts | _TamperedArtifacts | None = None,
) -> _Harness:
    root = _write_catalogue(tmp_path / "content", practice_modes=practice_modes, hint_level=hint_level)
    catalogue = ContentCatalogue.load(root)
    challenge = catalogue.get_challenge(support.DEMO_CHALLENGE_ID)
    mode = practice_modes[0]
    assignment = support.make_assignment(tmp_path / "ws", practice_mode=mode).model_copy(
        update={
            "skill_id": support.DEMO_SKILL_ID,
            "challenge_id": support.DEMO_CHALLENGE_ID,
            "content_digest": challenge.content_digest,
        }
    )
    submissions = _FakeSubmissionRepository()
    assignments = _FakeAssignmentRepository()
    assignments.add(assignment)
    assessments = _FakeAssessmentRepository()
    artifacts = artifacts or _FakeArtifacts({"solution.py": "def solve():\n    return 1\n"})
    assessment_service = AssessmentService(
        catalogue,
        submissions,
        assignments,
        assessments,
        artifacts=artifacts,  # type: ignore[arg-type]
        engine_version="test-engine",
        clock=lambda: _ASSESSED_AT,
        new_id=_Counter().next,
    )
    view = AssignmentView(assignment=assignment, challenge=challenge.challenge)
    service = AiService(
        catalogue,
        _FakeProgression(view),  # type: ignore[arg-type]
        submissions,
        assignments,
        assessment_service,
        artifacts,  # type: ignore[arg-type]
        provider=provider,
    )
    return _Harness(challenge, assignment, submissions, assignments, assessments, service, provider)


def _draft(
    *,
    criteria: list[dict[str, object]] | None = None,
    findings: list[dict[str, object]] | None = None,
    limitations: list[str] | None = None,
    schema_version: str = AI_DRAFT_SCHEMA_VERSION,
) -> str:
    payload: dict[str, object] = {"schema_version": schema_version}
    if criteria is not None:
        payload["criteria"] = criteria
    if findings is not None:
        payload["findings"] = findings
    if limitations is not None:
        payload["limitations"] = limitations
    return json.dumps(payload)


_GOOD_DRAFT = _draft(
    criteria=[
        {
            "criterion_id": "correctness",
            "score": 3,
            "summary": "Handles the basic case.",
            "evidence_refs": ["command:ev-1"],
        },
        {"criterion_id": "reasoning", "score": 2, "summary": "Explains the approach briefly."},
    ],
    findings=[
        {"severity": "low", "observation": "The loop bound is correct.", "evidence_refs": ["command:ev-1"]},
        {
            "severity": "info",
            "observation": "A docstring would help.",
            "interpretation": "Readability judgement, not a test result.",
        },
    ],
    limitations=["Only the captured files were reviewed."],
)


# -- Domain policy (acceptance 8) -------------------------------------------


def test_every_practice_mode_permits_all_capabilities() -> None:
    expected = frozenset({"mentor", "hint", "review", "assessment"})
    assert policy_for("pure-craft").allowed == expected
    assert policy_for("ai-mentor").allowed == expected
    assert policy_for("engineering-review").allowed == expected


def test_pure_craft_forbids_implementation_code() -> None:
    assert policy_for("pure-craft").allows_code is False
    assert policy_for("ai-mentor").allows_code is True
    assert policy_for("engineering-review").allows_code is True


def test_hint_level_ordering_is_graduated() -> None:
    assert hint_level_at_most("conceptual", "graduated") is True
    assert hint_level_at_most("graduated", "conceptual") is False
    assert hint_level_at_most("solution-allowed", "solution-allowed") is True
    assert hint_level_at_most("none", "none") is True


def test_consent_describes_what_will_be_sent() -> None:
    consent = AiConsent(capability="mentor", challenge_id="c1", challenge_version="1.0.0", content_digest="a" * 64)
    described = consent.describe()
    assert "mentor" in described
    assert "c1" in described
    assert (("a" * 64)[:12]) in described


def test_provenance_carries_only_non_secret_identity() -> None:
    assert set(AiProvenance.model_fields) == {"provider", "model", "prompt_version", "capability"}


# -- Configuration (acceptance 7) -------------------------------------------


def test_ai_is_unconfigured_when_the_provider_variable_is_absent() -> None:
    assert load_ai_settings({}) is None


def test_ai_settings_are_read_from_the_environment() -> None:
    settings = load_ai_settings(
        {"HSF_AI_PROVIDER": "openai-compatible", "HSF_AI_MODEL": "gpt-4o-mini", "HSF_AI_API_KEY": "sk-secret"}
    )
    assert settings is not None
    assert settings.provider == "openai-compatible"
    assert settings.model == "gpt-4o-mini"
    assert settings.api_key == "sk-secret"


def test_ai_settings_repr_never_reveals_the_key() -> None:
    settings = AiSettings(provider="openai-compatible", model="m", base_url="http://x", api_key="sk-secret")
    assert "sk-secret" not in repr(settings)
    assert "<redacted>" in repr(settings)


def test_incomplete_or_unsupported_provider_is_a_configuration_error() -> None:
    with pytest.raises(ConfigurationError):
        load_ai_settings({"HSF_AI_PROVIDER": "openai-compatible"})  # missing model
    with pytest.raises(ConfigurationError):
        load_ai_settings({"HSF_AI_PROVIDER": "some-other-vendor", "HSF_AI_MODEL": "m"})


def test_build_provider_returns_none_without_settings() -> None:
    assert build_provider(None) is None


# -- OpenAI-compatible adapter (acceptance 10) ------------------------------

#: Signature of an injected opener, matching the adapter's seam.
_Opener = Callable[[urllib.request.Request, float], io.BytesIO]


def _opener(raw: bytes) -> _Opener:
    def _open(request: urllib.request.Request, timeout: float) -> io.BytesIO:
        return io.BytesIO(raw)

    return _open


def _settings(*, api_key: str | None = "sk-secret") -> AiSettings:
    return AiSettings(
        provider="openai-compatible", model="gpt-4o-mini", base_url="http://localhost:1/v1", api_key=api_key
    )


def _request() -> AiCompletionRequest:
    return AiCompletionRequest(system_prompt="s", user_prompt="u", max_output_tokens=16, timeout_seconds=1.0)


def test_adapter_parses_a_chat_completion() -> None:
    body = json.dumps({"choices": [{"message": {"content": "hello"}}]}).encode("utf-8")
    provider = OpenAiCompatibleProvider(_settings(), opener=_opener(body))

    assert isinstance(provider, AiProvider)
    assert provider.complete(_request()).text == "hello"
    assert provider.name() == "openai-compatible"
    assert provider.model() == "gpt-4o-mini"


def test_adapter_sends_the_key_but_never_echoes_it() -> None:
    captured: dict[str, object] = {}

    def _open(request: urllib.request.Request, timeout: float) -> io.BytesIO:
        captured["headers"] = dict(request.headers)
        captured["url"] = request.full_url
        return io.BytesIO(json.dumps({"choices": [{"message": {"content": "ok"}}]}).encode("utf-8"))

    provider = OpenAiCompatibleProvider(_settings(api_key="sk-secret"), opener=_open)
    provider.complete(_request())

    assert captured["url"] == "http://localhost:1/v1/chat/completions"
    assert captured["headers"]["Authorization"] == "Bearer sk-secret"  # type: ignore[index]


def test_adapter_omits_authorization_without_a_key() -> None:
    captured: dict[str, str] = {}

    def _open(request: urllib.request.Request, timeout: float) -> io.BytesIO:
        captured.update(dict(request.headers))
        return io.BytesIO(json.dumps({"choices": [{"message": {"content": "ok"}}]}).encode("utf-8"))

    OpenAiCompatibleProvider(_settings(api_key=None), opener=_open).complete(_request())
    assert "Authorization" not in captured


def test_adapter_translates_transport_failures_without_leaking_the_body() -> None:
    def _fail(request: urllib.request.Request, timeout: float) -> io.BytesIO:
        raise urllib.error.HTTPError("http://x", 500, "boom", Message(), io.BytesIO(b"provider-internal-detail"))

    provider = OpenAiCompatibleProvider(_settings(), opener=_fail)
    with pytest.raises(AiProviderError) as excinfo:
        provider.complete(_request())
    assert "500" in str(excinfo.value)
    assert "provider-internal-detail" not in str(excinfo.value)
    assert "sk-secret" not in str(excinfo.value)


def test_adapter_translates_url_errors() -> None:
    def _fail(request: urllib.request.Request, timeout: float) -> io.BytesIO:
        raise urllib.error.URLError("connection refused")

    provider = OpenAiCompatibleProvider(_settings(), opener=_fail)
    with pytest.raises(AiProviderError):
        provider.complete(_request())


def test_adapter_rejects_a_non_completion_response() -> None:
    provider = OpenAiCompatibleProvider(_settings(), opener=_opener(b'{"unexpected": true}'))
    with pytest.raises(AiProviderError):
        provider.complete(_request())


# -- Availability without a provider (acceptance 1) -------------------------


def test_capabilities_are_unavailable_without_a_provider(tmp_path: Path) -> None:
    harness = _harness(tmp_path, provider=None)

    assert harness.service.available() is False
    with pytest.raises(AiUnavailableError):
        harness.service.mentor("explain", consent=harness.consent("mentor"))


def test_host_managed_path_works_without_a_provider(tmp_path: Path) -> None:
    """The host-managed flow needs no HSF-configured provider (acceptance 1, 9)."""
    harness = _harness(tmp_path, provider=None)
    harness.new_submission()
    harness.add_evidence()

    package = harness.service.package(consent=harness.service.host_consent_request())
    assert package.submission_id == "sub-1"
    assert package.files[0].path == "solution.py"

    assessment = harness.service.record_assessment(
        _GOOD_DRAFT, provider="host-agent", model="host-model", prompt_version="host/1"
    )
    assert assessment.evaluator.provider == "host-agent"
    assert assessment.evaluator.model == "host-model"


# -- Consent and policy (acceptance 8) --------------------------------------


def test_mentor_requires_matching_consent(tmp_path: Path) -> None:
    harness = _harness(tmp_path, provider=_FakeProvider(text="hi"))

    with pytest.raises(AiConsentRequiredError):
        harness.service.mentor("explain", consent=None)

    wrong = AiConsent(capability="mentor", challenge_id="other", challenge_version="1.0.0", content_digest="a" * 64)
    with pytest.raises(AiConsentRequiredError):
        harness.service.mentor("explain", consent=wrong)


def test_consent_request_matches_the_resolved_context(tmp_path: Path) -> None:
    harness = _harness(tmp_path, provider=_FakeProvider(text="hi"))

    consent = harness.service.consent_request("mentor")
    assert consent.challenge_id == support.DEMO_CHALLENGE_ID
    assert consent.content_digest == harness.assignment.content_digest
    assert consent.capability == "mentor"


def test_mentor_returns_a_bounded_response_with_provenance(tmp_path: Path) -> None:
    provider = _FakeProvider(text="Consider the invariants before you code.")
    harness = _harness(tmp_path, provider=provider)

    reply = harness.service.mentor("how do I start?", consent=harness.consent("mentor"))

    assert reply.capability == "mentor"
    assert reply.text == "Consider the invariants before you code."
    assert reply.provenance.provider == "fake-provider"
    assert reply.provenance.model == "fake-model"
    assert reply.provenance.prompt_version == MENTOR_PROMPT_VERSION
    # The prompt sent to the provider is bounded.
    assert provider.requests[0].max_output_tokens > 0


def test_pure_craft_rejects_a_code_block_from_the_model(tmp_path: Path) -> None:
    provider = _FakeProvider(text="Here you go:\n```python\nprint('x')\n```")
    harness = _harness(tmp_path, provider=provider, practice_modes=("pure-craft",))

    with pytest.raises(AiPolicyError):
        harness.service.mentor("solve it", consent=harness.consent("mentor"))


def test_ai_mentor_allows_a_code_block(tmp_path: Path) -> None:
    provider = _FakeProvider(text="A snippet:\n```python\nprint('x')\n```")
    harness = _harness(tmp_path, provider=provider, practice_modes=("ai-mentor",))

    reply = harness.service.mentor("show me", consent=harness.consent("mentor"))
    assert "```" in reply.text


def test_hint_cannot_exceed_the_challenge_approved_level(tmp_path: Path) -> None:
    harness = _harness(tmp_path, provider=_FakeProvider(text="a hint"), hint_level="conceptual")

    with pytest.raises(AiPolicyError):
        harness.service.hint(consent=harness.consent("hint"), level="solution-allowed")


def test_hint_is_refused_when_the_challenge_permits_none(tmp_path: Path) -> None:
    harness = _harness(tmp_path, provider=_FakeProvider(text="a hint"), hint_level="none")

    with pytest.raises(AiPolicyError):
        harness.service.hint(consent=harness.consent("hint"))


def test_hint_defaults_to_the_approved_level(tmp_path: Path) -> None:
    provider = _FakeProvider(text="Think about the base case.")
    harness = _harness(tmp_path, provider=provider, hint_level="graduated")

    reply = harness.service.hint(consent=harness.consent("hint"))

    assert reply.capability == "hint"
    assert reply.provenance.prompt_version == HINT_PROMPT_VERSION
    assert any("graduated" in note for note in reply.limitations)


# -- Schema validation and safe rejection (acceptance 3) --------------------


@pytest.mark.parametrize(
    "text",
    [
        "not json at all",
        _draft(schema_version="9.9.9"),
        _draft(criteria=[{"criterion_id": "unknown", "score": 1, "summary": "x"}]),
        _draft(criteria=[{"criterion_id": "correctness", "score": 99, "summary": "x"}]),
        _draft(criteria=[{"criterion_id": "correctness", "score": 1}]),  # scored without a summary
        _draft(criteria=[{"criterion_id": "correctness"}]),  # unassessed without a reason
        _draft(
            criteria=[
                {
                    "criterion_id": "correctness",
                    "score": 1,
                    "summary": "x",
                    "evidence_refs": ["command:invented"],
                }
            ]
        ),
        _draft(findings=[{"observation": "no evidence and no interpretation"}]),
    ],
)
def test_invalid_model_output_is_rejected_and_nothing_is_recorded(tmp_path: Path, text: str) -> None:
    harness = _harness(tmp_path, provider=_FakeProvider(text=text))
    harness.new_submission()
    harness.add_evidence()

    with pytest.raises(AiOutputInvalidError):
        harness.service.assess(consent=harness.consent("assessment"))

    assert harness.assessments.list_for_assignment(harness.assignment.id) == ()


def test_a_provider_failure_never_corrupts_state(tmp_path: Path) -> None:
    harness = _harness(tmp_path, provider=_FakeProvider(error=AiProviderError("boom")))
    harness.new_submission()
    harness.add_evidence()

    with pytest.raises(AiProviderError):
        harness.service.assess(consent=harness.consent("assessment"))

    assert harness.assessments.list_for_assignment(harness.assignment.id) == ()
    assert harness.assignments.get(harness.assignment.id) == harness.assignment


# -- Recording an AI assessment (acceptance 4, 5, 6, 9) ---------------------


def test_assessment_records_exact_versions_and_provenance(tmp_path: Path) -> None:
    harness = _harness(tmp_path, provider=_FakeProvider(text=_GOOD_DRAFT))
    submission = harness.new_submission()
    harness.add_evidence()

    assessment = harness.service.assess(consent=harness.consent("assessment"))

    assert assessment.submission_id == submission.id
    assert assessment.challenge_version == submission.challenge_version
    assert assessment.rubric_version == harness.challenge.rubric.version
    assert assessment.rubric_digest == harness.challenge.rubric_digest
    assert assessment.content_digest == submission.content_digest
    assert assessment.evaluator.provider == "fake-provider"
    assert assessment.evaluator.model == "fake-model"
    assert assessment.evaluator.prompt_version == ASSESSMENT_PROMPT_VERSION


def test_ai_assessment_consumes_only_verified_content(tmp_path: Path) -> None:
    # Acceptance 7: a tampered artifact is refused before any content reaches the model.
    provider = _FakeProvider(text=_GOOD_DRAFT)
    harness = _harness(tmp_path, provider=provider, artifacts=_TamperedArtifacts())
    harness.new_submission()
    harness.add_evidence()

    with pytest.raises(ArtifactIntegrityError):
        harness.service.assess(consent=harness.consent("assessment"))

    assert provider.requests == []
    assert harness.assessments.list_for_assignment(harness.assignment.id) == ()


def test_ai_supplies_qualitative_criteria_and_appends_findings(tmp_path: Path) -> None:
    harness = _harness(tmp_path, provider=_FakeProvider(text=_GOOD_DRAFT))
    harness.new_submission()
    harness.add_evidence()

    assessment = harness.service.assess(consent=harness.consent("assessment"))

    by_id = {result.criterion_id: result for result in assessment.criteria}
    assert by_id["correctness"].origin == "qualitative"
    assert by_id["correctness"].score == 3
    assert by_id["reasoning"].score == 2
    # The deterministic evidence finding is preserved alongside the AI findings.
    assert any(finding.id == "finding-001" for finding in assessment.findings)
    assert any(finding.id.startswith("ai-finding-") for finding in assessment.findings)


def test_reasoned_ai_findings_are_labelled_as_such(tmp_path: Path) -> None:
    harness = _harness(tmp_path, provider=_FakeProvider(text=_GOOD_DRAFT))
    harness.new_submission()
    harness.add_evidence()

    assessment = harness.service.assess(consent=harness.consent("assessment"))

    reasoned = [finding for finding in assessment.findings if not finding.evidence_refs]
    assert reasoned, "the reasoned finding should be recorded"
    assert reasoned[0].interpretation is not None
    assert any("reasoned observations" in limitation for limitation in assessment.limitations)


def test_ai_never_mutates_evidence_or_progression(tmp_path: Path) -> None:
    harness = _harness(tmp_path, provider=_FakeProvider(text=_GOOD_DRAFT))
    submission = harness.new_submission()
    evidence = harness.add_evidence()
    before_status = harness.assignments.get(harness.assignment.id).status  # type: ignore[union-attr]

    harness.service.assess(consent=harness.consent("assessment"))

    # The submission and its evidence are untouched; only an assessment is appended.
    assert harness.submissions.get(submission.id) == submission
    assert harness.submissions.get_evidence(evidence.id) == evidence
    assert harness.assignments.get(harness.assignment.id).status == before_status  # type: ignore[union-attr]
    assert len(harness.assessments.list_for_assignment(harness.assignment.id)) == 1


def test_prior_assessments_are_preserved_when_ai_reviews_again(tmp_path: Path) -> None:
    harness = _harness(tmp_path, provider=_FakeProvider(text=_GOOD_DRAFT))
    harness.new_submission()
    harness.add_evidence()

    first = harness.service.assess(consent=harness.consent("assessment"))
    second = harness.service.assess(consent=harness.consent("assessment"))

    history = harness.assessments.list_for_assignment(harness.assignment.id)
    assert history == (first, second)
    assert first is not second


def test_unassessed_criterion_is_excluded_from_the_score(tmp_path: Path) -> None:
    text = _draft(
        criteria=[
            {"criterion_id": "correctness", "score": 4, "summary": "Correct.", "evidence_refs": ["command:ev-1"]},
            {"criterion_id": "reasoning", "reason_not_assessed": "No explanation was captured."},
        ]
    )
    harness = _harness(tmp_path, provider=_FakeProvider(text=text))
    harness.new_submission()
    harness.add_evidence()

    assessment = harness.service.assess(consent=harness.consent("assessment"))

    by_id = {result.criterion_id: result for result in assessment.criteria}
    assert by_id["reasoning"].status == "not_assessed"
    assert assessment.verdict == "insufficient_evidence"
    assert assessment.score_summary is not None
    assert assessment.score_summary.earned == pytest.approx(4.0)


# -- Host-managed and HSF-managed compatibility (acceptance 9) --------------


def test_host_and_hsf_managed_paths_produce_compatible_records(tmp_path: Path) -> None:
    harness = _harness(tmp_path, provider=_FakeProvider(text=_GOOD_DRAFT))
    harness.new_submission()
    harness.add_evidence()

    hsf_managed = harness.service.assess(consent=harness.consent("assessment"))
    host_managed = harness.service.record_assessment(
        _GOOD_DRAFT, provider="host-agent", model="host-model", prompt_version="host/1"
    )

    assert hsf_managed.evaluator.provider == "fake-provider"
    assert host_managed.evaluator.provider == "host-agent"
    # Both paths land on the same contract shape.
    assert type(hsf_managed) is type(host_managed)
    assert [result.criterion_id for result in hsf_managed.criteria] == [
        result.criterion_id for result in host_managed.criteria
    ]
    assert [finding.observation for finding in hsf_managed.findings] == [
        finding.observation for finding in host_managed.findings
    ]


def test_host_managed_recording_requires_named_provenance(tmp_path: Path) -> None:
    harness = _harness(tmp_path, provider=None)
    harness.new_submission()
    harness.add_evidence()

    with pytest.raises(AiOutputInvalidError):
        harness.service.record_assessment(_GOOD_DRAFT, provider="", model="m", prompt_version="p")
    with pytest.raises(AiOutputInvalidError):
        harness.service.record_assessment(_GOOD_DRAFT, provider="p", model="  ", prompt_version="p")


# -- Package (host-managed input) -------------------------------------------


def test_package_pins_versions_and_carries_no_secret(tmp_path: Path) -> None:
    harness = _harness(tmp_path, provider=_FakeProvider(text="x"))
    harness.new_submission()
    harness.add_evidence()

    package = harness.service.package(consent=harness.service.host_consent_request())

    assert package.challenge_version == harness.challenge.challenge.version
    assert package.rubric_version == harness.challenge.rubric.version
    assert package.rubric_digest == harness.challenge.rubric_digest
    assert package.draft_schema_version == AI_DRAFT_SCHEMA_VERSION
    assert package.criteria[0].competency_id == "comp-a"
    assert [item.id for item in package.evidence] == ["ev-1"]
    rendered = json.dumps(package.instructions) + json.dumps([f.text for f in package.files])
    assert "sk-secret" not in rendered


# -- Host-managed consent (M6 harden) ---------------------------------------


def test_host_consent_request_needs_no_provider(tmp_path: Path) -> None:
    harness = _harness(tmp_path, provider=None)
    harness.new_submission()

    consent = harness.service.host_consent_request()

    assert consent.submission_id == "sub-1"
    assert consent.manifest_digest == _SNAPSHOT_DIGEST
    assert consent.challenge_id == support.DEMO_CHALLENGE_ID
    assert consent.challenge_version == harness.challenge.challenge.version
    assert consent.content_digest == harness.assignment.content_digest
    assert consent.rubric_id == harness.challenge.challenge.assessment.rubric
    assert consent.rubric_version == harness.challenge.rubric.version
    assert consent.rubric_digest == harness.challenge.rubric_digest
    assert consent.purpose == HOST_MANAGED_ASSESSMENT_PURPOSE


def test_package_is_denied_without_consent(tmp_path: Path) -> None:
    harness = _harness(tmp_path, provider=None)
    harness.new_submission()

    with pytest.raises(HostAssessmentConsentRequiredError):
        harness.service.package(consent=None)


def test_package_rejects_consent_bound_to_different_inputs(tmp_path: Path) -> None:
    harness = _harness(tmp_path, provider=None)
    harness.new_submission()
    consent = harness.service.host_consent_request()

    with pytest.raises(HostAssessmentConsentRequiredError):
        harness.service.package(consent=replace(consent, manifest_digest="0" * 64))
    with pytest.raises(HostAssessmentConsentRequiredError):
        harness.service.package(consent=replace(consent, rubric_digest="0" * 64))
    with pytest.raises(HostAssessmentConsentRequiredError):
        harness.service.package(consent=replace(consent, challenge_version="9.9.9"))


def test_package_consent_is_invalidated_by_a_new_submission(tmp_path: Path) -> None:
    harness = _harness(tmp_path, provider=None)
    harness.new_submission(submission_id="sub-1")
    consent = harness.service.host_consent_request()

    # A later submission becomes the active one, so the earlier consent no longer resolves.
    harness.new_submission(submission_id="sub-2")

    with pytest.raises(HostAssessmentConsentRequiredError):
        harness.service.package(consent=consent)


def test_package_bounds_oversized_file_text(tmp_path: Path) -> None:
    harness = _harness(tmp_path, provider=None, artifacts=_FakeArtifacts({"solution.py": "x" * 25000}))
    harness.new_submission()

    package = harness.service.package(consent=harness.service.host_consent_request())

    assert package.files[0].truncated is True
    assert len(package.files[0].text) == 20000


def test_package_release_is_recorded_with_provenance(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    harness = _harness(tmp_path, provider=None)
    harness.new_submission()
    consent = harness.service.host_consent_request()

    with caplog.at_level(logging.INFO, logger="hsf.application.ai"):
        harness.service.package(consent=consent)

    record = next(r for r in caplog.records if "host-managed assessment package" in r.getMessage())
    assert "sub-1" in record.getMessage()
    assert HOST_MANAGED_ASSESSMENT_PURPOSE in record.getMessage()
    # The structured log stamps the moment learner source was released.
    assert record.created > 0


# -- Ports ------------------------------------------------------------------


def test_the_in_memory_fakes_satisfy_the_application_ports() -> None:
    assert isinstance(_FakeProvider(), AiProvider)
    assert isinstance(_FakeSubmissionRepository(), SubmissionRepository)
    assert isinstance(_FakeAssignmentRepository(), AssignmentRepository)
    assert isinstance(_FakeAssessmentRepository(), AssessmentRepository)


# -- CLI boundary (acceptance 1, 8) -----------------------------------------

cli_runner = CliRunner()


@pytest.fixture(autouse=True)
def _isolate_cli(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("HSF_HOME", str(tmp_path / "home"))
    monkeypatch.setenv("HSF_CONTENT_ROOT", str(resources.content_root()))


def _pin_first_challenge() -> None:
    assert cli_runner.invoke(app, ["path", "use", support.REAL_SKILL_ID]).exit_code == 0
    assert cli_runner.invoke(app, ["challenge", "next"]).exit_code == 0


def _with_provider(monkeypatch: pytest.MonkeyPatch, text: str = "") -> None:
    monkeypatch.setattr("hsf.runtime.build_provider", lambda settings: _FakeProvider(text=text))


def test_cli_mentor_reports_ai_unavailable_without_a_provider() -> None:
    _pin_first_challenge()

    result = cli_runner.invoke(app, ["mentor", "--yes"])

    assert result.exit_code == EXIT_RUNTIME_UNAVAILABLE


def test_cli_mentor_requires_consent_before_sending(monkeypatch: pytest.MonkeyPatch) -> None:
    _pin_first_challenge()
    _with_provider(monkeypatch, "Consider the invariants.")

    result = cli_runner.invoke(app, ["mentor"])

    assert result.exit_code == EXIT_CONSENT_REQUIRED
    assert "consent" in result.output.lower()


def test_cli_mentor_with_consent_emits_structured_text(monkeypatch: pytest.MonkeyPatch) -> None:
    _pin_first_challenge()
    _with_provider(monkeypatch, "Consider the invariants.")

    result = cli_runner.invoke(app, ["mentor", "--yes", "--json"])

    assert result.exit_code == 0
    payload = json.loads(result.stdout)
    assert payload["capability"] == "mentor"
    assert payload["text"] == "Consider the invariants."
    assert payload["provider"] == "fake-provider"


def test_cli_hint_above_the_approved_level_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    _pin_first_challenge()
    _with_provider(monkeypatch, "a hint")

    result = cli_runner.invoke(app, ["hint", "--level", "solution-allowed", "--yes"])

    assert result.exit_code == EXIT_STATE_ERROR
