"""On-disk manifest format for a published submission artifact.

A published artifact is a directory containing the stored file contents under
``files/`` and a single ``manifest.json`` describing them. The manifest is the
authoritative record of what was captured; it carries the learner snapshot digest
so a submission's contents can be verified independently of the database.

The manifest is untrusted input. Parsing validates every field, every
workspace-relative path, and the absence of duplicate or path-colliding entries
before any consumer is allowed to trust its file list.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath, PureWindowsPath
from typing import Any, Final

from hsf.artifacts.errors import ArtifactIntegrityError, UnsafeArtifactPathError
from hsf.domain.submission import SubmissionFile, compute_manifest_digest

#: Format version for the manifest document.
MANIFEST_VERSION: Final = "hsf-submission-manifest/1"
#: The manifest filename inside an artifact directory.
MANIFEST_FILENAME: Final = "manifest.json"
#: The subdirectory holding the captured file contents.
CONTENT_DIRNAME: Final = "files"
_DIGEST_PATTERN: Final = re.compile(r"^[a-f0-9]{64}$")


def validate_digest(value: str, *, field: str, source: Path | str) -> str:
    """Validate a lowercase hexadecimal SHA-256 digest field from a manifest."""
    if not isinstance(value, str) or _DIGEST_PATTERN.fullmatch(value) is None:
        raise ArtifactIntegrityError(f"Manifest {source} has an invalid {field} digest.", category="manifest")
    return value


def validate_relative_path(relative: str) -> PurePosixPath:
    """Return ``relative`` as a confined, canonical relative POSIX path.

    The manifest is untrusted input. Reject absolute paths (POSIX or Windows
    drive/UNC forms), traversal, empty or ambiguous segments, NUL/control
    characters, backslashes, and strings that cannot be encoded as UTF-8, so a
    restored path can never escape the target directory or collide through
    platform-specific normalisation.
    """
    if not isinstance(relative, str) or not relative:
        raise UnsafeArtifactPathError(f"Refusing unsafe relative path {relative!r}.")
    try:
        relative.encode("utf-8")
    except UnicodeEncodeError as exc:
        raise UnsafeArtifactPathError(f"Refusing unsafe relative path {relative!r}.") from exc
    if any(ord(char) < 0x20 or ord(char) == 0x7F for char in relative):
        raise UnsafeArtifactPathError(f"Refusing unsafe relative path {relative!r}.")
    if "\\" in relative:
        raise UnsafeArtifactPathError(f"Refusing unsafe relative path {relative!r}.")
    if PurePosixPath(relative).is_absolute():
        raise UnsafeArtifactPathError(f"Refusing unsafe relative path {relative!r}.")
    windows = PureWindowsPath(relative)
    if windows.is_absolute() or windows.drive or windows.root:
        raise UnsafeArtifactPathError(f"Refusing unsafe relative path {relative!r}.")
    raw_parts = relative.split("/")
    if any(part in ("", ".", "..") for part in raw_parts):
        raise UnsafeArtifactPathError(f"Refusing unsafe relative path {relative!r}.")
    declared = PurePosixPath(*raw_parts)
    if declared.is_absolute() or not declared.parts or declared.as_posix() != relative:
        raise UnsafeArtifactPathError(f"Refusing unsafe relative path {relative!r}.")
    return declared


def validate_manifest(manifest: StoredManifest, *, source: Path | str = MANIFEST_FILENAME) -> None:
    """Validate every manifest field, path, digest, and path-collision invariant."""
    if manifest.version != MANIFEST_VERSION:
        raise ArtifactIntegrityError(
            f"Manifest {source} has an unsupported version: {manifest.version!r}.", category="manifest"
        )
    validate_digest(manifest.manifest_digest, field="manifest_digest", source=source)
    if not isinstance(manifest.files, tuple):
        raise ArtifactIntegrityError(f"Manifest {source} has a malformed file list.", category="manifest")
    if not isinstance(manifest.exclusions, tuple):
        raise ArtifactIntegrityError(f"Manifest {source} has a malformed exclusion list.", category="manifest")
    exclusions: set[str] = set()
    for exclusion in manifest.exclusions:
        if not isinstance(exclusion, str) or not exclusion:
            raise ArtifactIntegrityError(
                f"Manifest {source} has a malformed exclusion entry.", category="manifest"
            )
        relative_exclusion = validate_relative_path(exclusion).as_posix()
        if relative_exclusion != exclusion or exclusion in exclusions:
            raise ArtifactIntegrityError(
                f"Manifest {source} has a duplicate or non-canonical exclusion entry {exclusion!r}.",
                category="manifest",
            )
        exclusions.add(exclusion)

    paths: set[str] = set()
    for item in manifest.files:
        if not isinstance(item, SubmissionFile):
            raise ArtifactIntegrityError(f"Manifest {source} has a malformed file entry.", category="manifest")
        relative = validate_relative_path(item.path)
        canonical = relative.as_posix()
        if canonical != item.path or canonical in paths:
            raise ArtifactIntegrityError(
                f"Manifest {source} has a duplicate or non-canonical file path {item.path!r}.",
                category="manifest",
            )
        paths.add(canonical)
        if not isinstance(item.size_bytes, int) or isinstance(item.size_bytes, bool) or item.size_bytes < 0:
            raise ArtifactIntegrityError(
                f"Manifest {source} has a file entry with an invalid size.", category="manifest"
            )
        validate_digest(item.sha256, field=f"file {item.path!r} content", source=source)

    # A manifest cannot describe a path as both a file and a directory (for
    # example ``src`` and ``src/app.py``); such entries would collide on restore.
    for canonical in paths:
        parts = PurePosixPath(canonical).parts
        for index in range(1, len(parts)):
            prefix = "/".join(parts[:index])
            if prefix in paths:
                raise ArtifactIntegrityError(
                    f"Manifest {source} has path-colliding entries {prefix!r} and {canonical!r}.",
                    category="manifest",
                )
    if compute_manifest_digest(manifest.files) != manifest.manifest_digest:
        raise ArtifactIntegrityError(
            "Artifact manifest digest does not match its recorded file set.", category="manifest"
        )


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
            raise ArtifactIntegrityError(f"Manifest {source} is not valid JSON: {exc}.", category="manifest") from exc
        if not isinstance(parsed, dict):
            raise ArtifactIntegrityError(f"Manifest {source} must be a JSON object.", category="manifest")

        version = parsed.get("version")
        digest = parsed.get("manifest_digest")
        raw_files = parsed.get("files")
        raw_exclusions = parsed.get("exclusions", [])
        if version != MANIFEST_VERSION:
            raise ArtifactIntegrityError(
                f"Manifest {source} has an unsupported version: {version!r}.", category="manifest"
            )
        if not isinstance(digest, str) or not digest:
            raise ArtifactIntegrityError(f"Manifest {source} is missing a manifest digest.", category="manifest")
        validate_digest(digest, field="manifest_digest", source=source)
        if not isinstance(raw_files, list):
            raise ArtifactIntegrityError(f"Manifest {source} is missing its file list.", category="manifest")
        if not isinstance(raw_exclusions, list):
            raise ArtifactIntegrityError(f"Manifest {source} has a malformed exclusion list.", category="manifest")
        if any(not isinstance(item, str) or not item for item in raw_exclusions):
            raise ArtifactIntegrityError(
                f"Manifest {source} has a malformed exclusion entry.", category="manifest"
            )

        files = tuple(_parse_file(entry, source=source) for entry in raw_files)
        manifest = cls(
            manifest_digest=digest,
            files=files,
            exclusions=tuple(raw_exclusions),
        )
        validate_manifest(manifest, source=source)
        return manifest


def write_manifest(directory: Path, manifest: StoredManifest) -> None:
    """Write ``manifest`` into ``directory``."""
    validate_manifest(manifest)
    directory.mkdir(parents=True, exist_ok=True)
    (directory / MANIFEST_FILENAME).write_text(manifest.to_json(), encoding="utf-8")


def read_manifest(directory: Path) -> StoredManifest:
    """Read and parse the manifest stored in ``directory``."""
    if directory.is_symlink():
        raise UnsafeArtifactPathError(f"Artifact directory {directory} is a symlink, which is not permitted.")
    path = directory / MANIFEST_FILENAME
    if path.is_symlink():
        raise UnsafeArtifactPathError(f"Artifact manifest {path} is a symlink, which is not permitted.")
    if path.exists() and not path.is_file():
        raise UnsafeArtifactPathError(f"Artifact manifest {path} is not a regular file.")
    try:
        text = path.read_text(encoding="utf-8")
    except UnicodeDecodeError as exc:
        raise ArtifactIntegrityError(
            f"Artifact manifest {path} is not valid UTF-8: {exc}.", category="manifest"
        ) from exc
    except OSError as exc:
        raise ArtifactIntegrityError(f"Cannot read artifact manifest {path}: {exc}.", category="missing") from exc
    return StoredManifest.from_json(text, source=path)


def _parse_file(entry: object, *, source: Path) -> SubmissionFile:
    if not isinstance(entry, dict):
        raise ArtifactIntegrityError(f"Manifest {source} has a malformed file entry.", category="manifest")
    path = entry.get("path")
    size = entry.get("size_bytes")
    sha = entry.get("sha256")
    if not isinstance(path, str) or not path:
        raise ArtifactIntegrityError(f"Manifest {source} has a file entry with no path.", category="manifest")
    relative = validate_relative_path(path)
    if not isinstance(size, int) or isinstance(size, bool) or size < 0:
        raise ArtifactIntegrityError(
            f"Manifest {source} has a file entry with an invalid size.", category="manifest"
        )
    if not isinstance(sha, str) or not sha:
        raise ArtifactIntegrityError(
            f"Manifest {source} has a file entry with no content hash.", category="manifest"
        )
    validate_digest(sha, field=f"file {path!r} content", source=source)
    return SubmissionFile(path=relative.as_posix(), size_bytes=size, sha256=sha)


__all__ = [
    "CONTENT_DIRNAME",
    "MANIFEST_FILENAME",
    "MANIFEST_VERSION",
    "StoredManifest",
    "read_manifest",
    "validate_digest",
    "validate_manifest",
    "validate_relative_path",
    "write_manifest",
]
