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

[Install](#install) · [Choose a model](#choose-a-model) · [What leaves your machine](#what-leaves-your-machine) · [Measure it](#measure-it)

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

Set **one** provider in the shell that starts your agent. Leave it unset for demo mode. [Setup guide and key handling →](skills/delegate/providers.md)

| I have… | Run | Also needed |
| --- | --- | --- |
| [Ollama](https://ollama.com/download) | `export DELEGATE_PROVIDER=ollama` | A running server with `qwen2.5-coder:7b` or your own model |
| [Groq](https://console.groq.com/keys) | `export DELEGATE_PROVIDER=groq` | `GROQ_API_KEY` |
| [NVIDIA](https://build.nvidia.com/) | `export DELEGATE_PROVIDER=nvidia` | `NVIDIA_API_KEY` |
| Another Chat Completions server | `export DELEGATE_PROVIDER=custom` | [Base URL, model and optional local setup](skills/delegate/providers.md#other-compatible-servers) |

Override any model with `DELEGATE_MODEL`. The runner makes one request per send. It never follows redirects, retries or switches providers. **Check your plan before spending credits.** Delegate cannot verify billing or prevent a provider from charging you.

Restart your agent and try this with your selected worker.

> Use Delegate to draft boundary cases for a function that clamps an integer to 1 through 100. Show me the preview before sending. Verify each answer and explain which cases add coverage.

## What leaves your machine

| Step | Lead agent | Worker |
| --- | --- | --- |
| **Plan** | Reads the caller and decides whether the task is worth delegating. | Receives nothing. |
| **Preview** | Freezes examples and checks the exact destination and request body. | Receives nothing. |
| **Send** | Confirms the reviewed task and route still match. | Receives a fixed instruction, a public task, argument names and public examples. |
| **Review** | Checks the draft locally and tests any accepted change in context. | Has no tools or patch access through Delegate. |

The Python runner reads task JSON from stdin. It doesn't scan your project or keep a prompt log. The lead agent still has its usual permissions and data policies. The worker service receives normal request metadata and its own authentication header. A pattern filter catches some mistakes, but **anything in a public field may reach the worker**. Use synthetic examples and inspect the preview.

- **[Formulas](examples/pages.json), [label parsers](examples/labels.json) and rewrites** use a small Python expression interpreter. It checks public and hidden cases without running arbitrary Python. Keep complex code local.
- **[Boundary tests](examples/tests.json)** work across languages. Delegate checks structure and duplicate inputs. Your agent must independently verify each expected answer.

See the [skill instructions](skills/delegate/SKILL.md) and [task format](skills/delegate/tasks.md) for the exact limits.

## Measure it

Delegate reports elapsed request time and worker token counts when available. A short formula can take more lead tokens to specify and review than to write. **Net savings are unmeasured.** Use the [comparison protocol](docs/benchmark.md) to include review, rejection and rework.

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

The ID detects changes to the task and route. It is reusable and does not prove that someone approved the request.

</details>

## Contribute

Run `python3 -m unittest discover -s tests -v` from the repo root. Tests use synthetic data and need no account. For a new provider, try the custom route first. Include a small synthetic example and the failure case in your pull request. Keep keys, private prompts and real project files out of issues.

[MIT](LICENSE)
