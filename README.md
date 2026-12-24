<p align="center">
  <img src="docs/header.svg" width="100%" alt="Delegate — One draft. Local checks. Your call.">
</p>

<p align="center">
  <a href="https://github.com/adriannliu/delegate/actions/workflows/test.yml"><img src="https://github.com/adriannliu/delegate/actions/workflows/test.yml/badge.svg" alt="Tests"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-67e9c2" alt="MIT license"></a>
  <img src="https://img.shields.io/badge/python-3.9%2B-ac9bff" alt="Python 3.9 or newer">
  <img src="https://img.shields.io/badge/runtime_dependencies-0-67e9c2" alt="Zero runtime dependencies">
</p>

**Give Claude Code or Codex a second model for small coding tasks.** Your agent writes a public example, keeps the tricky cases local, and reviews the result before touching your code. Pick a local model or bring a hosted key.

[Install](#install) · [Choose a model](#choose-a-model) · [Reuse work](#reuse-work) · [What leaves your machine](#what-leaves-your-machine) · [Measure it](#measure-it)

## Install

With Python 3.9+, Git and Node.js 22+, install for both agents using the [Skills CLI](https://github.com/vercel-labs/skills). Remove either agent name if you only use one. Check for an existing skill named `delegate` first.

```sh
npx skills@1.12.2 add adriannliu/delegate -g -a claude-code codex --skill delegate -y
```

Start a fresh session. **No account or API key needed for the demo.**

| In | Try |
| --- | --- |
| Claude Code | `/delegate demo` |
| Codex | `$delegate demo` |

```text
Delegate   /   offline demo   /   two built-in drafts, no API calls
Task       How many pages do we need?
Rejected   max(1, (n + size - 1) // size)   (hidden case 1 failed, empty input)
Review     (n + size - 1) // size   (2 public + 3 hidden passed)
```

Both drafts pass the public examples. The first gives an empty result set a page it doesn't need. The hidden zero-item case catches it.

<details>
<summary>Use Git and Python only</summary>

Try the demo directly from a clone.

```sh
git clone https://github.com/adriannliu/delegate.git
cd delegate
python3 -I skills/delegate/scripts/delegate.py demo
```

To install on macOS or Linux, link the skill to one or both agents from the clone. Keep the clone in place. Skip any destination that already exists.

```sh
mkdir -p ~/.agents/skills ~/.claude/skills
for dir in ~/.agents/skills ~/.claude/skills; do
  if [ ! -e "$dir/delegate" ] && [ ! -L "$dir/delegate" ]; then
    ln -s "$PWD/skills/delegate" "$dir/delegate"
  fi
done
```

To update, run `git pull --ff-only` in the clone. To uninstall, remove only the links you created.

</details>

## Choose a model

Type `/delegate setup` in Claude Code or `$delegate setup` in Codex. Already know your provider? Add its name, for example `$delegate setup ollama`.

| Choice | What setup does |
| --- | --- |
| `ollama` | Lists candidate models on your local [Ollama](https://ollama.com/download) server. No account needed for a local model. |
| `groq` | Defaults to GPT-OSS 120B. Checks for `GROQ_API_KEY` and points you to [Groq keys](https://console.groq.com/keys) if missing. |
| `nvidia` | Checks for `NVIDIA_API_KEY` and points you to [NVIDIA](https://build.nvidia.com/) if missing. |
| `custom` | Checks settings for a [compatible Chat Completions server](skills/delegate/providers.md#other-compatible-servers). |

Your agent can use your choice in this conversation. Setup saves nothing, runs no inference and never displays key values. If you need a key, use the [one-time terminal launch](skills/delegate/providers.md#hosted--groq-or-nvidia). Keep credentials out of chat.

**Upgrading from GPT-OSS 20B?** Set `DELEGATE_MODEL=openai/gpt-oss-20b` to keep it. The [Groq default](skills/delegate/providers.md#groq-reasoning-models) changed. Paid rates differ.

**Check your plan before sending.** Each task makes at most one request. The runner never follows redirects, retries or switches providers. It cannot verify billing.

Try this once your worker is ready.

> Use Delegate to draft boundary cases for a function that clamps an integer to 1 through 100. Show me the preview before sending. Verify each answer and explain which cases add coverage.

## Reuse work

**No guide or cache required.** Both are off by default.

- **Repeating a helper?** Set `DELEGATE_CACHE` to a private directory. On an exact match, Delegate rechecks the saved draft against today's cases with zero worker requests.
- **Already have engineering guidelines?** Keep the original local. Save a few relevant, public-safe rules once. Ollama can store them with a local model. Hosted workers receive the short summary on each outgoing request.

See [reuse across sessions](skills/delegate/memory.md) for setup, storage and how to turn it off.

## What leaves your machine

| Step | Lead agent | Worker |
| --- | --- | --- |
| **Plan** | Reads the caller and decides whether the task is worth delegating. | Receives nothing. |
| **Check** | Validates the input and route. By default, preview shows the complete request before approval. | Receives nothing. |
| **Send** | Confirms the reviewed task and route still match. | On a cache miss, receives task instructions, any selected public summary, a public task, argument names and public examples. |
| **Review** | Checks the draft locally and tests any accepted change in context. | Has no tools or patch access through Delegate. |

The Python runner reads task JSON from stdin. It doesn't scan your project or keep a prompt log. It reads a style file only when explicitly configured. The lead agent still has its usual permissions and data policies. The worker service receives normal request metadata and its own authentication header. A pattern filter catches some mistakes, but **anything in a public field may reach the worker**. Use synthetic examples and inspect every public field.

- **[Formulas](examples/pages.json), [label parsers](examples/labels.json) and rewrites** can use up to eight local assignments and a return. A restricted interpreter checks public and hidden cases without executing arbitrary Python. Keep complex code local.
- **[Boundary tests](examples/tests.json)** work across languages. Delegate checks structure and duplicate inputs. Your agent must independently verify each expected answer.

The runner picks a [prompt](skills/delegate/tasks.md#prompt-selection) locally. Short integer tasks get a concise prompt, multi-step formulas get guidance on intermediate results, and label parsers get a syntax example. This requires no extra model call.

See the [skill instructions](skills/delegate/SKILL.md) and [task format](skills/delegate/tasks.md) for the exact limits.

## Measure it

**For small tasks, direct answers won.** In our [three-task pilot](docs/benchmark.md), Codex used 13,083 tokens directly versus 16,854 with a forced handoff, excluding cached input. Both passed every final check. Including cached input, totals were 77,605 and 166,588.

In the [original longer implementation with tests](docs/queue/README.md#original-two-pairs), all three draft attempts failed validation. Codex completed the work locally and used 18.4% more tokens excluding cached input. Both workflows passed the same 465 checks in each of two runs.

A [one-command follow-up](docs/queue/README.md#one-command-follow-up) used 9,528 lead tokens excluding cached input versus 10,126 direct (5.9% fewer). Both passed all 465 checks. The direct run needed a test fix, and we adjusted the checker after seeing a worker response. One pair cannot establish reliable savings.

In an experimental [two-module handoff](docs/fleet/README.md#whole-module-comparison) with Groq GPT-OSS 20B, reviewing and rewriting whole drafts used **42.7% more** lead tokens excluding cached input (15,640 vs. 10,961). Both implementations passed 865 checks. The released skill handles small helpers and test cases.

On the [same task with 120B](docs/fleet/README.md#groq-worker-comparison), the raw drafts passed 523/865 checks. The 20B drafts passed 682/865 with extra scoring time. This follow-up measured worker quality only.

At [ae13972](https://github.com/adriannliu/delegate/tree/ae13972), with three preapproved queue tasks and simulated successful drafts, one command cut [skill and CLI text](docs/benchmark.md#prompt-overhead) from 1,140 to 450 tokens. Full-session savings remain unproven.

Run `python3 -m docs.pilot.check`, `python3 -m docs.queue.check` and `python3 -m docs.fleet.check` from a clone to audit the recorded totals offline.

<details>
<summary>Run a task from the terminal</summary>

From a clone, configure your provider first. These two commands stay offline.

```sh
python3 -I skills/delegate/scripts/delegate.py doctor
python3 -I skills/delegate/scripts/delegate.py preview < examples/pages.json
```

Inspect the request. If you approve the destination and cost, replace `REVIEW_ID` with the printed ID. This command makes a real request.

```sh
python3 -I skills/delegate/scripts/delegate.py send REVIEW_ID < examples/pages.json
```

For work already authorized for this provider, scope and cost, `preview --brief` shows every public field and setting and names the fixed prompt template. Use the default full preview for approval. Both forms give the same review ID.

The ID detects changes to the task and route. It is reusable and does not prove that someone approved the request.

### Already approved?

Skip the preview turn only if the user has approved the scope, cost, destination, model and call count. Inspect each public field first. With Groq configured, the following sends **three real requests** for a reviewed JSON array of three tasks.

```sh
python3 -I skills/delegate/scripts/delegate.py run --approved groq openai/gpt-oss-120b 3 < tasks.json
```

[Preapproved work](skills/delegate/tasks.md#preapproved-work) accepts 1–10 tasks. It validates the whole batch before sending, keeps requests separate and stops at the first failure. Review every result before use.

</details>

## Contribute

Run `python3 -m unittest discover -s tests -v` from the repo root. Tests use synthetic data and need no account. For a new provider, try the custom route first. Include a small synthetic example and the failure case in your pull request. Keep keys, private prompts and real project files out of issues.

[MIT](LICENSE)
