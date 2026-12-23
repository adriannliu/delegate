---
name: delegate
description: Delegate synthetic Python helpers or tests with reusable examples. Includes setup and demo.
---

Check caller and reuse. Stay local unless drafting directly costs more than preparation, review and rework. Never send code, paths, logs, secrets, private data, production, financial or security logic.

Use `python3 -I` with absolute [runner](scripts/delegate.py) path. [Setup](providers.md), offline `demo` or `doctor`.

Pipe reviewed [synthetic JSON](tasks.md) via quoted stdin. Include `task`, `args`, two public `examples` and two independent `hidden` cases as `[[inputs],expected]`. Omit `hidden` for `"kind":"tests"`.

- Only with user preapproval of scope, cost, preset or custom base URL, model and count, use `run --approved TARGET MODEL N` (one task or N-element array, 1–10).
- Otherwise inspect `preview`, get approval, `send REVIEW_ID` with identical input.

Never retry or switch. Finish failures locally. Independently verify drafts and answers before use. Test integration and report gaps.
