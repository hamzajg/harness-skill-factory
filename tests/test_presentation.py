"""Tests for rendering canonical challenge content into a local HTML page.

Untrusted challenge text must never be able to inject or execute markup: raw
HTML in Markdown is escaped and templated metadata is autoescaped.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from hsf import resources
from hsf.catalogue.repository import ContentCatalogue
from hsf.presentation.markdown import render_markdown
from hsf.presentation.renderer import ChallengeRenderer
from tests import support

REAL_CHALLENGE_ID = support.REAL_SECOND_CHALLENGE


@pytest.fixture
def catalogue() -> ContentCatalogue:
    return ContentCatalogue.load(resources.content_root())


def test_render_page_includes_content_and_assignment_identity(tmp_path: Path, catalogue: ContentCatalogue) -> None:
    record = catalogue.get_challenge(REAL_CHALLENGE_ID)
    skill = catalogue.get_skill(support.REAL_SKILL_ID)
    assignment = support.make_assignment(tmp_path / "ws" / "asg-test")
    output = tmp_path / "challenge.html"

    page = ChallengeRenderer().render(skill=skill, challenge=record, assignment=assignment, output=output)

    assert page.path == output
    assert page.has_problem is True

    html = output.read_text(encoding="utf-8")
    challenge = record.challenge
    assert challenge.title in html
    assert challenge.summary in html
    assert challenge.difficulty in html
    assert assignment.id in html
    assert assignment.content_digest[:12] in html
    for objective in challenge.objectives:
        assert objective in html
    for deliverable in challenge.deliverables:
        assert deliverable.description in html
    for mode in challenge.practice_modes:
        assert mode in html
    assert "Objectives" in html
    assert "Deliverables" in html


def test_render_omits_problem_section_when_not_declared(tmp_path: Path) -> None:
    root = support.write_demo_catalogue(tmp_path / "content", include_problem=False)
    catalogue = ContentCatalogue.load(root)
    record = catalogue.get_challenge(support.DEMO_CHALLENGE_ID)
    skill = catalogue.get_skill(support.DEMO_SKILL_ID)
    assignment = support.make_assignment(
        tmp_path / "ws",
        skill_id=support.DEMO_SKILL_ID,
        challenge_id=support.DEMO_CHALLENGE_ID,
    )

    page = ChallengeRenderer().render(
        skill=skill,
        challenge=record,
        assignment=assignment,
        output=tmp_path / "challenge.html",
    )

    assert page.has_problem is False
    assert "<h2>Problem</h2>" not in page.path.read_text(encoding="utf-8")


def test_render_declares_explicit_readable_code_colors(tmp_path: Path, catalogue: ContentCatalogue) -> None:
    record = catalogue.get_challenge(REAL_CHALLENGE_ID)
    skill = catalogue.get_skill(support.REAL_SKILL_ID)
    assignment = support.make_assignment(tmp_path / "ws" / "asg-test")
    output = tmp_path / "challenge.html"

    ChallengeRenderer().render(skill=skill, challenge=record, assignment=assignment, output=output)

    html = output.read_text(encoding="utf-8")
    assert "color-scheme: light;" in html
    assert "pre { background: #f6f7f9; color: #111827;" in html
    assert "code { background: #eef0f3; color: #111827;" in html


def test_raw_html_in_markdown_is_escaped(tmp_path: Path) -> None:
    problem = "Intro.\n\n<script>alert('x')</script>\n\n```html\n<script>evil()</script>\n```\n"
    root = support.write_demo_catalogue(tmp_path / "content", problem=problem)
    catalogue = ContentCatalogue.load(root)
    record = catalogue.get_challenge(support.DEMO_CHALLENGE_ID)
    skill = catalogue.get_skill(support.DEMO_SKILL_ID)
    assignment = support.make_assignment(
        tmp_path / "ws",
        skill_id=support.DEMO_SKILL_ID,
        challenge_id=support.DEMO_CHALLENGE_ID,
    )

    page = ChallengeRenderer().render(
        skill=skill,
        challenge=record,
        assignment=assignment,
        output=tmp_path / "challenge.html",
    )

    html = page.path.read_text(encoding="utf-8")
    assert "<script>" not in html
    assert "&lt;script&gt;" in html
    assert "alert('x')" in html


def test_markdown_renderer_escapes_and_disables_raw_html() -> None:
    html = render_markdown("<b>bold</b> & text")

    assert "<b>" not in html
    assert "&lt;b&gt;" in html
    assert "&amp;" in html


def test_consecutive_fenced_blocks_render_as_grouped_tabs() -> None:
    source = "```python\nprint(1)\n```\n\n```java\nSystem.out.println(1);\n```\n"

    html = render_markdown(source)

    assert html.count('class="code-tabs"') == 1
    assert 'class="code-tabs__tablist" role="tablist"' in html
    assert 'class="code-tabs__panels"' in html
    # Labels must all appear in the tab strip before any panel, so selecting a
    # later tab cannot move its label onto a different row.
    assert html.index('class="code-tabs__panels"') > html.rindex('role="tab"')
    assert html.count('role="tabpanel"') == 2
    assert 'class="language-python"' in html
    assert 'class="language-java"' in html


def test_template_metadata_is_autoescaped(tmp_path: Path) -> None:
    root = support.write_demo_catalogue(tmp_path / "content", problem="plain\n")
    challenge_yaml = root / "skills" / "demo" / "skill" / "challenges" / support.DEMO_CHALLENGE_ID / "challenge.yaml"
    challenge_yaml.write_text(
        challenge_yaml.read_text(encoding="utf-8").replace(
            "summary: Do the thing.",
            "summary: '<b>bold</b> & <i>italic</i>'",
        ),
        encoding="utf-8",
    )
    catalogue = ContentCatalogue.load(root)
    record = catalogue.get_challenge(support.DEMO_CHALLENGE_ID)
    skill = catalogue.get_skill(support.DEMO_SKILL_ID)
    assignment = support.make_assignment(
        tmp_path / "ws",
        skill_id=support.DEMO_SKILL_ID,
        challenge_id=support.DEMO_CHALLENGE_ID,
    )

    page = ChallengeRenderer().render(
        skill=skill,
        challenge=record,
        assignment=assignment,
        output=tmp_path / "challenge.html",
    )

    html = page.path.read_text(encoding="utf-8")
    assert "<b>bold</b>" not in html
    assert "&lt;b&gt;bold&lt;/b&gt;" in html
