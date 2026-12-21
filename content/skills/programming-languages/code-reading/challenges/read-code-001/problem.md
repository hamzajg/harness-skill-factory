# Trace Statements One Line at a Time

Read each of the four snippets below. For every snippet, work out what each statement does, one line at a time, before you look at the next line. Use the language tabs to view the same idea in Python, Java, C#, or JavaScript.

## Snippet A

```python
x = 3
y = x + 4
x = y * 2
```

```java
int x = 3;
int y = x + 4;
x = y * 2;
```

```csharp
int x = 3;
int y = x + 4;
x = y * 2;
```

```javascript
let x = 3;
let y = x + 4;
x = y * 2;
```

## Snippet B

```python
values = [10, 20, 30, 40]
first = values[1]
last = values[-1]
middle = values[1:3]
```

```java
int[] values = {10, 20, 30, 40};
int first = values[1];
int last = values[values.length - 1];
int[] middle = java.util.Arrays.copyOfRange(values, 1, 3);
```

```csharp
int[] values = { 10, 20, 30, 40 };
int first = values[1];
int last = values[values.Length - 1];
int[] middle = values[1..3];
```

```javascript
const values = [10, 20, 30, 40];
const first = values[1];
const last = values[values.length - 1];
const middle = values.slice(1, 3);
```

## Snippet C

```python
word = "code"
first = word[0]
tail = word[1:]
size = len(word)
```

```java
String word = "code";
char first = word.charAt(0);
String tail = word.substring(1);
int size = word.length();
```

```csharp
string word = "code";
char first = word[0];
string tail = word[1..];
int size = word.Length;
```

```javascript
const word = "code";
const first = word[0];
const tail = word.slice(1);
const size = word.length;
```

## Snippet D

```python
count = 5
count += 2
count *= 2
```

```java
int count = 5;
count += 2;
count *= 2;
```

```csharp
int count = 5;
count += 2;
count *= 2;
```

```javascript
let count = 5;
count += 2;
count *= 2;
```

## Your work

Create `trace.md`. For each snippet:

1. Make a table with one row for each line: the line number, the statement, the variable it changes, and the value of that variable after the line.
2. List the final value of every variable.
3. For Snippet B, explain the expression that gets the last item and the slice or range in the language you trace.
4. For Snippet C, explain the substring or slice expression.
5. For Snippet D, explain the difference between `count += 2` and `count *= 2`.

## Constraints

- Reason by hand first. Do not run the snippets to fill in the table.
- Write values in the style of the language you trace.

## Completion

The challenge is complete when `trace.md` shows the value after every statement for all four snippets and answers the explanation questions. The rubric checks correctness and line-by-line reasoning, not the wording style.