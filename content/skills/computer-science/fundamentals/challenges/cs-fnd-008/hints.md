# Hint ladder

Use these hints only after drafting your own design. They are ordered from a conceptual reminder to a partial checkpoint.

## Level 1: Conceptual nudge

- Start by turning the scenario into numbers: keys, bytes per record, reads per second, writes per second, memory budget, TTL, and stale-read limit.
- Separate the requirements: fast lookup, bounded memory, recency or frequency policy, time-based expiry, and explicit invalidation.
- A single structure rarely gives both fast lookup and ordering. Think about which structures can be composed and what must stay consistent between them.

## Level 2: Guided step

- Estimate usable entries by dividing 512 MB by the average record size plus an assumed per-entry overhead. Check how that compares with 2,000,000 keys.
- For recency, consider a hash map from key to node plus a doubly linked list ordered by recency. Explain what makes lookup, move-to-front, and tail eviction efficient under hash-table assumptions.
- For TTL, consider storing an expiry timestamp with each entry and either sampling or heap-based eager cleanup plus checking expiry on read.
- For invalidation, consider how a write reaches every process and machine within 2 seconds, and what happens if a read races with an eviction or an invalidation.
- For stampedes, consider what happens when many concurrent requests miss on the same hot key.

## Level 3: Checkpoint

- Your capacity arithmetic should include the hash table, linked-list nodes, keys, values, expiry timestamps, and version fields rather than only raw value bytes.
- Your risk list should connect each failure mode to a measurable signal, such as miss rate, eviction rate, expired-entry ratio, invalidation lag, or lock wait time.
- If a recommendation depends on a latency target or a hash-table operation being O(1), state the assumption and what would invalidate it.
