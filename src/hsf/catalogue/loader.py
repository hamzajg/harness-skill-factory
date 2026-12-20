"""Safe loading, validation, and digesting of canonical content.

All catalogue filesystem access lives here. Every declared path is resolved
relative to its owning directory and rejected when it is absolute, contains a
traversal segment, escapes the catalogue root through a symlink, or does not
exist. Nothing in this module writes to the catalogue: canonical content is
read-only from the runtime's perspective.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping, Sequence
from functools import cache
from pathlib import Path, PurePosixPath
from typing import Any, Final

import yaml
from jsonschema import Draft202012Validator
from pydantic import BaseModel
from pydantic import ValidationError as ModelValidationError

from hsf import resources
from hsf.catalogue.errors import ContentValidationError

DIGEST_VERSION: Final = "hsf-content-digest/1"
RUBRIC_DIGEST_VERSION: Final = "hsf-rubric-digest/1"

SKILLS_DIRNAME: Final = "skills"
CHALLENGES_DIRNAME: Final = "challenges"
SKILL_FILENAME: Final = "skill.yaml"
CHALLENGE_FILENAME: Final = "challenge.yaml"
SKILL_SCHEMA_FILENAME: Final = "skill.schema.json"
CHALLENGE_SCHEMA_FILENAME: Final = "challenge.schema.json"
RUBRIC_SCHEMA_FILENAME: Final = "rubric.schema.json"

_TRAVERSAL_SEGMENT: Final = ".."


def read_yaml_mapping(path: Path) -> dict[str, Any]:
    """Read ``path`` as a YAML mapping, rejecting non-mappings and parse errors."""
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise ContentValidationError(f"Cannot read {path}: {exc}.") from exc

    try:
        parsed = yaml.safe_load(text)
    except yaml.YAMLError as exc:
        raise ContentValidationError(f"{path} is not valid YAML: {exc}.") from exc

    if not isinstance(parsed, dict):
        raise ContentValidationError(f"{path} must contain a YAML mapping at the top level.")
    return parsed


def resolve_declared_file(root: Path, relative: str, *, owner: str) -> Path:
    """Resolve a declared relative path inside ``root`` or raise.

    Rejects absolute paths, empty values, traversal segments, and symlinks that
    escape ``root``. The returned path is guaranteed to be an existing file
    inside ``root``.
    """
    if not isinstance(relative, str) or not relative.strip():
        raise ContentValidationError(f"{owner} declares an empty path.")

    declared = PurePosixPath(relative)
    if declared.is_absolute() or relative.startswith("/") or relative.startswith("\\"):
        raise ContentValidationError(f"{owner} declares an absolute path {relative!r}; paths must be relative.")

    parts = declared.parts
    if not parts or any(part == _TRAVERSAL_SEGMENT for part in parts):
        raise ContentValidationError(f"{owner} declares a path that escapes its directory: {relative!r}.")

    resolved_root = root.resolve()
    resolved = (resolved_root / relative).resolve()
    if resolved != resolved_root and resolved_root not in resolved.parents:
        raise ContentValidationError(f"{owner} declares a path outside the catalogue: {relative!r}.")
    if not resolved.is_file():
        raise ContentValidationError(f"{owner} declares a missing file: {relative!r}.")
    return resolved


def validate_manifest(instance: Mapping[str, Any], schema: Mapping[str, Any], *, source: Path) -> None:
    """Validate ``instance`` against a published schema, raising on the first error."""
    validator = Draft202012Validator(schema)
    errors = sorted(validator.iter_errors(instance), key=lambda error: list(error.path))
    if not errors:
        return

    first = errors[0]
    location = "/".join(str(part) for part in first.path) or "<root>"
    title = schema.get("title", "schema")
    suffix = "" if len(errors) == 1 else f" ({len(errors) - 1} more error(s))"
    raise ContentValidationError(f"{source} does not satisfy {title}: {first.message} (at {location}){suffix}.")


def build_model[ModelT: BaseModel](model: type[ModelT], data: Mapping[str, Any], *, source: Path) -> ModelT:
    """Construct a content model, converting validation failures into catalogue errors."""
    try:
        return model.model_validate(dict(data))
    except ModelValidationError as exc:
        raise ContentValidationError(f"{source} is not a valid {model.__name__}: {exc}.") from exc


def compute_content_digest(manifest: Mapping[str, Any], files: Sequence[tuple[str, Path]]) -> str:
    """Return a stable digest over a normalized manifest and its declared files.

    The digest is order-independent for the file list, so re-declaring the same
    assets in a different order does not change it. Any change to the manifest
    or to the bytes of a declared file does change it.
    """
    hasher = hashlib.sha256()
    hasher.update(f"{DIGEST_VERSION}\n".encode())

    normalized = json.dumps(manifest, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    hasher.update(b"manifest\n")
    hasher.update(normalized.encode("utf-8"))
    hasher.update(b"\n")

    for relative, path in sorted(files, key=lambda item: item[0]):
        file_digest = hashlib.sha256(path.read_bytes()).hexdigest()
        hasher.update(f"file {relative} {file_digest}\n".encode())
    return hasher.hexdigest()


def compute_rubric_digest(path: Path) -> str:
    """Return a stable digest over a rubric file's bytes."""
    hasher = hashlib.sha256()
    hasher.update(f"{RUBRIC_DIGEST_VERSION}\n".encode())
    hasher.update(path.read_bytes())
    return hasher.hexdigest()


@cache
def _load_schema(filename: str) -> Mapping[str, Any]:
    schema_path = resources.schemas_dir() / filename
    try:
        text = schema_path.read_text(encoding="utf-8")
    except OSError as exc:
        raise ContentValidationError(f"Cannot read published schema {schema_path}: {exc}.") from exc

    schema = json.loads(text)
    if not isinstance(schema, dict):
        raise ContentValidationError(f"Published schema {schema_path} must be a JSON object.")
    return schema


def skill_schema() -> Mapping[str, Any]:
    """Return the published skill schema."""
    return _load_schema(SKILL_SCHEMA_FILENAME)


def challenge_schema() -> Mapping[str, Any]:
    """Return the published challenge schema."""
    return _load_schema(CHALLENGE_SCHEMA_FILENAME)


def rubric_schema() -> Mapping[str, Any]:
    """Return the published rubric schema."""
    return _load_schema(RUBRIC_SCHEMA_FILENAME)
