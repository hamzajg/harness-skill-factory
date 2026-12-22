# Hint ladder

Use these hints only after attempting the trace by hand. They progress from conceptual guidance to a partial checkpoint.

## Level 1: Conceptual nudge

- Work one line at a time: read a statement, update the value of each affected variable, then move to the next line.
- Reassignment replaces the old value; later lines use the newest value.
- When you move to a new language tab, translate the syntax but trace the same values.

## Level 2: Guided step

- For negative indexing in Python or JavaScript, `values[-1]` is the last item; Java and C# use `values[values.length - 1]` or `values[values.Length - 1]`.
- A slice or range includes the start index and excludes the end index; check each language's slice method and indexing base.
- For `count += 2` followed by `count *= 2`, apply one operation at a time and write the intermediate value.

## Level 3: Checkpoint

- Make sure every snippet has a row for each line, not only the final values.
- For Snippet B, your explanation should name the exact expression that gets the last item in the language you trace.
- For Snippet C, check that your substring expression drops the first character and keeps the rest unchanged.
- Your table should show values in the style of the language you trace.
