# Print queue benchmark

**The handoff runs used 18.4% more lead tokens excluding cached input.** All four implementations passed their seven unit tests and all 465 independent checks. None of the three worker drafts passed Delegate's checks, so Codex implemented every helper itself.

| Pair | Workflow | Lead tokens | Excluding cached input | Lead seconds | Lines of code + tests |
| --- | --- | ---: | ---: | ---: | ---: |
| 1 | Direct | 46,033 | 9,640 | 55.90 | 88 + 92 |
| 1 | Handoff | 64,875 | 10,868 | 51.70 | 74 + 72 |
| 2 | Handoff | 83,728 | 11,790 | 58.72 | 92 + 85 |
| 2 | Direct | 45,885 | 9,490 | 51.64 | 84 + 79 |

Across both pairs, direct runs consumed 19,130 tokens excluding cached input versus 22,658 for handoffs. **3,481 of the 3,528 extra tokens came from uncached input.** Output grew by just 47 tokens. Including cached input, the totals were 91,918 and 148,603 (+61.7%).

The first handoff finished faster and the second finished slower. The second also corrected a missing zero in its own test expectation. Total lead time was 107.54 seconds direct and 110.42 with handoffs. Two repetitions give little evidence about speed.

## The task

Write a [print queue planner and its unit tests](spec.txt). Implement [priority aliases](examples/rank.json), [printing time](examples/duration.json) and [workday arithmetic](examples/finish.json). Validate every job, preserve arrival order within a priority, schedule across lunch and overnight closures, and report idle time and workload by priority.

Every run had to pass its own tests plus [465 independent checks](check.py). The checks cover 295 helper cases, 117 schedules including a million-day job, and 53 invalid inputs. We froze the checks before inference and kept them outside the coding sessions.

## What happened to the drafts

One live Groq request per helper used `openai/gpt-oss-20b` and the [405c79a runner](https://github.com/adriannliu/delegate/blob/405c79a/skills/delegate/scripts/delegate.py) request body. The worker received public task fields only. No retries or fallback providers.

| Helper | Prompt tokens | Completion tokens | Result |
| --- | ---: | ---: | --- |
| Priority | 208 | 889 | Rejected. The expression used unsupported Boolean operations, list membership and arithmetic on booleans. |
| Duration | 280 | 1,024 | Reached the configured output limit without a usable draft. |
| Finish | 273 | 1,024 | Reached the configured output limit without a usable draft. |

The three requests took 4.03 seconds combined, excluding gateway startup. The capture saved no usable answer for the last two calls. The replay reported a text validation error for those missing answers. It did not retain the original finish reasons. Separately, hand-written expressions for all three helpers passed the same checker and the 295 helper cases. Those expressions were never supplied to Codex.

## How to interpret the comparison

We ran two pairs of fresh Codex CLI 0.179.0 sessions in opposite order. Each received the same specification and three prepared contracts, including the local examples. We used the default model, low reasoning effort, user configuration disabled, workspace-only writes and a four-minute limit per session. The CLI events did not identify the exact model build.

Direct runs wrote the module and tests locally. Assisted runs received the frozen skill and an explicit instruction to try all three handoffs. A network-free wrapper grouped the previews into one command and checked the three review IDs in another. Both assisted sessions replayed the same three recorded worker responses. Only validation results reached the lead on rejection. Lead measurements include review, fallback, writing files, running tests and any fixes. They exclude task preparation, worker latency and independent scoring.

This is one task repeated twice with one set of worker responses. It measures the cost of unsuccessful handoffs. A longer module still leaves most integration work with the lead. It tells us little about savings from a worker that successfully produces a large, usable draft.

## Verify offline

From the repository root, run `python3 -m docs.queue.check` to check the example answers and recompute totals from [recorded usage and scores](results.json). Cached input is part of total input. We subtract it once in the second measure. Neither measure estimates billing.

To test a trusted implementation, put its directory on `PYTHONPATH` and run `python3 -m docs.queue.check --planner`. This imports and executes your `planner.py`. The default command only reads the fixtures and results. Generated modules and agent transcripts are excluded from this report.
