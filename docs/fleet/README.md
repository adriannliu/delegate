# Does a larger handoff save tokens?

This experiment extends the [single-printer benchmark](../queue/README.md) to two complete modules. Full-module handoffs are experimental. The released skill checks small helpers and test cases.

The [task](spec.txt) adds scheduling across printers, tie breaking, utilization totals and replanning after each possible printer outage. The independent scorer combines the existing 465 checks with 400 new ones. It predicts each candidate's finish by rebuilding that printer's queue from scratch.

## Groq worker comparison

**GPT-OSS 120B passed 159 fewer checks on this task.** We changed only the model ID in the two original requests, kept low reasoning effort and a 6,144-token completion limit per request, and ran the same checks on the unedited drafts. Both models finished both requests normally. Neither passed either saved unit test suite.

| Raw drafts | [20B](results.json) | [120B](worker-120b.json) |
| --- | ---: | ---: |
| Planner checks | 414/465 | 327/465 |
| Fleet checks using each model’s own planner | 268/400 | 196/400 |
| **Total** | **682/865 (78.8%)** | **523/865 (60.5%)** |
| Completed scoring within 65 seconds | No | Yes |
| Draft text tokens | 2,761 | 2,717 |
| Worker prompt tokens | 2,025 | 2,025 |
| Worker completion tokens | 3,250 | 4,071 |

The 20B count comes from the longer diagnostic run after timeout. 120B improved the duration calculation from 120 to 149 of 162 checks, but its end-time helper passed only 58 of 120, down from 120. For example, two working minutes starting at minute 1,019 should end at 1,981 after the overnight closure. The 120B draft returned 1,982.

The fleet depends on the planner. In a separate diagnostic after scoring, we paired both unchanged fleet drafts with the same verified direct planner. **120B then passed 231/400 fleet checks versus 216/400 for 20B.** Errors in one module can affect many checks downstream.

This comparison used one draft per module per model, collected at different times. The 865 checks share code and cannot establish a general model ranking. We ran no new Codex sessions, so the comparison below measures lead usage with 20B only.

## Whole-module comparison

**The assisted run used 4,679 more lead tokens (+42.7%) excluding cached input.** Both final implementations passed the 865 independent checks and both sets of seven generated unit tests. This pair missed the 30% savings target.

| Lead usage | Direct | With two drafts | Difference |
| --- | ---: | ---: | ---: |
| Uncached input | 7,894 | 12,078 | +4,184 |
| Output | 3,067 | 3,562 | +495 |
| **Uncached input + output** | **10,961** | **15,640** | **+4,679** |
| Cached input | 37,029 | 93,432 | +56,403 |
| Total including cache | 47,990 | 109,072 | +61,082 |
| Shell commands | 2 | 5 | +3 |
| Lead seconds | 70.15 | 86.47 | +16.32 |

Uncached input accounted for 89% of the increase. The lead read both drafts in full and wrote both modules again. The drafts contained 2,761 text tokens versus 1,234 in the direct implementation, counting each source file with `o200k_base` and excluding tests. Those file counts illustrate the amount of text involved. The table uses the CLI's session usage meter.

The lead reused ideas from the drafts, including priority mapping and printer selection. Only 12 of 311 nonblank draft lines matched the final code verbatim. We compared lines in order within each file using Python's `SequenceMatcher` with `autojunk=False`. Formatting changes reduce that count.

### Worker quality

The unmodified drafts failed both generated suites. They charged an extra pause at exact multiples of 250 sheets, rejected empty job lists and stepped through work intervals one by one. Fleet scheduling used availability times even when the printer was closed, and computed idle time from readiness instead of the requested start.

The raw drafts exceeded the 65-second scoring limit. With a separate 240-second diagnostic limit, the unchanged drafts passed 682 of 865 checks. Both final implementations completed within the original limit.

### Method and limits

The [task and checks](https://github.com/adriannliu/delegate/tree/70b1268/docs/fleet) were fixed before inference. Two fresh Codex CLI 0.179.0 sessions used the same public specification, test requirements, default model, low reasoning effort, isolated workspaces and four-minute limit. The CLI events did not identify the exact model build. Direct ran first. Both wrote their own tests. Independent checks ran after both sessions ended.

The assisted session received two pre-generated text files and instructions to read, review and reuse or correct them. Neither session invoked the released skill. This isolates one possible workflow for larger drafts. It excludes preparation, the cost of asking for drafts during a session and independent scoring. The lead totals include review, edits and running tests.

Two free Groq `openai/gpt-oss-20b` requests used low reasoning effort and a 6,144-token completion limit each. Both finished normally without retries or fallback. Together they used 2,025 prompt and 3,250 completion tokens in 4.213 seconds of request time, separate from lead usage. No repository source or independent checks went to Groq.

One pair cannot establish a scaling trend or a billing impact. In this run, increasing the amount drafted increased the amount reviewed without reducing the lead's output.

## Offline text comparison

What if the worker supplied exactly the final source, with no corrections? We measured the text for writing a file in a shell command versus reading a complete draft and copying it after review. The two-module control used the previous direct planner and a local fleet implementation. It passed all 865 independent checks.

| Implementation | Write directly | Read and copy | Added text |
| --- | ---: | ---: | ---: |
| Planner | 879 | 931 | 52 |
| Planner and fleet | 1,389 | 1,443 | 54 |

Counts use tiktoken's `o200k_base` encoding. Each direct file used a quoted shell heredoc. For both drafts together, the alternative counted 48 extra instruction tokens, 10 to request the files, 1,369 to read the source and 16 to copy the files. The controls assume identical code, tests and surrounding context. They omit tool framing, reasoning, model calls, corrections and session cache effects. These are text counts only. They cannot establish premium usage or billing.

## Verify locally

Run `python3 -m docs.fleet.check` from the clone to check the fixtures and recompute the session totals from the [recorded usage and scores](results.json). Counts in each check group are passed and attempted, in that order. The generated modules and transcripts are excluded. To score trusted implementations, put their directory on `PYTHONPATH` and run `python3 -m docs.fleet.check --score`. This imports and executes both modules. Never run unreviewed worker code on your host.
