# Build a Bounded LRU Cache

Implement a fixed-capacity least-recently-used (LRU) cache in `starter/solution.py`.

## Interface

```python
class LRUCache:
    def __init__(self, capacity: int) -> None: ...
    def get(self, key: int) -> int | None: ...
    def put(self, key: int, value: int) -> None: ...
```

## Required behaviour

- `capacity` must be an integer greater than or equal to 1. Otherwise raise `ValueError`.
- `get(key)` returns the stored value, or `None` when the key is absent. A successful `get` marks the key as most recently used.
- `put(key, value)` inserts or updates the key and marks it as most recently used. Updating an existing key also refreshes its recency.
- When an insertion would exceed capacity, evict the least recently used entry first.
- Both `get` and `put` must run in O(1) average time and use O(capacity) space.

## Constraints

- Do not use `collections.OrderedDict`, `functools.lru_cache`, or third-party cache libraries.
- Do not scan the full key set on each operation.
- Preserve the class name, method names, and signatures.

## Deliverables

1. Complete `starter/solution.py`.
2. Create `explanation.md` explaining:
   - How the hash map and the ordering structure are connected.
   - Why `get` and `put` are O(1) average time.
   - How an update to an existing key changes recency without changing the cache size.
   - The space complexity in terms of capacity.

## Running the sample tests

From the challenge workspace root, run:

```bash
python -m pytest -q
```

The deterministic check that scores your submission is executed from the canonical copy in the content catalogue, not from your workspace copy.
