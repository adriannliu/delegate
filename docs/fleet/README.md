# Does a larger handoff save tokens?

This experiment extends the [single-printer benchmark](../queue/README.md) to two complete modules. Full-module handoffs are experimental. The released skill checks small helpers and test cases.

The [task](spec.txt) adds scheduling across printers, tie breaking, utilization totals and replanning after each possible printer outage. The independent scorer combines the existing 465 checks with 400 new ones. It predicts each candidate's finish by rebuilding that printer's queue from scratch.

## Offline text comparison

What if the worker supplied exactly the final source, with no corrections? We measured the text for writing a file in a shell command versus reading a complete draft and copying it after review. The two-module control used the previous direct planner and a local fleet implementation. It passed all 865 independent checks.

| Implementation | Write directly | Read and copy | Added text |
| --- | ---: | ---: | ---: |
| Planner | 879 | 931 | 52 |
| Planner and fleet | 1,389 | 1,443 | 54 |

Counts use tiktoken's `o200k_base` encoding. Each direct file used a quoted shell heredoc. For both drafts together, the alternative counted 48 extra instruction tokens, 10 to request the files, 1,369 to read the source and 16 to copy the files. The controls assume identical code, tests and surrounding context. They omit tool framing, reasoning, model calls, corrections and session cache effects. These are text counts only. They cannot establish premium usage or billing.

## Live comparison design

Use fresh sessions with identical specifications, settings and test requirements. One writes both modules directly. The other reviews two pre-generated text drafts, integrates or replaces them and writes its own tests. Keep the independent checks out of both workspaces. Record incomplete attempts, worker usage and lead usage separately. Cross-run the test suites.

Compare uncached lead input plus output, then compare totals including cached input. Require matching correctness and report all failures. A single pair on a larger task can illustrate the tradeoff. Establishing a trend requires repeated pairs at several sizes.

## Verify locally

Run `python3 -m docs.fleet.check` from the clone to check the fixtures offline. To score trusted implementations, put their directory on `PYTHONPATH` and run `python3 -m docs.fleet.check --score`. This imports and executes both modules. Never run unreviewed worker code on your host.
