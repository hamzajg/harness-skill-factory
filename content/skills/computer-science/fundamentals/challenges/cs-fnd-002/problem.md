# Implement Linear Search

Implement a function that searches a sequence from left to right and returns the index of the first element equal to the target.

## Required behaviour

- Return the index of the first matching element.
- Return `-1` when the target is absent.
- Return `-1` for an empty sequence.
- Do not mutate the input sequence.
- Support repeated values and values at either end of the sequence.

## Interface

```python
def linear_search(values: list[int], target: int) -> int:
    ...
```

Complete the starter file at `starter/solution.py`. Do not change the function name or signature. Tests are in `tests/test_solution.py`.

## Explanation

Create `explanation.md` and explain:

1. Why the algorithm returns the first matching index.
2. Best-case and worst-case time complexity.
3. Auxiliary space complexity.
4. Why the implementation satisfies the no-mutation requirement.

## Constraints

- Do not call `list.index`, use `in` to search, sort the input, or use a library search function.
- Do not optimize away the linear scan; the objective is to implement and reason about it.
- In Pure Craft mode, do not use AI to generate or modify the implementation.

## Running the sample tests

From the challenge workspace root, run:

```bash
python -m pytest -q
```

`pytest.ini` pins the root and test paths, so the same command works from any
working directory. `tests/test_solution.py` is copied into your workspace so you
can read and run it, but the deterministic check that scores your submission is
executed from the canonical copy in the content catalogue, not from your
workspace. Editing or deleting your local copy does not change the check result.

HSF's future `hsf test` command will use the named `python-pytest` adapter. The
initial runner is local execution, not a hardened sandbox; run only content you
trust.
