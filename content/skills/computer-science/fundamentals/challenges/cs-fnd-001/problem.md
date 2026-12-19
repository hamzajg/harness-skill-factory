# Complexity Detective

You are reviewing three small algorithm fragments before they are merged into a production codebase. Your task is to explain how their resource usage grows as the input grows.

## Fragment A

```python
def contains_duplicate(values):
    for i in range(len(values)):
        for j in range(i + 1, len(values)):
            if values[i] == values[j]:
                return True
    return False
```

## Fragment B

```python
def find_max(values):
    if not values:
        return None
    current_max = values[0]
    for value in values[1:]:
        if value > current_max:
            current_max = value
    return current_max
```

## Fragment C

```python
def build_pairs(values):
    pairs = []
    for left in values:
        for right in values:
            pairs.append((left, right))
    return pairs
```

## Your work

Create `analysis.md`. For each fragment, provide:

1. The input-size variable you use.
2. The dominant operation or operations.
3. Best/worst-case time complexity where the early return makes it relevant.
4. Auxiliary space complexity, distinguishing returned/output storage from auxiliary working storage.
5. A short justification. Do not provide only a Big O label.

Then create `reflection.md` describing one tempting but incorrect analysis and how you checked it.

## Constraints

- Do not run a benchmark and infer Big O from timing.
- State any assumptions (for example, treating comparisons and list indexing as constant-time operations).
- Be precise about whether output storage is included in the space analysis.

## Completion

The challenge is complete when both files exist and each fragment has a defensible analysis. The rubric evaluates reasoning and precision, not a particular wording style.
