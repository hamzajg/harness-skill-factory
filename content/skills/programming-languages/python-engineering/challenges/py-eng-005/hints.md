# Hint ladder

Use these hints only after making your own predictions. They move from a conceptual reminder to a partial checkpoint.

## Level 1: Conceptual nudge

- A name points to an object. Assignment binds a name to an object; it does not copy the object unless you explicitly copy.
- `==` compares values; `is` compares whether two names point to the same object.
- Mutating an object changes that object in place, so every name pointing to it sees the change. Rebinding a name simply points that name at a different object.

## Level 2: Guided step

- Snippet 1: ask whether `b = a` creates a new list or points `b` at the existing list.
- Snippets 2 and 4: `list(a)` and `a.copy()` create a new outer list, but ask whether nested objects inside it are copied.
- Snippet 3: strings are immutable in Python; think about what `y += "!"` does to the name `y`.
- Snippets 5 and 6: trace the function calls one at a time and note whether each function mutates an existing object or only reassigns its local parameter name.

## Level 3: Checkpoint

- If changing `b` changes `a`, the two names alias the same mutable object.
- If a name is reassigned inside a function, ask whether the caller sees a change to their original object or only a local name change.
- For Snippet 4, decide whether the inner list `[0]` is the same object in `a` and `b` before predicting the output.
