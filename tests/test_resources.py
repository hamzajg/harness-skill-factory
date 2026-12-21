from __future__ import annotations

from pathlib import Path

import pytest

from hsf import resources


def test_source_checkout_resolves_content_and_schemas_from_the_repository() -> None:
    content = resources.content_root()
    schemas = resources.schemas_dir()

    assert (content / "skills").is_dir()
    assert (schemas / "challenge.schema.json").is_file()


def test_bundled_resources_take_precedence_when_present(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    package = tmp_path / "pkg"
    bundled_content = package / "_bundled" / "content"
    bundled_schemas = package / "_bundled" / "schemas"
    bundled_content.mkdir(parents=True)
    bundled_schemas.mkdir(parents=True)

    monkeypatch.setattr(resources, "PACKAGE_DIR", package)

    assert resources.content_root() == bundled_content
    assert resources.schemas_dir() == bundled_schemas


def test_missing_bundled_resources_fall_back_to_the_repository(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    package = tmp_path / "pkg"
    repo = tmp_path / "repo"
    package.mkdir()
    (repo / "content").mkdir(parents=True)
    (repo / "schemas").mkdir(parents=True)

    monkeypatch.setattr(resources, "PACKAGE_DIR", package)
    monkeypatch.setattr(resources, "REPOSITORY_ROOT", repo)

    assert resources.content_root() == repo / "content"
    assert resources.schemas_dir() == repo / "schemas"
