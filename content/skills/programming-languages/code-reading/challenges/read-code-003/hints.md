# Hint ladder

Use these hints only after counting by hand. They progress from conceptual guidance to a partial checkpoint.

## Level 1: Conceptual nudge

- Count one marked line at a time and track how the loop bounds change.
- For a nested loop, fix the outer value and count the inner iterations for that value, then add the results.
- A halving loop divides the problem size by 2 each time, so count how many divisions are needed to reach the stopping condition.

## Level 2: Guided step

- Snippet A: one iteration per item in `values`.
- Snippet B: as `i` goes from `0` to `n - 1`, the inner loop runs `i` times; add that arithmetic series.
- Snippet C: two separate loops each run `n` times.
- Snippet D: list the values of `n` after each integer division until `n <= 1`; note that `//` and `/` differ in how Java, C#, and JavaScript handle values, so follow the language tab you trace.

## Level 3: Checkpoint

- Show the arithmetic for `n = 4` and `n = 8` before writing each formula.
- For each snippet, state what happens to the count when `n` doubles.
- Check that Snippet B grows faster than Snippet A and that Snippet D needs only about one more step when `n` doubles.
