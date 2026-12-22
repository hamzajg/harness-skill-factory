# Hint ladder

Use these hints only after trying the exercise by hand. Each level gives a little more guidance without removing the counting work.

## Level 1: Conceptual nudge

- A loop line runs once for every item or iteration that visits it.
- For nested loops, fix the outer value first and count the inner loop for that value, then add the results.
- For the halving loop, write down the value of `n` before each iteration until the condition becomes false.

## Level 2: Guided step

- Snippet A: match the number of iterations to the number of items in `values`.
- Snippet B: add `0 + 1 + 2 + ... + (n - 1)`. Compare that sum with `n * (n - 1) / 2`.
- Snippet C: each step divides `n` by 2 using integer floor division. Ask how many divisions by 2 take `n` down to 1.

## Level 3: Checkpoint

- If `n` doubles, a count proportional to `n` doubles, a count proportional to `n^2` grows about four times, and a count proportional to `log2(n)` grows by about one step.
- Use your formulas to check both `n = 4` and `n = 8` before submitting.
- If your Snippet B count grows faster than your Snippet A count, that is expected; if it is not, recheck your arithmetic.
