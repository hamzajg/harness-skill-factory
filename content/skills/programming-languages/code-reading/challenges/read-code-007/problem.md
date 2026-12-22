# Capstone: Trace and Repair a Sliding Window

`longest_unique_run(values)` in `starter/solution.py` is supposed to return the length of the longest contiguous run of values in which every value is distinct. For an empty list it should return `0`.

The function below has interacting defects. Do not guess the fix: trace the code first and locate the first divergence for each failure.

```python
def longest_unique_run(values):
    seen = set()
    left = 0
    best = 0
    for right, value in enumerate(values):
        if value in seen:
            seen.remove(value)
            left += 1
        seen.add(value)
        best = max(best, right - left)
    return best
```

## Observed failures

The tests in `tests/test_solution.py` fail for several kinds of input:

- an input with one value;
- an input with all distinct values;
- an input where the first repeated value is not equal to the value at the left edge;
- an input that requires dropping several values from the left before continuing;
- a performance test that checks the work grows linearly with the number of values.

## Your work

1. Read `starter/solution.py` and `tests/test_solution.py`.
2. Reproduce the failures locally with `python -m pytest -q`.
3. Choose at least three failing inputs: one that exposes the length calculation, one where a duplicate is not at the left edge, and one where several values must leave the window before the duplicate can be resolved.
4. For each chosen input, trace the current code with a table that shows `right`, `value`, `seen`, `left`, `best`, and the expected state. Record the actual result, expected result, and the first line where the trace diverges.
5. Fix `longest_unique_run` in `starter/solution.py` with the smallest correct change.
6. Write `diagnosis.md` containing:
   - your failing examples and traces,
   - the first divergent line and root cause for each defect,
   - the corrected trace for `[1, 2, 3, 1, 4]`,
   - an amortized count explaining why each value is added to and removed from the window at most once, and why the total time is O(n).
   - the worst-case space used by `seen` and the window.

## Constraints

- Preserve the function name and signature.
- Do not mutate the input list.
- Do not change the tests.
- Keep the algorithm linear in `n`; do not scan all subarrays with nested loops.
- Make the smallest fix that satisfies the contract.

## Self-check

Before submitting, verify that:

- a one-element list returns `1`;
- an all-distinct list returns its full length;
- `[1, 2, 3, 1, 4]` returns `4`, not `3` or `2`;
- the left index never passes `right`, and every value in the current window appears exactly once in `seen`.
