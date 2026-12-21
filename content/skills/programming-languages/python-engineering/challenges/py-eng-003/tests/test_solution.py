import json
from dataclasses import FrozenInstanceError

import pytest

from starter.solution import ContractError, TaskSpec, parse_task_spec


def test_accepts_a_valid_payload():
    spec = parse_task_spec({"task_id": "task-1", "priority": 3, "tags": ["alpha", "beta"]})

    assert spec == TaskSpec("task-1", 3, ("alpha", "beta"))
    assert isinstance(spec.tags, tuple)


def test_accepts_json_loaded_payload_and_empty_tags():
    payload = json.loads('{"task_id": "task-2", "priority": 5, "tags": []}')

    spec = parse_task_spec(payload)

    assert spec == TaskSpec("task-2", 5, ())


def test_does_not_mutate_input_and_output_is_frozen():
    tags = ["alpha"]
    payload = {"task_id": "task-3", "priority": 1, "tags": tags}

    spec = parse_task_spec(payload)

    assert payload == {"task_id": "task-3", "priority": 1, "tags": ["alpha"]}
    assert tags == ["alpha"]
    with pytest.raises(FrozenInstanceError):
        spec.priority = 2  # type: ignore[misc]


def test_rejects_non_mapping_payload():
    with pytest.raises(ContractError, match="payload"):
        parse_task_spec(["not", "a", "mapping"])


def test_rejects_missing_field_and_names_it():
    with pytest.raises(ContractError, match="tags"):
        parse_task_spec({"task_id": "task-4", "priority": 2})


def test_rejects_unknown_field_and_names_it():
    with pytest.raises(ContractError, match="owner"):
        parse_task_spec({"task_id": "task-5", "priority": 2, "tags": [], "owner": "sam"})


@pytest.mark.parametrize("task_id", ["", "   ", " padded ", 123, None])
def test_rejects_invalid_task_id(task_id: object):
    with pytest.raises(ContractError, match="task_id"):
        parse_task_spec({"task_id": task_id, "priority": 2, "tags": []})


@pytest.mark.parametrize("priority", [0, 6, -1, True, False, "3", 2.0, None])
def test_rejects_invalid_priority(priority: object):
    with pytest.raises(ContractError, match="priority"):
        parse_task_spec({"task_id": "task-6", "priority": priority, "tags": []})


@pytest.mark.parametrize(
    "tags",
    [
        "not-a-list",
        ["alpha", "alpha"],
        ["alpha", ""],
        ["alpha", 3],
        ("alpha",),
        None,
    ],
)
def test_rejects_invalid_tags(tags: object):
    with pytest.raises(ContractError, match="tags"):
        parse_task_spec({"task_id": "task-7", "priority": 2, "tags": tags})
