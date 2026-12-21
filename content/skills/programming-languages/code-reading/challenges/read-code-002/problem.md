# Follow Branches and Loops

Read each snippet below and follow it by hand. For each snippet, write down which lines run and why. Use the language tabs to view the same control flow in Python, Java, C#, or JavaScript.

## Snippet A

```python
score = 72
if score >= 90:
    grade = "A"
elif score >= 70:
    grade = "B"
else:
    grade = "C"
```

```java
int score = 72;
String grade;
if (score >= 90) {
    grade = "A";
} else if (score >= 70) {
    grade = "B";
} else {
    grade = "C";
}
```

```csharp
int score = 72;
string grade;
if (score >= 90)
{
    grade = "A";
}
else if (score >= 70)
{
    grade = "B";
}
else
{
    grade = "C";
}
```

```javascript
let score = 72;
let grade;
if (score >= 90) {
    grade = "A";
} else if (score >= 70) {
    grade = "B";
} else {
    grade = "C";
}
```

## Snippet B

```python
total = 0
for number in [1, 2, 3, 4, 5, 6]:
    if number % 2 == 0:
        total += number
```

```java
int total = 0;
for (int number : new int[]{1, 2, 3, 4, 5, 6}) {
    if (number % 2 == 0) {
        total += number;
    }
}
```

```csharp
int total = 0;
foreach (int number in new[] { 1, 2, 3, 4, 5, 6 })
{
    if (number % 2 == 0)
    {
        total += number;
    }
}
```

```javascript
let total = 0;
for (const number of [1, 2, 3, 4, 5, 6]) {
    if (number % 2 === 0) {
        total += number;
    }
}
```

## Snippet C

```python
value = 1
steps = 0
while value < 20:
    value = value * 2
    steps += 1
```

```java
int value = 1;
int steps = 0;
while (value < 20) {
    value = value * 2;
    steps += 1;
}
```

```csharp
int value = 1;
int steps = 0;
while (value < 20)
{
    value = value * 2;
    steps += 1;
}
```

```javascript
let value = 1;
let steps = 0;
while (value < 20) {
    value = value * 2;
    steps += 1;
}
```

## Snippet D

```python
def first_negative(numbers):
    for number in numbers:
        if number < 0:
            return number
    return 0

result = first_negative([4, 3, -2, -7])
```

```java
static int firstNegative(int[] numbers) {
    for (int number : numbers) {
        if (number < 0) {
            return number;
        }
    }
    return 0;
}

int result = firstNegative(new int[]{4, 3, -2, -7});
```

```csharp
static int FirstNegative(int[] numbers)
{
    foreach (int number in numbers)
    {
        if (number < 0)
        {
            return number;
        }
    }
    return 0;
}

int result = FirstNegative(new[] { 4, 3, -2, -7 });
```

```javascript
function firstNegative(numbers) {
    for (const number of numbers) {
        if (number < 0) {
            return number;
        }
    }
    return 0;
}

const result = firstNegative([4, 3, -2, -7]);
```

## Your work

Create `walkthrough.md`. For each snippet:

1. State the final value of the variable or the returned value.
2. State how many times the loop body runs, or which items the loop visits.
3. List the lines that run and the lines that are skipped.
4. Explain each condition result in one sentence.

For Snippet B, also state how many times `total += number` runs. For Snippet D, explain why `-7` is never checked and why the final `return 0` does not run.

## Constraints

- Trace by hand. Do not run the snippets to get the answers.
- State the iteration count for every loop.

## Completion

The challenge is complete when `walkthrough.md` gives the correct result, iteration counts, and executed lines for all four snippets. The rubric checks control-flow reasoning.