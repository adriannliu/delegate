# Does delegation save work?

**Do obvious one-liners and short lists of test cases directly.** On three small tasks, forcing a handoff increased lead tokens by 115% including cache hits and 29% excluding them. All final answers passed. This pilot measures overhead on the examples at [4045c99](https://github.com/adriannliu/delegate/tree/4045c99). It does not establish a savings rate for larger tasks.

The [print queue follow-up](queue/README.md#one-command-follow-up) tested the one-command workflow on a module with integration, validation and tests. A single pair used 5.9% fewer lead tokens excluding cached input. The result was within the earlier direct range.

The [two-module experiment](fleet/README.md) tested handing off an entire implementation. The lead read both drafts and rewrote most of the code. It used 42.7% more tokens excluding cached input. Both implementations passed 865 independent checks.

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

## Prompt overhead

For three already approved [queue tasks](queue/examples), a single command reduced the text returned to the lead by **690 tokens (60.5%)**. This offline comparison holds the three successful drafts and worker requests constant. The actual live queue trial had no successful drafts.

| Workflow | Skill | Previews | Reviews and usage | Total |
| --- | ---: | ---: | ---: | ---: |
| [4feed3c](https://github.com/adriannliu/delegate/tree/4feed3c) · three brief previews and sends | 265 | 568 | 307 | 1,140 |
| [ae13972](https://github.com/adriannliu/delegate/tree/ae13972) · one preapproved batch | 234 | 0 | 216 | 450 |

The three task descriptions and cases alone take 479 tokens as a compact JSON array. Prefer direct work when preparing examples and checking the drafts would cost more than writing the code. These counts exclude commands, input JSON, context replay, model reasoning, integration and rework. They cannot establish total premium savings.

To reproduce offline, replace the runner's `post` in memory with a mock returning the [handwritten test bodies](../tests/test_drafts.py) in rank, duration, finish order. Use [recorded usage](queue/results.json) only to size the metadata. Fix `time.monotonic` to zero. Set `DELEGATE_PROVIDER=groq` and `DELEGATE_MODEL=openai/gpt-oss-20b` and compare `preview --brief` followed by `send` per task with one `run --approved groq openai/gpt-oss-20b 3` on the array. Count each stdout separately including trailing newlines with tiktoken's `o200k_base` and add the matching skill file once. Never run these send commands against a live provider for this measurement.

### Earlier preview measurements

Offline text counts at [4feed3c](https://github.com/adriannliu/delegate/tree/4feed3c) compared with [62118fe](https://github.com/adriannliu/delegate/tree/62118fe). Each row counts one complete `SKILL.md` plus three CLI previews. The brief format is for work already authorized. Both formats bind the review ID to the same complete request.

| Fixtures | Previous | Full preview | Brief preview |
| --- | ---: | ---: | ---: |
| Three small examples | 1,224 | 831 | 630 |
| Three print queue helpers | 1,518 | 1,056 | 833 |

For the queue, the skill shrank from 487 to 265 tokens. The three previews went from 1,031 to 791 with full text or 568 with template names. The skill now includes the essential JSON format so the lead can skip reading the separate guide for routine tasks.

Worker input text for the same three helpers went from 726 to 494 tokens. Count it separately because the preview already contains worker input. These numbers exclude chat formatting, extra context, task preparation, model completions, review and rework. Prompt quality and net savings under the new instructions remain unmeasured.

To reproduce, use `DELEGATE_PROVIDER=groq` and `DELEGATE_MODEL=openai/gpt-oss-20b`. For each JSON file in `examples/` or `docs/queue/examples/`, pipe it to `python3 -I skills/delegate/scripts/delegate.py preview` and repeat with `--brief` at `4feed3c`. Count each stdout separately, including the ID and trailing newline, using tiktoken's `o200k_base` encoding. Add the file count for the skill once per set. For worker input, sum the two decoded message content lengths in tokens from each full preview. No keys or model calls are necessary.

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
