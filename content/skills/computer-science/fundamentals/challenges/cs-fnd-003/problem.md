# Choose the Right Data Structure

A small service maintains an in-memory collection of customer records. The workload is expected to have these characteristics:

- Approximately 500,000 records at peak.
- Records are retrieved frequently by a unique customer ID.
- New records are inserted throughout the day.
- Records are occasionally removed.
- The service must also support listing records in the order they were created.
- The service runs in a memory-constrained environment.
- Correctness and predictable operational behaviour matter more than choosing the theoretically fastest option for one operation.

You must recommend a data-structure approach. You may recommend one structure or a combination of structures if you explain the consistency and memory implications.

## Your work

Create `decision.md` containing:

1. At least three plausible options (for example, dynamic array/list, linked list, hash table/map, ordered map, or a composite design).
2. A comparison of lookup, insertion, deletion, ordered traversal, and memory characteristics.
3. Your recommendation and the workload assumptions behind it.
4. The main risks or operational costs of your choice.
5. An explanation of what would make you change the recommendation.

Create `assumptions.md` listing any information missing from the scenario and how each assumption affects the decision.

## Constraints

- Do not claim every operation is constant time without stating the conditions and implementation assumptions.
- Consider the need to preserve creation order alongside lookup by ID.
- Explain the trade-off of maintaining multiple indexes if you propose them.
- Do not use benchmark numbers unless you ran a reproducible benchmark and explain its limits.
