# Mutability, Identity & Aliasing Traps

The module `starter/solution.py` contains three small pieces of code with Python object-model defects.

## Defects

1. `add_item(item, items=[])` is expected to return a new list that contains the existing items followed by `item`. The default argument is shared between calls.
2. `clone_grid(grid)` is expected to return an independent copy of a list of rows. Today, changing a row in the copy also changes the original.
3. `EventLog` is expected to keep one independent event list per instance. Today, instances share the same class-level list.

## Your work

1. Read `starter/solution.py` and `tests/test_solution.py`.
2. Reproduce the failures with `python -m pytest -q`.
3. Fix the defects while keeping the function and class signatures.
4. Create `explanation.md` explaining:
   - Why a mutable default argument is shared across calls.
   - The difference between a shallow copy and independent nested lists.
   - Why a class attribute is shared by instances and how an instance attribute fixes it.
   - How identity (`is`) and equality (`==`) help you check aliasing.

## Constraints

- Do not change the names or signatures of `add_item`, `clone_grid`, `EventLog`, `EventLog.add`, or `EventLog.snapshot`.
- Do not mutate the caller's list in `add_item`.
- Do not import `copy` or another module; fix the logic directly.
