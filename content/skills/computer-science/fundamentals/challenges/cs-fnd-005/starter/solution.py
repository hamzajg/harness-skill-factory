class LRUCache:
    """A fixed-capacity least-recently-used cache with O(1) get and put."""

    def __init__(self, capacity: int) -> None:
        raise NotImplementedError("Implement LRUCache.__init__")

    def get(self, key: int) -> int | None:
        """Return the value for key and mark it as most recently used, or None."""
        raise NotImplementedError("Implement LRUCache.get")

    def put(self, key: int, value: int) -> None:
        """Insert or update key as most recently used, evicting if needed."""
        raise NotImplementedError("Implement LRUCache.put")
