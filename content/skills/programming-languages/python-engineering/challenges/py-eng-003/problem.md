# Typed Contract & Boundary Validator

Implement `parse_task_spec(payload: object) -> TaskSpec` in `starter/solution.py`.

`payload` is untrusted input, typically produced by `json.loads`. It must be validated and converted into the strict immutable `TaskSpec` domain type.

## Contract

`TaskSpec` has three fields:

| Field | Rule |
|---|---|
| `task_id` | A non-empty string with no leading or trailing whitespace. |
| `priority` | An integer from 1 to 5 inclusive. Booleans are not valid integers here. |
| `tags` | A list of unique non-empty strings. An empty list is valid. Stored as a tuple. |

All three fields are required. Any unknown field must be rejected. The payload must be a mapping (`dict` or another `Mapping`).

## Error contract

Raise `ContractError` (already defined in the starter) with an actionable message. The message must name the offending field when the error concerns one specific field, for example `"priority"`, `"task_id"`, `"tags"`, or an unknown field name.

## Required behaviour

- Return a `TaskSpec` whose `tags` field is a tuple.
- Do not mutate the input mapping or its lists.
- `TaskSpec` is frozen: attribute assignment must fail.
- Accept a plain `dict` from `json.loads`.

## Interface

```python
class ContractError(ValueError):
    """Raised when untrusted input does not satisfy the TaskSpec contract."""

@dataclass(frozen=True)
class TaskSpec:
    task_id: str
    priority: int
    tags: tuple[str, ...]

def parse_task_spec(payload: object) -> TaskSpec:
    ...
```

Do not change the class declarations or the function signature.

## Deliverables

1. Complete `starter/solution.py`.
2. Create `explanation.md` explaining your validation order, how errors stay actionable, and why immutable types are useful at boundaries.
