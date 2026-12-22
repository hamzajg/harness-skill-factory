# Hint ladder

Use these hints only after attempting the implementation yourself. They progress from conceptual guidance to a partial checkpoint.

## Level 1: Conceptual nudge

- The input is an iterable that may not be a list; do not assume it is finite or small.
- The parser must be lazy: it should not read ahead or assume the input ends.
- Handle malformed lines by yielding a structured error object rather than raising an exception or skipping silently.

## Level 2: Guided step

- Use an index starting at 1 to track line numbers, incrementing after each iteration.
- Split each line by whitespace and check that there are exactly three parts.
- Validate the LEVEL against a set of allowed values and the TIMESTAMP format.
- For a valid line, yield a `LogEntry` with the parsed parts; for a malformed line, yield a `MalformedLine` with the reason.

## Level 3: Checkpoint

- Check that the parser does not read more lines than needed and that it works on an infinite stream.
- Verify that blank lines, missing fields, unknown levels, bad timestamps, and empty messages are all caught as malformed.
- Confirm that trailing line endings (`\n` or `\r\n`) are stripped from the raw line content.
- Test with a generator or iterator input to ensure the parser is truly lazy.
