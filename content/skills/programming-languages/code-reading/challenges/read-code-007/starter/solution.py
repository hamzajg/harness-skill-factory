def longest_unique_run(values: list[int]) -> int:
    """Return the length of the longest contiguous run of distinct values."""
    seen: set[int] = set()
    left = 0
    best = 0
    for right, value in enumerate(values):
        if value in seen:
            seen.remove(value)
            left += 1
        seen.add(value)
        best = max(best, right - left)
    return best
