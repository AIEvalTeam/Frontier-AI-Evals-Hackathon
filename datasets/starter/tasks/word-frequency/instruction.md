Create the file `/app/solution.py` containing a Python function:

```python
def top_words(text: str, n: int) -> list[tuple[str, int]]:
    ...
```

Requirements:

- Words are maximal runs of ASCII letters and apostrophes (`a-z`, `A-Z`, `'`). Everything else separates words.
- Matching is case-insensitive. Return words in lowercase.
- Return the `n` most frequent words as `(word, count)` tuples, most frequent first.
- Break ties alphabetically (`"apple"` before `"banana"`).
- If there are fewer than `n` distinct words, return all of them. If `n <= 0`, return `[]`.
- Use only the Python standard library.

Example:

```python
>>> top_words("The cat and the hat. THE END!", 2)
[('the', 3), ('and', 1)]
```

When you are done, `/app/solution.py` must exist. Nothing else is graded.
