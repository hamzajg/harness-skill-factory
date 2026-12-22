# Hint ladder

Use these hints only after attempting the implementation yourself. They progress from conceptual guidance to a partial checkpoint.

## Level 1: Conceptual nudge

- You need two operations fast: find an entry by key and move or evict by recency.
- Consider a hash map for key-to-entry lookup and a second structure that tracks recency order.
- Every operation must update both structures consistently and stay within O(capacity) space.

## Level 2: Guided step

- A doubly linked list with sentinel head and tail nodes lets you move a node to the front, remove the tail, and insert at the front in constant time.
- Map each key to the list node that stores the key and value. On `get`, move that node to the front; on `put` for an existing key, update the value and move it to the front without adding a new node.
- On `put` for a new key when full, evict the tail node and remove its key from the map before inserting.
- Validate `capacity` in the constructor before creating state.

## Level 3: Checkpoint

- Confirm a successful `get` updates recency but a missing `get` does not, and an update to an existing key does not grow the cache.
- Check the empty-cache, capacity-one, overwrite, and eviction paths.
- Your explanation should connect the map and linked list, justify average O(1) operations, and state O(capacity) space.
