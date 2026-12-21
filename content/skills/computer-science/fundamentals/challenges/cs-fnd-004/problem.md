# Binary Search & Invariants

Implement `binary_search_first(values: list[int], target: int) -> int` in `starter/solution.py`.

Given a list `values` sorted in **non-decreasing** order, return the index of the **first** (leftmost) occurrence of `target`, or `-1` if `target` does not appear in `values`.

## Requirements

- Run iteratively in O(log n) time and O(1) auxiliary space.
- Do not use `bisect`, `list.index()`, or linear scanning.
- Handle empty lists, single-element lists, duplicate runs, targets smaller than `values[0]`, and targets larger than `values[-1]`.
- Do not mutate `values`.

## Deliverables

1. Complete `starter/solution.py`.
2. Write `explanation.md` stating:
   - Your search-interval convention (e.g. closed `[lo, hi]` or half-open `[lo, hi)`).
   - The exact loop invariant before each iteration.
   - Why the loop strictly shrinks the search space and terminates.
   - Time and auxiliary space complexity.
