def first_repeated(values: list[str]) -> str | None:
    """Return the first value that appears more than once, or None."""
    seen = set()
    for value in values:
        seen.add(value)
        if value in seen:
            return value
    return None
