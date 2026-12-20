"""On-disk manifest format for a published submission artifact.

A published artifact is a directory containing the stored file contents under
``files/`` and a single ``manifest.json`` describing them. The manifest is the
authoritative record of what was captured; it carries the learner snapshot digest
so a submission's contents can be verified independently of the database.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Final

from hsf.artifacts.errors import ArtifactIntegrityError, UnsafeArtifactPathError
from hsf.domain.submission import SubmissionFile

#: Format version for the manifest document.
MANIFEST_VERSION: Final = "hsf-submission-manifest/1"
#: The manifest filename inside an artifact directory.
MANIFEST_FILENAME: Final = "manifest.json"
#: The subdirectory holding the captured file contents.
CONTENT_DIRNAME: Final = "files"


@dataclass(frozen=True)
class StoredManifest:
    """The recovered contents of an artifact's ``manifest.json``."""

    manifest_digest: str
    files: tuple[SubmissionFile, ...]
    exclusions: tuple[str, ...] = field(default=())
    version: str = MANIFEST_VERSION

    def to_json(self) -> str:
        """Serialize the manifest to stable, human-diffable JSON."""
        document = {
            "version": self.version,
            "manifest_digest": self.manifest_digest,
            "files": [{"path": item.path, "size_bytes": item.size_bytes, "sha256": item.sha256} for item in self.files],
            "exclusions": list(self.exclusions),
        }
        return json.dumps(document, indent=2, sort_keys=True) + "\n"

    @classmethod
    def from_json(cls, text: str, *, source: Path) -> StoredManifest:
        """Parse a manifest document, raising :class:`ArtifactIntegrityError` on any defect."""
        try:
            parsed: Any = json.loads(text)
        except json.JSONDecodeError as exc:
            raise ArtifactIntegrityError(f"Manifest {source} is not valid JSON: {exc}.") from exc
        if not isinstance(parsed, dict):
            raise ArtifactIntegrityError(f"Manifest {source} must be a JSON object.")

        version = parsed.get("version")
        digest = parsed.get("manifest_digest")
        raw_files = parsed.get("files")
        raw_exclusions = parsed.get("exclusions", [])
        if version != MANIFEST_VERSION:
            raise ArtifactIntegrityError(f"Manifest {source} has an unsupported version: {version!r}.")
        if not isinstance(digest, str) or not digest:
            raise ArtifactIntegrityError(f"Manifest {source} is missing a manifest digest.")
        if not isinstance(raw_files, list):
            raise ArtifactIntegrityError(f"Manifest {source} is missing its file list.")
        if not isinstance(raw_exclusions, list):
            raise ArtifactIntegrityError(f"Manifest {source} has a malformed exclusion list.")

        files = tuple(_parse_file(entry, source=source) for entry in raw_files)
        return cls(
            manifest_digest=digest,
            files=files,
            exclusions=tuple(str(item) for item in raw_exclusions),
        )


def write_manifest(directory: Path, manifest: StoredManifest) -> None:
    """Write ``manifest`` into ``directory``."""
    directory.mkdir(parents=True, exist_ok=True)
    (directory / MANIFEST_FILENAME).write_text(manifest.to_json(), encoding="utf-8")


def read_manifest(directory: Path) -> StoredManifest:
    """Read and parse the manifest stored in ``directory``."""
    path = directory / MANIFEST_FILENAME
    if path.is_symlink():
        raise UnsafeArtifactPathError(f"Artifact manifest {path} is a symlink, which is not permitted.")
    if path.exists() and not path.is_file():
        raise UnsafeArtifactPathError(f"Artifact manifest {path} is not a regular file.")
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise ArtifactIntegrityError(f"Cannot read artifact manifest {path}: {exc}.") from exc
    return StoredManifest.from_json(text, source=path)


def _parse_file(entry: object, *, source: Path) -> SubmissionFile:
    if not isinstance(entry, dict):
        raise ArtifactIntegrityError(f"Manifest {source} has a malformed file entry.")
    path = entry.get("path")
    size = entry.get("size_bytes")
    sha = entry.get("sha256")
    if not isinstance(path, str) or not path:
        raise ArtifactIntegrityError(f"Manifest {source} has a file entry with no path.")
    if not isinstance(size, int) or isinstance(size, bool) or size < 0:
        raise ArtifactIntegrityError(f"Manifest {source} has a file entry with an invalid size.")
    if not isinstance(sha, str) or not sha:
        raise ArtifactIntegrityError(f"Manifest {source} has a file entry with no content hash.")
    return SubmissionFile(path=path, size_bytes=size, sha256=sha)


__all__ = [
    "CONTENT_DIRNAME",
    "MANIFEST_FILENAME",
    "MANIFEST_VERSION",
    "StoredManifest",
    "read_manifest",
    "write_manifest",
]
