# Task format

Each case is `[[argument values], expected]`. Use 1–6 distinct lowercase Python names. Every row must have the same types in the same positions. Use integers up to 64 bits in magnitude, booleans or short ASCII labels (letters, digits, spaces, underscore, dot, hyphen). Each group takes 2–32 cases. Keep the public task to one printable ASCII line under 501 characters. Paths, URLs and several secret-like patterns are blocked.

## Formula, label parser or rewrite

```json
{
  "task": "Return 1 for a yes label ignoring case and surrounding spaces, otherwise 0.",
  "args": ["label"],
  "examples": [[["yes"], 1], [["no"], 0]],
  "hidden": [[[" YES "], 1], [["yesterday"], 0]]
}
```

Only `task`, `args` and `examples` go into the user message. The runner checks every case with a fresh set of local variables. A function body can have up to eight simple assignments followed by one return, within 1,024 ASCII characters. Use a new lowercase name for each assignment. Single expressions up to 512 characters still work.

```python
key = label.strip().lower()
return 1 if key == "yes" else 0
```

The checker supports integer arithmetic (+, -, *, //, %), simple comparisons, conditional expressions, abs, two-argument min and max, strip and lower. Membership tests can use literal label tuples such as `key in ('on', 'enabled')`. Imports, loops, general containers and arbitrary calls are rejected. Review every step before using a draft, even if all examples pass.

## Boundary cases

```json
{
  "kind": "tests",
  "task": "Clamp integer n to the inclusive interval from 1 to 100.",
  "args": ["n"],
  "examples": [[[33], 33], [[105], 100]]
}
```

Expect 4–8 fresh cases. The runner checks structure, types and uniqueness. Verify the answers yourself, including endpoints and off-by-one cases. Translate accepted data into the project's existing test style.
