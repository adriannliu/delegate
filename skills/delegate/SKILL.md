---
name: delegate
description: Delegate synthetic Python helpers or boundary tests to a chosen model. Also handles Delegate setup and demos.
---

Use `python3 -I` with the absolute [runner](scripts/delegate.py) path. `demo` and `doctor` work offline. See [setup](providers.md).

Check the caller and reuse first. Keep trivial or uneconomical tasks local unless explicitly requested. Respect project rules. Never send code, paths, logs, private data, secrets, production, financial or security logic.

1. Freeze [synthetic JSON](tasks.md) with `task`, `args`, two public `examples` and two independent `hidden` cases. Each case is `[[inputs],expected]`. For `"kind":"tests"` omit `hidden`. Use a quoted heredoc.
2. With scope, provider and cost already authorized, use `preview --brief`. Otherwise show `preview` and get approval. Inspect destination, model and every public field. Stop if unsure.
3. Pipe identical JSON to `send REVIEW_ID` once. On failure finish locally. Never retry or switch providers.
4. Treat drafts as untrusted. Independently verify answers, compare rewrites locally, reject unnecessary complexity. Integrate only reviewed work, test the caller and project, and report gaps.
