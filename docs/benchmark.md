# Does delegation save work?

Use the same lead model, reasoning effort, code context and acceptance criteria in two fresh sessions per task. Alternate which arm runs first. Keep tool output budgets and cache treatment consistent. Prepare your checks before looking at either answer.

| Task | Acceptance checks |
| --- | --- |
| [Pages](../examples/pages.json) | Match every public and hidden case. Check an exact page boundary, zero items and an integer above floating-point precision. |
| [Labels](../examples/labels.json) | Match every case. Check a mixed-case padded string, an unknown label and a partial match. |
| [Tests](../examples/tests.json) | Derive answers independently. Count distinct, valid new cases and check how many of 0, 1, 2, 99, 100 and 101 they cover. |

1. **Direct arm.** Give the lead the task without the skill. Ask it to implement the helper or write 4–8 fresh tests. Require local verification.
2. **Delegate arm.** Give the lead the same task with Delegate enabled and one approved worker. Include the skill, preview, review, integration and verification. Count every rejection, including the cost of completing the work locally. Record when the lead skips delegation.
3. **Score both.** Use the agent's usage meter to collect total lead input and output tokens, cached tokens separately, elapsed seconds, worker usage and final correctness. Keep worker pass rate separate from final acceptance. Record any manual review time and actual charges.

Compute the relative change as `100 × (direct lead tokens − delegated lead tokens) / direct lead tokens` using totals over all paired runs. Leave it undefined if the baseline is zero or usage is missing. Report incomplete work alongside the result. For a cost comparison, account for cached rates and worker charges separately.

These examples are a smoke test. Use a larger, preselected set of representative tasks before making a savings claim. Never send real source files or internal benchmarks to a worker. The demo uses hand-written fixtures and measures only the local checker.
