# Hint ladder

Use these hints only after attempting your own traces. They progress from conceptual reminders to a partial checkpoint without providing the complete solution.

## Level 1: Conceptual nudge

- A contiguous window from `left` through `right` inclusive contains `right - left + 1` values.
- `seen` should contain exactly the distinct values currently inside the window.
- When a duplicate enters, the left side of the window must move forward until the earlier copy of that value is no longer inside the window.

## Level 2: Guided step

- Trace the starter on `[1, 2]` and compare the printed `best` value with the length of the window.
- Trace it on `[5]` and check what `right - left` equals on that single iteration.
- Trace it on `[1, 2, 3, 2]`. When the second `2` arrives, ask which values sit to the left of the earlier `2` and whether the starter removes them.
- For the shrinking loop, count how many times `left` can advance across the entire run of the algorithm.

## Level 3: Checkpoint

- After repairing, verify `[1, 2, 3, 1, 4]` returns `4` and that the trace shows the window shrinking past values before the earlier `1`.
- Confirm the set stays in sync with the window by checking that its size equals `right - left + 1` after each iteration.
- Explain why the shrinking loop still runs in linear total time even though it can remove several values in one iteration.
- Confirm that the input list is never modified.
