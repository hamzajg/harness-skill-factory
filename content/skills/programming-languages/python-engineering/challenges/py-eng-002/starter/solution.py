from collections.abc import Iterable, Iterator
from dataclasses import dataclass


@dataclass(frozen=True)
class LogEntry:
    line_number: int
    level: str
    timestamp: str
    message: str


@dataclass(frozen=True)
class MalformedLine:
    line_number: int
    raw: str
    reason: str


def parse_log_lines(lines: Iterable[str]) -> Iterator[LogEntry | MalformedLine]:
    """Yield LogEntry for valid log lines and MalformedLine for bad ones."""
    raise NotImplementedError("Implement parse_log_lines")
