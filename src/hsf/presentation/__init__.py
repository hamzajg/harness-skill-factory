"""Local HTML presentation of canonical challenge content.

Markdown is rendered with raw HTML disabled and templating autoescapes, so
untrusted text in challenge content can never inject or execute scripts.
"""

from __future__ import annotations

from hsf.presentation.markdown import render_markdown
from hsf.presentation.renderer import PAGE_FILENAME, PROBLEM_FILENAME, ChallengeRenderer, RenderedPage

__all__ = [
    "PAGE_FILENAME",
    "PROBLEM_FILENAME",
    "ChallengeRenderer",
    "RenderedPage",
    "render_markdown",
]
