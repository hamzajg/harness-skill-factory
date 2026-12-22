# Foundations Bridge: Count Loop Work

This bridge exercise checks one foundation before more complex analysis: counting how many times a line runs. Work by hand, one line at a time, and write down the counts before writing formulas.

## Snippet A: one loop

```python
def count_items(values):
    total = 0
    for value in values:        # count this line
        total += 1
    return total
```

For `n = 3`, the marked loop line runs 3 times because the loop visits each of the 3 items once.

## Snippet B: nested loop

```python
def count_pairs(n):
    pairs = 0
    for i in range(n):
        for j in range(i):     # count this line
            pairs += 1
    return pairs
```

For `n = 4`, the inner loop runs 0 times when `i = 0`, 1 time when `i = 1`, 2 times when `i = 2`, and 3 times when `i = 3`.

## Snippet C: halving loop

```python
def halve_steps(n):
    steps = 0
    while n > 1:
        n = n // 2
        steps += 1             # count this line
    return steps
```

For `n = 8`, the loop runs for `8 -> 4 -> 2 -> 1`.

## Your work

Create `bridge.md` and, for each snippet:

1. State which line you are counting.
2. Show the count for `n = 4` and for `n = 8`, with the arithmetic that produced it.
3. Give a formula in `n` for the count. For Snippet C, a formula using `log` is fine.
4. In one sentence, say what happens to the count when `n` doubles.

At the end, order the three snippets from slowest-growing to fastest-growing and explain your ordering in two or three sentences.

## Constraints

- Count the marked line only.
- Assume `n >= 1` for Snippets B and C.
- Do not use timing measurements to justify a count or formula.

## Self-check

Before submitting, verify that:

- for Snippet A, the count equals the number of items in `values`;
- for Snippet B, the count matches adding the inner iteration counts one `i` at a time;
- for Snippet C, the loop stops as soon as `n` becomes 1 or less.
