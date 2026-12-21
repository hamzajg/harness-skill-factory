from dataclasses import dataclass


class ContractError(ValueError):
    """Raised when untrusted input does not satisfy the TaskSpec contract."""


@dataclass(frozen=True)
class TaskSpec:
    task_id: str
    priority: int
    tags: tuple[str, ...]


def parse_task_spec(payload: object) -> TaskSpec:
    """Validate an untrusted mapping and return an immutable TaskSpec."""
    raise NotImplementedError("Implement parse_task_spec")
