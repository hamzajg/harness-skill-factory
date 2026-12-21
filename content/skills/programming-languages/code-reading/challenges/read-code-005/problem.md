# Translate a Trace into Code

Read each description, trace a small example by hand, and then implement the function in `starter/solution.py`.

## Functions

1. `sum_until_negative(values: list[int]) -> int`

   Add the values from left to right. Stop before the first negative value. Return the sum of the values you added.

   Example: `sum_until_negative([4, 2, -1, 5])` returns `6`. The `-1` is the first negative value, so it is not added, and `5` is never read.

2. `halve_steps(n: int) -> int`

   Starting from `n`, keep replacing the number with `n // 2` until the number is `1` or less. Return how many halvings you made.

   Example: `halve_steps(8)` returns `3`, because `8 -> 4 -> 2 -> 1`.

3. `has_duplicate(values: list[int]) -> bool`

   Return `True` when any value appears at least twice. Return `False` when every value is unique or the list is empty.

   Example: `has_duplicate([1, 2, 1])` returns `True`.

## Your work

1. Read `starter/solution.py` and `tests/test_solution.py`.
2. Trace each function on one example with a table of values before writing code.
3. Implement all three functions in `starter/solution.py`.
4. Run `python -m pytest -q` and make all tests pass.
5. Create `explanation.md` that explains:
   - For `sum_until_negative`, which line stops the loop and why later values are not read.
   - For `halve_steps`, why the loop runs about `log2(n)` times.
   - For `has_duplicate`, how the function decides a value was seen before.

## Constraints

- Preserve the function names and signatures.
- Do not mutate the input list.
- Do not change the tests.

## Running the sample tests

From the challenge workspace root, run:

```bash
python -m pytest -q
```

`tests/test_solution.py` is copied into your workspace so you can read and run it. The deterministic check that scores your submission runs from the canonical copy in the content catalogue, so editing your local copy does not change the result.
