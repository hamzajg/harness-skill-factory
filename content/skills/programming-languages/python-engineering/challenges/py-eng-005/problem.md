# Foundations Bridge: Predict Identity and Mutation

This bridge exercise checks one foundation before the object-model debugging challenge: predicting what Python does when names point to objects, objects are changed in place, or names are rebound. Predict each result by hand first.

## Worked example

```python
a = [1]
b = [1]
print(a == b, a is b)
```

This prints `True False`: the two lists have equal values, but they are two separate list objects.

## Snippets

### Snippet 1: aliasing

```python
a = [1, 2]
b = a
b.append(3)
print(a)
```

### Snippet 2: a new outer list

```python
a = [1, 2]
b = list(a)
b.append(3)
print(a)
```

### Snippet 3: rebinding a string

```python
x = "hi"
y = x
y += "!"
print(x)
```

### Snippet 4: shallow copy of nested lists

```python
a = [[0]]
b = a.copy()
b[0].append(1)
print(a)
```

### Snippet 5: equality versus identity

```python
a = [1, 2]
b = [1, 2]
print(a == b, a is b)
```

### Snippet 6: mutating versus rebinding a parameter

```python
def change(values):
    values.append(3)

def replace(values):
    values = [9]

numbers = [1, 2]
change(numbers)
replace(numbers)
print(numbers)
```

## Your work

Create `predictions.md`. For each snippet:

1. Write the exact predicted output.
2. Say whether any two names refer to the same object, where that is relevant.
3. Explain the result in one or two sentences using the words identity, mutation, mutability, shallow copy, or rebinding as appropriate.

For Snippet 5, state the values of both `a == b` and `a is b`.

## Constraints

- Do not run the snippets to fill in the predictions.
- Do not assume that `y += "!"` changes the string object that `x` refers to.
- Keep the explanations tied to the object model rather than only saying "lists are tricky".

## Self-check

Before submitting, verify that:

- you can explain why changing a list through one name changes every name aliasing that list;
- you can explain why two equal lists can still be different objects;
- your answers for Snippets 3 and 6 distinguish mutating an object from rebinding a name.
