# Capstone: Design a Cache with Eviction and Invalidation

A multi-tenant configuration service reads small configuration records by key and returns them to request handlers. A shared cache is being proposed to reduce database load and meet a read latency target.

## Scenario and constraints

- The database holds approximately 2,000,000 configuration keys.
- A cached record averages 4 KB in size, with some records up to 64 KB.
- The service performs about 50,000 reads per second and a few hundred writes per second.
- The cache memory budget is 512 MB, including all metadata and data-structure overhead.
- The p99 read latency target is 5 ms when the database is healthy.
- A write to a key must not be observable through the cache for more than 2 seconds after the database commit.
- Records also expire logically after 10 minutes (TTL), even if no write occurs.
- A few hundred keys are very hot; most keys are read rarely.
- The service runs across several processes on one machine, and multiple machines may read the same keys.
- More than one process may miss on the same key at the same time.
- Operational simplicity and predictable latency matter more than maximizing hit rate.

## Your work

Create `design.md` that contains:

1. A requirements and workload model that converts the scenario into explicit assumptions, units, and constraints.
2. Capacity arithmetic showing how many average-sized records can fit in 512 MB after accounting for metadata and overhead. State the assumptions behind the arithmetic.
3. A comparison of at least three plausible designs (for example simple dictionary with periodic clearing, LRU cache, segmented or sharded LRU, LFU, or a TTL-aware composite design) across lookup, update, eviction, expiry, invalidation, concurrency, and memory overhead.
4. Your recommended design, naming the concrete data structures and how they connect. Explain the operation complexity of reads, writes, expiry, eviction, and invalidation under stated assumptions.
5. The invalidation protocol and its stale-read window. Explain how concurrent read, write, and eviction races are handled or bounded.
6. How clock skew, lazy versus eager expiry, and memory accounting affect correctness.
7. Why the chosen design is preferable for this workload despite its costs.

Create `risks.md` that contains:

1. At least five failure modes or operational risks (for example eviction storms, hot-key contention, stampedes on miss, stale reads during invalidation, unbounded metadata, clock skew, or process restart losing state).
2. A mitigation and an observability signal for each risk.
3. At least two assumptions that, if wrong, would change your recommendation.
4. A short rollout and rollback consideration for deploying the cache safely.

## Constraints

- Do not propose an unbounded cache without explaining how memory is bounded.
- Do not claim a latency or throughput number without stating the measurement or assumption behind it.
- State the conditions under which hash-based operations are expected to be O(1) average time.
- Do not rely on a single machine's clock being perfectly synchronized.

## Self-check

Before submitting, verify that:

- your capacity arithmetic is consistent with the units you chose;
- every listed failure mode has both a mitigation and a signal you could observe;
- the design explains how a write becomes visible (or stops being visible) within the 2-second requirement;
- both `design.md` and `risks.md` exist and address every numbered item.
