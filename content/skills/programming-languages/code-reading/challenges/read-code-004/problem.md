# Match Fragments to Growth Rates

This challenge prepares you for Complexity Detective. For each fragment, choose a growth label and prove it with a count. The labels can repeat, and one label may not be used. Use the language tabs to view the same fragment in Python, Java, C#, or JavaScript.

Labels: `O(1)`, `O(n)`, `O(n^2)`, `O(log n)`.

## Fragment A

```python
def get_first(values):
    return values[0]
```

```java
static int getFirst(int[] values) {
    return values[0];
}
```

```csharp
static int GetFirst(int[] values)
{
    return values[0];
}
```

```javascript
function getFirst(values) {
    return values[0];
}
```

## Fragment B

```python
def total_of(values):
    total = 0
    for value in values:
        total += value
    return total
```

```java
static int totalOf(int[] values) {
    int total = 0;
    for (int value : values) {
        total += value;
    }
    return total;
}
```

```csharp
static int TotalOf(int[] values)
{
    int total = 0;
    foreach (int value in values)
    {
        total += value;
    }
    return total;
}
```

```javascript
function totalOf(values) {
    let total = 0;
    for (const value of values) {
        total += value;
    }
    return total;
}
```

## Fragment C

```python
def contains_duplicate(values):
    for i in range(len(values)):
        for j in range(i + 1, len(values)):
            if values[i] == values[j]:
                return True
    return False
```

```java
static boolean containsDuplicate(int[] values) {
    for (int i = 0; i < values.length; i++) {
        for (int j = i + 1; j < values.length; j++) {
            if (values[i] == values[j]) {
                return true;
            }
        }
    }
    return false;
}
```

```csharp
static bool ContainsDuplicate(int[] values)
{
    for (int i = 0; i < values.Length; i++)
    {
        for (int j = i + 1; j < values.Length; j++)
        {
            if (values[i] == values[j])
            {
                return true;
            }
        }
    }
    return false;
}
```

```javascript
function containsDuplicate(values) {
    for (let i = 0; i < values.length; i++) {
        for (let j = i + 1; j < values.length; j++) {
            if (values[i] === values[j]) {
                return true;
            }
        }
    }
    return false;
}
```

## Fragment D

```python
def halve_count(n):
    steps = 0
    while n > 1:
        n = n // 2
        steps += 1
    return steps
```

```java
static int halveCount(int n) {
    int steps = 0;
    while (n > 1) {
        n = n / 2;
        steps += 1;
    }
    return steps;
}
```

```csharp
static int HalveCount(int n)
{
    int steps = 0;
    while (n > 1)
    {
        n = n / 2;
        steps += 1;
    }
    return steps;
}
```

```javascript
function halveCount(n) {
    let steps = 0;
    while (n > 1) {
        n = Math.floor(n / 2);
        steps += 1;
    }
    return steps;
}
```

## Fragment E

```python
def count_matches(values, target):
    count = 0
    for value in values:
        if value == target:
            count += 1
    return count
```

```java
static int countMatches(int[] values, int target) {
    int count = 0;
    for (int value : values) {
        if (value == target) {
            count += 1;
        }
    }
    return count;
}
```

```csharp
static int CountMatches(int[] values, int target)
{
    int count = 0;
    foreach (int value in values)
    {
        if (value == target)
        {
            count += 1;
        }
    }
    return count;
}
```

```javascript
function countMatches(values, target) {
    let count = 0;
    for (const value of values) {
        if (value === target) {
            count += 1;
        }
    }
    return count;
}
```

## Your work

Create `growth.md`. For each fragment:

1. Give the growth label for the worst case.
2. State the dominant operation and count it in terms of `n`.
3. Say what happens to the work when `n` doubles from 8 to 16.
4. For Fragment C, explain why the early `return true` can make some inputs faster but does not change the worst case.

At the end, write a short assumptions section. Include that you treat indexing and comparisons as constant-time operations, and that `n` is the number of items in the list or array.

## Constraints

- Classify the worst case for every fragment.
- Do not use a benchmark or timing to justify a label.
- Give a count or dominant operation for every label.

## Completion

The challenge is complete when `growth.md` gives a justified label for all five fragments, covers the early return in Fragment C, and states the assumptions.