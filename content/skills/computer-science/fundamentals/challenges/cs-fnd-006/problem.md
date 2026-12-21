# Debug the Slow Deduplicator

The function `deduplicate_preserving_order` in `starter/solution.py` is supposed to return the unique values from a list, in the order they first appear, without changing the input list.

It has several defects:

- It becomes very slow as the input grows.
- The output order is wrong.
- Later calls can return incorrect results because state leaks between calls.

## Your work

1. Read the starter code and the failing tests in `tests/test_solution.py`.
2. Reproduce the failures locally with `python -m pytest -q`.
3. Fix `deduplicate_preserving_order` in `starter/solution.py`.
4. Create `explanation.md` that states:
   - The root cause of each defect.
   - Why the original implementation is O(n^2) and why your version is O(n) average time.
   - Why your fix preserves first-seen order and does not share state between calls.
   - How you checked the fix without changing the required signature.

## Constraints

- Preserve the function name and signature.
- Return unique values in first-seen order, not sorted order.
- Do not mutate the input list.
- Each call must be independent; no module-level mutable state may affect later calls.
