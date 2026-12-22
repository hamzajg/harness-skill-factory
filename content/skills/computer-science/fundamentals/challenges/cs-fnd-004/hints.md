# Hint ladder

Use these hints only after attempting the implementation yourself. They progress from conceptual guidance to a partial checkpoint.

## Level 1: Conceptual nudge

- Choose a search-interval convention first, either closed `[lo, hi]` or half-open `[lo, hi)`, and keep every update consistent with it.
- State an invariant describing where the target can still be.
- When you find `target`, you are not done: you need the first occurrence, so continue searching the left side.

## Level 2: Guided step

- For duplicate runs, a match at `mid` means the answer is at `mid` or somewhere to its left, so keep it as a candidate and move the right bound left.
- A miss comparison only discards the half that cannot contain `target`.
- Check your loop condition against your interval convention so the search space always shrinks and the loop terminates.

## Level 3: Checkpoint

- Verify empty lists, single elements, all-equal values, a target below `values[0]`, and a target above `values[-1]`.
- Explain why the algorithm does not use `bisect`, `list.index`, or a linear scan, and why it does not mutate `values`.
- Your explanation should give the loop invariant, termination argument, O(log n) time, and O(1) auxiliary space.
