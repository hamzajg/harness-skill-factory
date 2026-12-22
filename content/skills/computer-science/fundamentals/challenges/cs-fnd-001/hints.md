# Hint ladder

Use these hints only after attempting your own analysis. They progress from conceptual guidance to a partial checkpoint.

## Level 1: Conceptual nudge

- Pick an input-size variable `n` for each fragment and name the dominant operation before choosing a Big O label.
- Count loop nesting and early returns from the code rather than from intuition.
- Account for auxiliary working storage separately from returned output storage.

## Level 2: Guided step

- Fragment A has a nested loop that stops early on a duplicate; compare the best case with the worst case when all values are unique.
- Fragment B makes one pass over the values; count the comparisons with an `n`-element list.
- Fragment C builds `n * n` pairs; distinguish the `n^2` output storage from the small auxiliary working storage.
- State your assumption that indexing and comparisons are constant-time operations.

## Level 3: Checkpoint

- Each fragment needs a count or dominant operation, not only a label.
- For Fragment C, check that your space answer clearly says whether output storage is included.
- Your `reflection.md` should describe a tempting but incorrect analysis and the check that caught it.
