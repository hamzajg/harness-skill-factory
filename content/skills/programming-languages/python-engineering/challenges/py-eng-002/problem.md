# Lazy Streaming Log Parser

Implement `parse_log_lines(lines: Iterable[str]) -> Iterator[LogEntry | MalformedLine]` in `starter/solution.py`.

## Input format

Each line is expected to have three parts separated by whitespace:

```text
LEVEL TIMESTAMP MESSAGE
```

- `LEVEL` is one of `DEBUG`, `INFO`, `WARN`, or `ERROR`.
- `TIMESTAMP` has the form `YYYY-MM-DDTHH:MM:SSZ`, for example `2026-01-15T08:30:00Z`.
- `MESSAGE` is the non-empty remainder of the line after the timestamp. It may contain spaces.

## Required behaviour

- For a valid line, yield a `LogEntry` with the 1-based line number, level, timestamp, and message.
- For a malformed line, yield a `MalformedLine` with the 1-based line number, the raw line, and a non-empty reason. Do not raise an exception.
- Blank lines, missing fields, unknown levels, bad timestamps, and empty messages are malformed.
- Trailing `\n` and `\r\n` line endings are not part of the raw line.
- The parser must be lazy: it must not read lines before they are needed, and it must work on input streams with no end.

## Interface

```python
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
    ...
```

Do not change the data types or the function signature.

## Deliverables

1. Complete `starter/solution.py`.
2. Create `explanation.md` explaining why the implementation is lazy, how memory use stays bounded, and how malformed lines are reported.

## Running the sample tests

From the challenge workspace root, run:

```bash
python -m pytest -q
```
