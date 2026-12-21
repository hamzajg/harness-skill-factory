# Count the Operations

Counting is the first step before Big O. In each snippet, pick the marked line, count how many times it runs, and then describe the count with a formula in `n`. Use the language tabs to view the same loop structure in Python, Java, C#, or JavaScript.

## Snippet A

```python
def count_seen(values):
    total = 0
    for value in values:       # count this line
        total += 1
    return total
```

```java
static int countSeen(int[] values) {
    int total = 0;
    for (int value : values) {
        total += 1;             // count this line
    }
    return total;
}
```

```csharp
static int CountSeen(int[] values)
{
    int total = 0;
    foreach (int value in values)
    {
        total += 1;             // count this line
    }
    return total;
}
```

```javascript
function countSeen(values) {
    let total = 0;
    for (const value of values) {
        total += 1;             // count this line
    }
    return total;
}
```

## Snippet B

```python
def count_pairs(n):
    pairs = 0
    for i in range(n):
        for j in range(i):
            pairs += 1         # count this line
    return pairs
```

```java
static int countPairs(int n) {
    int pairs = 0;
    for (int i = 0; i < n; i++) {
        for (int j = 0; j < i; j++) {
            pairs += 1;         // count this line
        }
    }
    return pairs;
}
```

```csharp
static int CountPairs(int n)
{
    int pairs = 0;
    for (int i = 0; i < n; i++)
    {
        for (int j = 0; j < i; j++)
        {
            pairs += 1;         // count this line
        }
    }
    return pairs;
}
```

```javascript
function countPairs(n) {
    let pairs = 0;
    for (let i = 0; i < n; i++) {
        for (let j = 0; j < i; j++) {
            pairs += 1;         // count this line
        }
    }
    return pairs;
}
```

## Snippet C

```python
def two_scans(n):
    steps = 0
    for i in range(n):
        steps += 1             # count this line
    for j in range(n):
        steps += 1             # count this line
    return steps
```

```java
static int twoScans(int n) {
    int steps = 0;
    for (int i = 0; i < n; i++) {
        steps += 1;             // count this line
    }
    for (int j = 0; j < n; j++) {
        steps += 1;             // count this line
    }
    return steps;
}
```

```csharp
static int TwoScans(int n)
{
    int steps = 0;
    for (int i = 0; i < n; i++)
    {
        steps += 1;             // count this line
    }
    for (int j = 0; j < n; j++)
    {
        steps += 1;             // count this line
    }
    return steps;
}
```

```javascript
function twoScans(n) {
    let steps = 0;
    for (let i = 0; i < n; i++) {
        steps += 1;             // count this line
    }
    for (let j = 0; j < n; j++) {
        steps += 1;             // count this line
    }
    return steps;
}
```

## Snippet D

```python
def halve_steps(n):
    steps = 0
    while n > 1:
        n = n // 2
        steps += 1             # count this line
    return steps
```

```java
static int halveSteps(int n) {
    int steps = 0;
    while (n > 1) {
        n = n / 2;
        steps += 1;             // count this line
    }
    return steps;
}
```

```csharp
static int HalveSteps(int n)
{
    int steps = 0;
    while (n > 1)
    {
        n = n / 2;
        steps += 1;             // count this line
    }
    return steps;
}
```

```javascript
function halveSteps(n) {
    let steps = 0;
    while (n > 1) {
        n = Math.floor(n / 2);
        steps += 1;             // count this line
    }
    return steps;
}
```

## Your work

Create `counts.md`. For each snippet:

1. State the line you count.
2. Show the count for `n = 4` and for `n = 8`. Explain how you got the numbers.
3. Give a formula in `n` for the count. For Snippet D, a formula using `log` is fine.
4. In one sentence, say how the count changes when `n` doubles.

For Snippet A, the input has `n` items. For Snippets B, C, and D, `n` is a non-negative integer, and you may assume `n >= 1` when it helps. In Snippet D, division follows the rules of the language you trace.

## Constraints

- Count one line or one marked group of lines, not "the whole function in general".
- Show the arithmetic for the small cases before the formula.

## Completion

The challenge is complete when `counts.md` gives the counts for `n = 4` and `n = 8` and a correct formula for all four snippets. The rubric checks whether the counts follow from the loop structure.