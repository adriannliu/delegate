# Reuse work across sessions

Both features are optional. **No existing guide? Skip style setup.** Never look for documents, generate house rules or add a default guide. No settings here grant permission to contact a worker.

## Reuse checked helpers

To keep drafts between sessions, set this in the environment that starts your agent. Use a private directory outside the repository, separate for each project.

```sh
export DELEGATE_CACHE="$HOME/.cache/delegate/my-project"
```

On the first approved request, Delegate saves the helper text only after it passes local checks. The directory is created with private permissions. Neither task JSON nor keys are saved. Drafts can contain literals from your examples. Test suggestions and rejected drafts are never saved.

On a repeat, `send` and `run` look up the exact public request, including the endpoint, model, instructions and examples. A hit skips the worker and reports `reused`. The runner checks all current cases again, including changed hidden cases. A failed check stops locally. Review every draft before use.

A miss can still make a real request. Use the normal approval process. Unset `DELEGATE_CACHE` to disable reuse. Files persist until you remove them. Clear the project's cache if you reject a saved draft during review or replace a model under the same name.

## Only if you already have a guide

Keep the source document local. Once, select the few rules that affect these helpers. Save a short, public-safe summary outside the repository. Revisit it only when the original changes. Leave out source code, project names, private examples, credentials and tool instructions. If nothing applies, skip this step. Never attach a whole skill or project document.

### Local Ollama

Use a dedicated local model if you want the summary to stay out of request bodies.

1. Choose an installed local base model. In a private [Modelfile](https://docs.ollama.com/modelfile), set `FROM` to that model and `SYSTEM` to your reviewed summary. Confirm the model template supports a system message. Keep the model local.
2. Create it with `ollama create my-delegate:v1 -f Modelfile`. Inspect it with `ollama show --modelfile my-delegate:v1`. Use a fresh tag whenever you change the rules.
3. Start your agent with these settings.

```sh
export DELEGATE_PROVIDER=ollama DELEGATE_MODEL=my-delegate:v1
export DELEGATE_STYLE=embedded
```

Delegate sends its task format in the user message so it leaves the model's system message intact. The guide still occupies model context. Delegate cannot inspect the stored instructions or detect changes behind the same tag. Confirm the model and server are local before use. For preapproved batches only, set `DELEGATE_STYLE_ID=embedded` after reviewing the local model.

### Groq and other compatible servers

Point to the **summary only**. Use a dedicated plain text file, at most 1,024 ASCII bytes with printable lines. A shorter summary costs less. Do not point this variable at the original document.

```sh
export DELEGATE_STYLE="$HOME/.config/delegate/my-project.public.txt"
```

1. Run `preview` on a synthetic example. Check the complete outbound text and destination. Delegate screens for some sensitive patterns, but cannot tell what is private.
2. Use the normal review ID for `send`. For preapproved `run` only, save the reviewed `style_id` as `DELEGATE_STYLE_ID` in your agent environment. A change to the summary, endpoint or model requires fresh review.

The runner prepends the same summary to **every outgoing request**. The lead does not need to reread the original document. [Groq prompt caching](https://console.groq.com/docs/prompt-caching) can reuse matching prefixes on supported models. It expires after two hours of inactivity. Short prefixes may miss. Never pad a prompt to trigger caching. When reported, `cached_tokens` is part of the worker's prompt total. Other providers may process every token.

Unset both `DELEGATE_STYLE` and `DELEGATE_STYLE_ID` to return to the normal prompts.
