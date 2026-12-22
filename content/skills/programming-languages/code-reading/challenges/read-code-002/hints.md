# Hint ladder

Use these hints only after attempting the trace by hand. They progress from conceptual guidance to a partial checkpoint.

## Level 1: Conceptual nudge

- Evaluate conditions from top to bottom and stop at the first branch that is true.
- For a loop, list the sequence of values the loop variable takes and check the loop condition before each iteration.
- A `return` inside a loop leaves the whole function immediately, so later iterations and statements do not run.

## Level 2: Guided step

- Snippet A: compare the score with each condition in order and check which branch is the first true one.
- Snippet B: say which numbers are even and how many times the `+=` line runs.
- Snippet C: write the value of `value` at the start of each iteration and stop when the `while` condition becomes false.
- Snippet D: list each item visited until the loop returns, then ask whether the final `return 0` is reachable for that input.

## Level 3: Checkpoint

- For every snippet, state the final value or return value, the number of iterations, and which lines ran or were skipped.
- Check Snippet C's iteration count by counting how many times the body executes.
- Confirm Snippet D explains why `-7` is never checked and why the final `return 0` does not run.
