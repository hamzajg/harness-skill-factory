"""Render a local HTML page for an assignment from validated content.

The renderer is a pure function of content plus assignment identity: it never
reads or writes learner files and never mutates the catalogue. It only writes
the generated page.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from jinja2 import Environment, PackageLoader
from markupsafe import Markup

from hsf.catalogue.loader import resolve_declared_file
from hsf.catalogue.repository import ChallengeRecord, SkillRecord
from hsf.domain.assignment import Assignment
from hsf.presentation.markdown import render_markdown

#: The problem statement asset, rendered into the page body when declared.
PROBLEM_FILENAME = "problem.md"
#: The generated page filename, relative to the assignment workspace.
PAGE_FILENAME = "challenge.html"
DEFAULT_TEMPLATE = "challenge.html.j2"


@dataclass(frozen=True)
class RenderedPage:
    """The generated page and the problem source it was built from."""

    path: Path
    has_problem: bool


class ChallengeRenderer:
    """Render an assignment's challenge into a self-contained HTML page."""

    def __init__(
        self,
        template_name: str = DEFAULT_TEMPLATE,
        *,
        environment: Environment | None = None,
    ) -> None:
        self._environment = environment if environment is not None else _default_environment()
        self._template = self._environment.get_template(template_name)

    def render(
        self,
        *,
        skill: SkillRecord,
        challenge: ChallengeRecord,
        assignment: Assignment,
        output: Path,
    ) -> RenderedPage:
        """Write the challenge page to ``output`` and return its location."""
        problem_source = _read_problem(challenge)
        context: dict[str, Any] = {
            "skill": skill.skill,
            "challenge": challenge.challenge,
            "assignment": assignment,
            "problem_html": Markup(render_markdown(problem_source)) if problem_source is not None else None,
        }
        html = self._template.render(**context)
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(html, encoding="utf-8")
        return RenderedPage(path=output, has_problem=problem_source is not None)


def _default_environment() -> Environment:
    return Environment(
        loader=PackageLoader("hsf.presentation", "templates"),
        autoescape=True,
        trim_blocks=True,
        lstrip_blocks=True,
        keep_trailing_newline=True,
    )


def render_problem_html(challenge: ChallengeRecord) -> str | None:
    """Render a challenge's problem statement as safe HTML, or ``None`` if absent.

    Raw HTML in the Markdown source is escaped because the Markdown converter
    runs with raw HTML disabled, so challenge content stays untrusted data.
    """
    source = _read_problem(challenge)
    if source is None:
        return None
    return render_markdown(source)


def _read_problem(challenge: ChallengeRecord) -> str | None:
    if PROBLEM_FILENAME not in challenge.challenge.assets:
        return None
    path = resolve_declared_file(
        challenge.directory,
        PROBLEM_FILENAME,
        owner=f"Challenge {challenge.challenge.id!r} problem",
    )
    return path.read_text(encoding="utf-8")


__all__ = [
    "DEFAULT_TEMPLATE",
    "PAGE_FILENAME",
    "PROBLEM_FILENAME",
    "ChallengeRenderer",
    "RenderedPage",
    "render_problem_html",
]
