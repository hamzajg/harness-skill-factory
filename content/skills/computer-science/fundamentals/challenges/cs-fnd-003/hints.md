# Hint ladder

Use these hints only after drafting your own recommendation. They progress from conceptual guidance to a partial checkpoint.

## Level 1: Conceptual nudge

- Separate the required operations: lookup by ID, insertion, deletion, creation-order listing, and memory.
- No single structure usually gives the best result for every operation; consider composing structures.
- If you propose a composite design, think about how its parts stay consistent when records are inserted or removed.

## Level 2: Guided step

- A hash table gives average O(1) lookup by ID but does not preserve creation order by itself.
- A linked list or ordered list preserves creation order; combining it with a hash map requires updating both structures on every insert and delete.
- An ordered map gives ordered traversal but changes the lookup and memory trade-off.
- Estimate the memory cost of multiple structures at 500,000 records, including keys and pointers or links.

## Level 3: Checkpoint

- Compare at least three plausible options across lookup, insertion, deletion, ordered traversal, and memory.
- Explain how deletion locates the node to unlink in a composite design; scanning for it would change the complexity.
- State missing information in `assumptions.md` and name concrete conditions that would change your recommendation.
