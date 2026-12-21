"""Markdown to HTML conversion for the local challenge page.

The renderer runs with raw HTML disabled, so tags embedded in challenge content
are emitted as escaped text rather than markup. The output is safe to insert
into a template that autoescapes everything else.
"""

from __future__ import annotations

import re
from functools import cache
from html import escape as html_escape
from itertools import count
from typing import cast

from markdown_it import MarkdownIt

# ``html: False`` keeps raw HTML out of the output. ``linkify`` is disabled so
# content cannot inject unexpected links.
_OPTIONS: dict[str, bool] = {"html": False, "linkify": False, "typographer": False}


@cache
def _markdown() -> MarkdownIt:
    return MarkdownIt("commonmark", _OPTIONS)


_LANGUAGE_LABELS: dict[str, str] = {
    "python": "Python",
    "py": "Python",
    "java": "Java",
    "csharp": "C#",
    "cs": "C#",
    "c#": "C#",
    "javascript": "JavaScript",
    "js": "JavaScript",
}

_TAB_GROUP_COUNTER = count()
_BLOCK_RE = re.compile(
    r'<pre><code class="language-([A-Za-z0-9_+#-]+)">(.*?)</code></pre>',
    re.S,
)
_RUN_RE = re.compile(
    r'(?:<pre><code class="language-[A-Za-z0-9_+#-]+">.*?</code></pre>\s*){2,}',
    re.S,
)


def _language_label(language: str) -> str:
    return _LANGUAGE_LABELS.get(language.lower(), language)


def _tabbed_code_blocks(html: str) -> str:
    """Turn runs of consecutive fenced code blocks into a tabbed widget."""

    def replace_run(match: re.Match[str]) -> str:
        run = match.group(0)
        blocks = list(_BLOCK_RE.finditer(run))
        if len(blocks) < 2:
            return run
        group_id = next(_TAB_GROUP_COUNTER)
        parts: list[str] = ['<div class="code-tabs">']
        for index, block in enumerate(blocks):
            language = block.group(1)
            code = block.group(2)
            tab_id = f"code-tab-{group_id}-{index}"
            checked = " checked" if index == 0 else ""
            parts.append(f'<input type="radio" name="code-tab-{group_id}" id="{tab_id}"{checked}>')
            parts.append(f'<label for="{tab_id}">{html_escape(_language_label(language))}</label>')
            parts.append(
                f'<div class="code-tabs__panel"><pre><code class="language-{language}">{code}</code></pre></div>'
            )
        parts.append("</div>")
        return "".join(parts)

    return _RUN_RE.sub(replace_run, html)


def render_markdown(source: str) -> str:
    """Render ``source`` as CommonMark HTML with raw HTML disabled."""
    html = cast("str", _markdown().render(source))
    return _tabbed_code_blocks(html)


__all__ = ["render_markdown"]
