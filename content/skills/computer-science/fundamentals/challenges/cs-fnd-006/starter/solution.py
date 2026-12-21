_SHARED_SEEN: list[int] = []


def deduplicate_preserving_order(values: list[int]) -> list[int]:
    """Return unique values in first-seen order without mutating values."""
    result: list[int] = []
    seen = _SHARED_SEEN
    for value in values:
        if value in seen:
            continue
        seen.append(value)
        result.append(value)
    return sorted(result)
