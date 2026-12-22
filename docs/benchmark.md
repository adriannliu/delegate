# Does delegation save work?

**Do obvious one-liners and short lists of test cases directly.** On three small tasks, forcing a handoff increased lead tokens by 115% including cache hits and 29% excluding them. All final answers passed. This pilot measures overhead on the examples at [4045c99](https://github.com/adriannliu/delegate/tree/4045c99). It does not establish a savings rate for larger tasks.

[See the longer print queue benchmark](queue/README.md) for a module with integration, validation and tests.

## Pilot results

Each row sums three fresh Codex sessions. Total tokens include input and output. The next column subtracts cached input once. Worker calls are separate.

| Workflow | Lead tokens | Excluding cached input | Lead time | Final tasks passed |
| --- | ---: | ---: | ---: | ---: |
| Direct | 77,605 | 13,083 | 26.57 s | 3/3 |
| Preview then finish locally | 124,365 | 16,503 | 37.59 s | 3/3 |
| Preview, replay draft, review | 166,588 | 16,854 | 43.54 s | 3/3 |

The direct runs used one verification command per task. Completed handoffs used three commands per task, adding a preview and a replay. Every extra turn counted the agent context again. Direct answers also used fewer output tokens (337 versus 610). **Neither token count measures dollar cost or subscription quota.**

Groq's `openai/gpt-oss-20b` received one live request per task, only the public fields and fixed instructions. Across those calls it reported 524 prompt and 842 completion tokens in 2.10 seconds of request time, excluding startup. Both expressions passed all 21 checks. The seven proposed tests were valid but missed 2 and 99. The worker prompt asked for boundary cases, while the lead had an explicit six-input coverage target. Both final test lists covered all six. The lead also removed a redundant zero check from the worker's pagination formula.

### Audit the pilot offline

From the repository root, run `python3 -m docs.pilot.check`. It checks the [recorded answers and usage](pilot/results.json), applies [additional cases](pilot/check.py) and recomputes the table. It makes no network requests. The CI workflow runs this check too.

### Method and limitations

- Codex CLI 0.179.0, default model with low reasoning effort, ephemeral read-only sessions, user config disabled. The CLI events did not identify the resolved model version. Each session received the full example JSON, including prewritten checks, and was asked to return a bare expression or JSON cases after local verification. The scorer reserved extra cases for final evaluation.
- The handoff prompt included the frozen skill and explicitly requested one handoff even if trivial. It used the runner's preview and check logic with a local replay of the recorded Groq response. This isolates lead usage and excludes worker latency. No draft was regenerated.
- The first six sessions alternated order by task. All three attempted handoffs stopped after preview because the offline fixture displayed the original live URL. These became the middle row. We corrected the displayed transport to `offline://recorded-draft/no-network` and repeated the three handoff sessions after the direct runs. The last row is a follow-up comparison with potential order and caching effects.
- One observation per task per workflow. Supplying prepared examples omits task construction effort. This measures answer generation and checking, without an application integration step, manual review time or measured billing. Setup and skill text have since changed.

## Run a new comparison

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
