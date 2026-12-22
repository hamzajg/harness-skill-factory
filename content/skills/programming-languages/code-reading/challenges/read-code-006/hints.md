# Hint ladder

Use these hints only after attempting your own trace. They progress from conceptual guidance to a partial checkpoint.

## Level 1: Conceptual nudge

- Compare the order of operations in the loop body with the contract: a value is a duplicate only if it was seen before the current iteration.
- Trace the first iteration explicitly and check what the condition evaluates to at that point.
- Record the expected and actual values for each line so the first divergence is obvious.

## Level 2: Guided step

- In the starter, `seen.add(value)` runs before `if value in seen`, so ask whether that condition can ever be false on the first iteration.
- Try a trace on `["a", "b", "b", "a"]` and mark the line where the function returns `"a"` instead of `"b"`.
- After moving the membership check, trace the same input again and record what `seen` contains at each step.

## Level 3: Checkpoint

- Confirm `first_repeated([])` and `first_repeated(["a", "b", "c"])` return `None`.
- Confirm `first_repeated(["a", "b", "a"]) == "a"` and `first_repeated(["a", "b", "b", "a"]) == "b"`.
- Check the input list is not mutated and the fix stays O(n) time.
- Your diagnosis should name the first divergent line and explain why inserting before checking breaks every input.
