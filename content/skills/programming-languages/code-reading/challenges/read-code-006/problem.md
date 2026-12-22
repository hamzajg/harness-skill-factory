# Debug from a Trace

`first_repeated(values)` in `starter/solution.py` is supposed to scan a list from left to right and return the **first value that appears more than once**. If every value is unique, it should return `None`.

The function below has a defect. Do not guess the fix: trace the code first.

```python
def first_repeated(values):
    seen = set()
    for value in values:
        seen.add(value)
        if value in seen:
            return value
    return None
```

## A failing trace

For `["a", "b", "b", "a"]`, the expected result is `"b"`.

A learner traced the first iteration:

| Line | Statement | Result |
|---:|---|---|
| 1 | `seen = set()` | `seen = {}` |
| 2 | `value = "a"` | |
| 3 | `seen.add("a")` | `seen = {"a"}` |
| 4 | `if "a" in seen:` | true |
| 5 | `return "a"` | returns `"a"` |

The trace shows the function returned before it had seen the later duplicate.

## Your work

1. Reproduce the failure with at least two inputs: one where the first value repeats later, and one where a later value is the first duplicate.
2. Record the actual result, expected result, and the first line where the trace diverges from the intended contract.
3. Fix `first_repeated` in `starter/solution.py`.
4. Write `diagnosis.md` containing:
   - your failing example and trace,
   - the first divergent line,
   - the root cause in one or two sentences,
   - the corrected trace for `["a", "b", "b", "a"]`,
   - why the fix still runs in O(n) time.

## Constraints

- Preserve the function name and signature.
- Do not mutate the input list.
- Do not change the tests.
- Make the smallest fix that satisfies the contract.

## Self-check

Before submitting, verify that:

- the first element is not returned merely because it is the first element;
- an empty list and a list with no duplicates return `None`;
- repeated values later in the list return the first value that actually repeats.
