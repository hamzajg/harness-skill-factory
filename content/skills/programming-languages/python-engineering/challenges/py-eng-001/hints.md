# Hint ladder

Use these hints only after reproducing the failures yourself. They progress from conceptual guidance to a partial checkpoint.

## Level 1: Conceptual nudge

- There are three distinct defects: a shared default argument, a shallow copy that aliases nested lists, and shared class-level state.
- A mutable default argument is created once when the function is defined and shared between all calls.
- `list.copy()` or similar methods create a new outer list but do not recursively copy nested objects.

## Level 2: Guided step

- For `add_item`, create a new list that contains the existing items followed by the new item. Avoid using the default parameter as the starting list.
- For `clone_grid`, create a new outer list and new inner lists so that changing a row in the copy does not change the original.
- For `EventLog`, move the class-level list to become an instance variable so each instance keeps its own independent list.

## Level 3: Checkpoint

- Check that `add_item([1, 2], 3)` returns `[1, 2, 3]` and that `add_item([], 1)` returns `[1]`.
- Check that changing a row in the cloned grid does not change the original grid.
- Check that different `EventLog` instances have separate event lists and that adding events to one does not affect others.
- Confirm that `id` and `==` help distinguish between two separate objects and whether two names point to the same object.
