# Hint ladder

Use these hints only after tracing each function by hand. They progress from conceptual guidance to a partial checkpoint.

## Level 1: Conceptual nudge

- For each function, trace one small example on paper before writing code.
- A function that stops early should not inspect values after the stopping point.
- A loop that divides `n` by 2 each time performs a number of iterations related to `log2(n)`.

## Level 2: Guided step

- `sum_until_negative`: loop through values, stop before adding a negative one, and return the accumulated sum.
- `halve_steps`: while `n > 1`, replace `n` with `n // 2` and increment the step count.
- `has_duplicate`: keep track of values seen so far and return `True` as soon as a repeat is found; use a set for average constant-time membership.

## Level 3: Checkpoint

- Confirm all sample tests pass with `python -m pytest -q`.
- Verify `sum_until_negative([]) == 0` and that a negative first value returns `0`.
- Verify `halve_steps(1) == 0` and `halve_steps(0) == 0`, and that `has_duplicate([]) is False`.
- Explain in `explanation.md` which line stops the sum loop, why the halving loop is logarithmic, and how duplicate membership is checked.
