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

Only `task`, `args` and `examples` leave the runner as task data. The runner checks every case with a fresh set of local variables. A function body can have up to eight simple assignments followed by one return, within 1,024 ASCII characters. Use a new lowercase name for each assignment. If a worker wraps the body in a plain function with the exact argument names and order, the checker strips the wrapper. Defaults, annotations, decorators and extra statements are rejected. Single expressions up to 512 characters still work.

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

## Prompt selection

The runner uses the public task and example types. No extra model call, difficulty field or provider change is needed.

| Task | Prompt |
| --- | --- |
| Boundary cases | `tests` requests JSON cases. |
| One string input | `labels` shows how to test membership in a tuple of labels. |
| Other tasks with string inputs or outputs | `function` covers both labels and arithmetic. |
| Up to two integer inputs, no strings, task at most 120 characters | `simple` prefers one expression and allows intermediate steps. |
| Remaining formulas | `numeric` describes named steps and boundary checks. |

Length and input types are rough estimates of difficulty. The same local checks apply to every function. Hidden cases affect the review ID and never select a prompt. Use `preview` to inspect the complete worker request.

## Preapproved work

Use `run --approved TARGET MODEL N` only after the user approves the scope, cost, destination, model and call limit. Inspect the public fields and pin any [style ID](memory.md). The flag cannot verify consent or billing. When in doubt, show `preview` and wait for approval.

- Match the configured preset (`groq`, `nvidia` or `ollama`) or supply the exact custom base URL without a trailing slash. Use the configured model ID. The arguments never change the route.
- Supply one task or a JSON array of 1–10 tasks on stdin, 16 KiB total. N must equal the task count. Duplicate fields, repeated public tasks and invalid inputs stop the entire batch before any request.
- Tasks run in order with one separate request per cache miss. The runner prints one review per checked response and a final summary with elapsed time and available token totals. A check on test cases covers structure only.
- The first error stops the batch with a nonzero exit. Earlier reviews remain visible. The failing request may have used quota. Finish remaining work locally.
