"""Runtime domain models for bounded, optional AI assistance (M6).

These models describe HSF's *provider-neutral* AI contract. Nothing here imports a
model-provider SDK, performs network access, or reads learner state: the
infrastructure adapters in :mod:`hsf.ai` translate a provider SDK or HTTP client
into these types, and the application service in :mod:`hsf.application.ai` owns
the policy. Keeping the contract here is what lets the deterministic workflows run
unchanged when no provider is configured (PRINCIPLES §6).

The practice-mode policy is data, not behaviour: :data:`POLICY_BY_MODE` states
what each declared practice mode permits, and the application service enforces it
at the capability boundary. A policy is a declared limit, not a sandbox: HSF
cannot stop a separate unrestricted host coding agent from editing files.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Final, Literal

from pydantic import BaseModel, ConfigDict

from hsf.domain.models import HintLevel, PracticeMode

#: Version of the structured evaluator response contract. A draft whose
#: ``schema_version`` differs is rejected rather than coerced.
AI_DRAFT_SCHEMA_VERSION: Final = "1.0.0"

#: Prompt-template versions, recorded as provenance on every AI result so a
#: stored assessment can be explained without retaining the prompt itself.
MENTOR_PROMPT_VERSION: Final = "mentor/1"
HINT_PROMPT_VERSION: Final = "hint/1"
REVIEW_PROMPT_VERSION: Final = "review/1"
ASSESSMENT_PROMPT_VERSION: Final = "assessment/1"

#: The AI capabilities the product scope supports (challenge generation is out of
#: scope for M6).
AiCapability = Literal["mentor", "hint", "review", "assessment"]

#: Purpose value bound into a host-managed assessment consent, so a consent given
#: for one interaction cannot be mistaken for another.
HOST_MANAGED_ASSESSMENT_PURPOSE: Final = "host_managed_assessment"

#: Fixed disclosure shown before source-bearing content is released to a host-managed
#: model. It is honest about HSF's reach: HSF cannot determine or enforce the host's
#: model provider, retention, or network routing.
HOST_ASSESSMENT_DISCLOSURE: Final = (
    "Host-managed assessment releases the captured submission files (within HSF's size and file limits), "
    "the pinned challenge specification, the rubric, and the recorded deterministic evidence to your AI "
    "coding host. Depending on how your host is configured, that content may be processed by a remote "
    "model; HSF cannot determine, control, or guarantee your host's model provider, data retention, or "
    "network routing. No secret, environment variable, unrelated workspace file, or absolute path is "
    "included. Consent is bound to this exact submission, challenge version, and rubric; capturing a new "
    "submission, or a change to the challenge or rubric, invalidates it."
)

#: Graduated hint levels, least to most revealing. Used to compare a requested
#: level against the most the challenge approves.
HINT_LEVEL_ORDER: Final[tuple[HintLevel, ...]] = ("none", "conceptual", "graduated", "solution-allowed")


class _AiModel(BaseModel):
    """Base for AI contract models: immutable and closed to unknown fields."""

    model_config = ConfigDict(frozen=True, extra="forbid")


class AiCompletionRequest(_AiModel):
    """One bounded request to a text-generation provider.

    The application owns the bounds: ``max_output_tokens`` and
    ``timeout_seconds`` are set by the use case, not by the provider or the model.
    """

    system_prompt: str
    user_prompt: str
    max_output_tokens: int
    timeout_seconds: float


class AiCompletionResponse(_AiModel):
    """The raw text a provider returned for one request.

    The text is untrusted: it is parsed and validated against the structured
    contract before it is ever stored (M6 acceptance 3).
    """

    text: str


class AiProvenance(_AiModel):
    """Non-secret identity of the model that produced an AI result.

    It carries the provider and model names and the prompt-template version, and
    never an API key, endpoint credential, or any other secret (acceptance 7).
    """

    provider: str
    model: str
    prompt_version: str
    capability: AiCapability


@dataclass(frozen=True)
class AiPolicy:
    """What one practice mode permits from HSF's AI capabilities."""

    practice_mode: PracticeMode
    allowed: frozenset[AiCapability]
    allows_code: bool
    note: str


#: The declared policy per practice mode (PRINCIPLES §7).
POLICY_BY_MODE: Mapping[PracticeMode, AiPolicy] = {
    "pure-craft": AiPolicy(
        practice_mode="pure-craft",
        allowed=frozenset({"mentor", "hint", "review", "assessment"}),
        allows_code=False,
        note=(
            "Pure Craft permits explanations, guiding questions, graduated hints, and evaluation, but not "
            "implementation code or a direct solution. This is a declared limit enforced at the HSF boundary; "
            "it cannot stop a separate unrestricted host coding agent from editing files."
        ),
    ),
    "ai-mentor": AiPolicy(
        practice_mode="ai-mentor",
        allowed=frozenset({"mentor", "hint", "review", "assessment"}),
        allows_code=True,
        note=(
            "AI Mentor permits explanations, Socratic questions, code snippets, and graduated hints, but the "
            "model must not produce the complete implementation. HSF does not attempt to detect completeness."
        ),
    ),
    "engineering-review": AiPolicy(
        practice_mode="engineering-review",
        allowed=frozenset({"mentor", "hint", "review", "assessment"}),
        allows_code=True,
        note=(
            "Engineering Review permits reviewing existing learner work and suggesting changes. HSF never "
            "applies an edit to learner files automatically."
        ),
    ),
}


@dataclass(frozen=True)
class AiConsent:
    """Explicit consent to send one bounded context to a model provider.

    A value echoes the exact context the caller agreed to send. The runtime
    re-derives it from the resolved assignment before the call, so it can never
    authorize a transfer of different content than the learner saw (M6).
    """

    capability: AiCapability
    challenge_id: str
    challenge_version: str
    content_digest: str

    def describe(self) -> str:
        """Return a short, human-readable description of what will be sent."""
        return (
            f"{self.capability} context for challenge {self.challenge_id} v{self.challenge_version} "
            f"(content {self.content_digest[:12]}) will be sent to the configured model provider."
        )


@dataclass(frozen=True)
class HostAssessmentConsent:
    """Explicit, submission-scoped consent to expose learner source to a host-managed model.

    This is deliberately separate from :class:`AiConsent`: that value governs HSF's
    own provider calls, while this one governs a *host* coding assistant reading
    source-bearing assessment content through MCP. It echoes the exact immutable
    submission and assessment inputs, so the runtime can re-derive it and refuse any
    release of different content than the learner agreed to. A change to the
    submission (or its artifact digest), challenge version/digest, or rubric
    version/digest invalidates the consent.
    """

    submission_id: str
    manifest_digest: str
    challenge_id: str
    challenge_version: str
    content_digest: str
    rubric_id: str
    rubric_version: str
    rubric_digest: str
    purpose: str = HOST_MANAGED_ASSESSMENT_PURPOSE

    def describe(self) -> str:
        """Return a short, human-readable description of what will be exposed."""
        return (
            f"Host-managed assessment ({self.purpose}) of submission {self.submission_id} "
            f"(challenge {self.challenge_id} v{self.challenge_version}, rubric {self.rubric_id} "
            f"v{self.rubric_version}) will expose the captured files to your AI coding host."
        )


def hint_level_at_most(requested: HintLevel, approved: HintLevel) -> bool:
    """Return whether ``requested`` is no more revealing than ``approved``."""
    return HINT_LEVEL_ORDER.index(requested) <= HINT_LEVEL_ORDER.index(approved)


def policy_for(practice_mode: PracticeMode) -> AiPolicy:
    """Return the declared AI policy for ``practice_mode``."""
    return POLICY_BY_MODE[practice_mode]


__all__ = [
    "AI_DRAFT_SCHEMA_VERSION",
    "ASSESSMENT_PROMPT_VERSION",
    "HINT_LEVEL_ORDER",
    "HINT_PROMPT_VERSION",
    "HOST_ASSESSMENT_DISCLOSURE",
    "HOST_MANAGED_ASSESSMENT_PURPOSE",
    "MENTOR_PROMPT_VERSION",
    "POLICY_BY_MODE",
    "REVIEW_PROMPT_VERSION",
    "AiCapability",
    "AiCompletionRequest",
    "AiCompletionResponse",
    "AiConsent",
    "AiPolicy",
    "AiProvenance",
    "HostAssessmentConsent",
    "hint_level_at_most",
    "policy_for",
]
