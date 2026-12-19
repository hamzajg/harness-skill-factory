"""Markdown to HTML conversion for the local challenge page.

The renderer runs with raw HTML disabled, so tags embedded in challenge content
are emitted as escaped text rather than markup. The output is safe to insert
into a template that autoescapes everything else.
"""

from __future__ import annotations

from functools import cache
from typing import cast

from markdown_it import MarkdownIt

# ``html: False`` keeps raw HTML out of the output. ``linkify`` is disabled so
# content cannot inject unexpected links.
_OPTIONS: dict[str, bool] = {"html": False, "linkify": False, "typographer": False}


@cache
def _markdown() -> MarkdownIt:
    return MarkdownIt("commonmark", _OPTIONS)


def render_markdown(source: str) -> str:
    """Render ``source`` as CommonMark HTML with raw HTML disabled."""
    return cast("str", _markdown().render(source))


__all__ = ["render_markdown"]
