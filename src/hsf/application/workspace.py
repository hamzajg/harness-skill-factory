"""Application service for preparing the practice workspace and HTML page.

This service is the use case behind ``hsf open``: it resolves the active
assignment, provisions the confined workspace by copying the challenge's
declared assets, and renders the local HTML page. It composes the progression
service, the workspace provisioner, and the presentation renderer without
putting any templating or filesystem policy in the CLI.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from hsf.application.service import ProgressionService
from hsf.catalogue.repository import ContentCatalogue
from hsf.presentation.renderer import PAGE_FILENAME, ChallengeRenderer
from hsf.workspace.provisioner import WorkspaceProvisioner


@dataclass(frozen=True)
class PreparedPractice:
    """The provisioned workspace and rendered page for the active assignment."""

    assignment_id: str
    challenge_id: str
    workspace: Path
    page: Path
    copied: tuple[str, ...]
    preserved: tuple[str, ...]


class WorkspaceService:
    """Prepare the active assignment's workspace and presentation page."""

    def __init__(
        self,
        catalogue: ContentCatalogue,
        progression: ProgressionService,
        provisioner: WorkspaceProvisioner,
        renderer: ChallengeRenderer,
        *,
        page_filename: str = PAGE_FILENAME,
    ) -> None:
        self._catalogue = catalogue
        self._progression = progression
        self._provisioner = provisioner
        self._renderer = renderer
        self._page_filename = page_filename

    def prepare(self) -> PreparedPractice:
        """Provision the active assignment workspace and render its page.

        Provisioning is idempotent and non-destructive; re-running preserves
        learner edits and only rewrites the generated page.
        """
        view = self._progression.active()
        challenge = self._catalogue.get_challenge(view.assignment.challenge_id)
        skill = self._catalogue.get_skill(view.assignment.skill_id)

        result = self._provisioner.provision(workspace=view.assignment.workspace, challenge=challenge)
        page = result.workspace / self._page_filename
        self._renderer.render(skill=skill, challenge=challenge, assignment=view.assignment, output=page)

        return PreparedPractice(
            assignment_id=view.assignment.id,
            challenge_id=view.assignment.challenge_id,
            workspace=result.workspace,
            page=page,
            copied=result.copied,
            preserved=result.preserved,
        )


__all__ = ["PreparedPractice", "WorkspaceService"]
