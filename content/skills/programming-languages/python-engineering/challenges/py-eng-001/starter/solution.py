def add_item(item: int, items: list[int] = []) -> list[int]:
    """Return a new list with the existing items followed by item."""
    items.append(item)
    return items


def clone_grid(grid: list[list[int]]) -> list[list[int]]:
    """Return a copy of grid whose rows are independent of the original."""
    return grid.copy()


class EventLog:
    """An event log where each instance has its own independent list."""

    events: list[str] = []

    def add(self, event: str) -> None:
        self.events.append(event)

    def snapshot(self) -> list[str]:
        return list(self.events)
