# Hint ladder

Use these hints only after classifying the fragments yourself. They progress from conceptual guidance to a partial checkpoint.

## Level 1: Conceptual nudge

- Identify the loop structure first: no loop, one loop, nested loops, or a loop that shrinks the problem size by a constant factor.
- Classify the worst case and back it up with the dominant operation count.
- Labels may repeat; some labels describe the same slowest operation.

## Level 2: Guided step

- Fragment A does one constant-time operation.
- Fragment B visits every item once; Fragment E also visits every item once with a conditional increment.
- Fragment C has a nested loop over pairs; its worst case happens when no duplicate is found.
- Fragment D divides `n` by 2 each iteration, so its loop count relates to the number of halvings of `n`.

## Level 3: Checkpoint

- For Fragment C, explain why the early `return true` can speed up some inputs without changing the worst-case label.
- State what happens to the work when `n` doubles from 8 to 16.
- Include the assumptions section: `n` is the list size and indexing and comparisons are constant-time.
