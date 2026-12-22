# Hint ladder

Use these hints only after attempting the implementation yourself. They progress from conceptual guidance to a partial checkpoint.

## Level 1: Conceptual nudge

- The input is untrusted and may be any object from `json.loads`; validate it strictly before creating the domain type.
- Reject unknown fields and validate each required field with explicit rules.
- Raise `ContractError` with a message that names the specific field or field type that failed.

## Level 2: Guided step

- First check that the payload is a mapping (dict or similar) before accessing its fields.
- Validate `task_id` is a non-empty string with no leading/trailing whitespace.
- Validate `priority` is an integer from 1 to 5 inclusive; reject booleans or strings.
- Validate `tags` is a list of unique non-empty strings; convert it to a tuple before storing.
- Reject any unknown field by checking the keys against the expected set.

## Level 3: Checkpoint

- Check that `TaskSpec` is frozen and that attribute assignment fails.
- Verify that the function accepts a plain dict from `json.loads` without mutating it.
- Test with valid input, missing fields, unknown fields, wrong types, and edge cases like empty strings or out-of-range values.
- Confirm each error message names the specific field that failed and includes the value or reason.
