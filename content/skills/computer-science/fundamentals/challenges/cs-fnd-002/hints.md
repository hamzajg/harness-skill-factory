# Hint ladder

Use these hints only after attempting the implementation yourself. They progress from conceptual guidance to a partial checkpoint.

## Level 1: Conceptual nudge

- A linear search inspects the sequence from left to right but still has to check each position until it finds a match.
- Return the index as soon as you find the first match; if the loop finishes without a match, return `-1`.
- The empty sequence and a missing target can share the same return path.

## Level 2: Guided step

- Use an index loop or track the position as you iterate so you can return the matching index.
- Check the candidate value against the target before moving on.
- For repeated values, returning immediately on the first match guarantees the first index.
- Best case is a match at the first position; worst case is a match at the end or no match.

## Level 3: Checkpoint

- Confirm your code does not mutate the input, call `list.index`, use `in`, or sort the list.
- Verify the tests for duplicates, either end of the list, and an empty list.
- Your explanation should connect the loop to the best/worst worst-case counts and state the auxiliary space is constant.
