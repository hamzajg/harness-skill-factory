# Hint ladder

Use these hints only after reproducing the failures yourself. They progress from conceptual guidance to a partial checkpoint.

## Level 1: Conceptual nudge

- There are three separate defects matching three symptoms: slowness on large inputs, wrong output order, and results changing between calls.
- Look for a membership check whose cost depends on how many values have already been seen.
- Look for any state created outside the function, and for any transformation applied to the result before returning.

## Level 2: Guided step

- A list membership scan takes O(n) per item; a set gives average O(1) membership for hashable values.
- Appending values in the order first encountered preserves first-seen order without sorting.
- Find where `_SHARED_SEEN` is created relative to function calls and make the seen structure local to each call.
- A hash-based replacement performs near-linear comparisons even when the input is large.

## Level 3: Checkpoint

- Verify repeated calls with overlapping values are independent, and that `[]`, one-element, and all-duplicate inputs behave correctly.
- Check the input list is unchanged after the call.
- Explain the three root causes and why the original is O(n^2) while your fix is average O(n) time.
