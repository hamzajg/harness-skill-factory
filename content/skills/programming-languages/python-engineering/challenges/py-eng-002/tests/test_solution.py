from collections.abc import Iterator

from starter.solution import LogEntry, MalformedLine, parse_log_lines


def test_parses_valid_lines_with_line_numbers():
    lines = [
        "INFO 2026-01-15T08:30:00Z started service\n",
        "WARN 2026-01-15T08:31:05Z disk almost full\r\n",
    ]

    result = list(parse_log_lines(lines))

    assert result == [
        LogEntry(1, "INFO", "2026-01-15T08:30:00Z", "started service"),
        LogEntry(2, "WARN", "2026-01-15T08:31:05Z", "disk almost full"),
    ]


def test_message_preserves_internal_spaces():
    lines = ["ERROR 2026-01-15T09:00:00Z two words  and more"]

    (entry,) = parse_log_lines(lines)

    assert isinstance(entry, LogEntry)
    assert entry.message == "two words  and more"


def test_malformed_lines_are_reported_and_parsing_continues():
    lines = [
        "",
        "TRACE 2026-01-15T08:30:00Z unknown level",
        "INFO not-a-timestamp message",
        "INFO 2026-01-15T08:30:00Z",
        "INFO 2026-01-15T08:30:00Z valid after bad lines",
    ]

    result = list(parse_log_lines(lines))

    assert len(result) == 5
    assert all(isinstance(item, MalformedLine) for item in result[:4])
    assert [item.line_number for item in result[:4]] == [1, 2, 3, 4]
    assert all(item.reason for item in result[:4])
    assert result[1].raw == "TRACE 2026-01-15T08:30:00Z unknown level"
    assert result[4] == LogEntry(5, "INFO", "2026-01-15T08:30:00Z", "valid after bad lines")


def test_empty_input_yields_nothing():
    assert list(parse_log_lines([])) == []


def test_parser_is_lazy_and_does_not_read_ahead():
    consumed = 0

    def lines() -> Iterator[str]:
        nonlocal consumed
        for index in range(10):
            consumed += 1
            yield f"INFO 2026-01-15T08:30:0{index}Z message {index}"

    parser = parse_log_lines(lines())
    assert consumed == 0

    first = next(parser)
    assert isinstance(first, LogEntry)
    assert consumed == 1


def test_parser_works_with_an_infinite_stream():
    def infinite() -> Iterator[str]:
        while True:
            yield "INFO 2026-01-15T08:30:00Z repeated"

    first_three = []
    for item in parse_log_lines(infinite()):
        first_three.append(item)
        if len(first_three) == 3:
            break

    assert [item.line_number for item in first_three] == [1, 2, 3]
    assert all(isinstance(item, LogEntry) for item in first_three)
