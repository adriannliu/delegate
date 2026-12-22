# Choose one worker

Set variables in the environment that launches your coding agent. Restart it after changes. If you use a hosted UI, configure its execution environment. Run the bundled script with `doctor` to see the selected model and URL without making a request.

## Local · Ollama

Install [Ollama](https://ollama.com/download), start the app, and choose an installed model from `ollama list`. If you need one, [qwen2.5-coder:7b](https://ollama.com/library/qwen2.5-coder:7b) is a multi-gigabyte download via `ollama pull qwen2.5-coder:7b`.

```sh
export DELEGATE_PROVIDER=ollama
export DELEGATE_MODEL=qwen2.5-coder:7b
```

This preset uses [Ollama's compatible API](https://docs.ollama.com/api/openai-compatibility) on 127.0.0.1 port 11434 without credentials. Choose a locally installed model and check server settings if you need offline inference. A local server can itself forward requests.

## Hosted · Groq or NVIDIA

Pick **one**. Sign in to the provider, create a key and check your model access, billing settings and limits. Use your secret manager to set the named environment variable before launching the agent. Never put keys in a prompt, tracked file or shell history.

| Provider | Shell setting | Key variable | Default model |
| --- | --- | --- | --- |
| [Groq](https://console.groq.com/keys) | `export DELEGATE_PROVIDER=groq` | `GROQ_API_KEY` | `openai/gpt-oss-20b` |
| [NVIDIA](https://build.nvidia.com/) | `export DELEGATE_PROVIDER=nvidia` | `NVIDIA_API_KEY` | `meta/llama-3.3-70b-instruct` |

For a single Bash session, you can enter the key at a hidden terminal prompt. For NVIDIA substitute `NVIDIA_API_KEY` in both lines.

```bash
read -rs -p 'Groq key > ' GROQ_API_KEY
export GROQ_API_KEY
```

Override any preset with `export DELEGATE_MODEL=your-model-id`. Check [Groq limits](https://console.groq.com/docs/rate-limits), [Groq compatibility](https://console.groq.com/docs/openai) or [NVIDIA's catalog](https://docs.api.nvidia.com/nim/reference/llm-apis) for current availability. An HTTP 429 ends the attempt.

## Other compatible servers

```sh
export DELEGATE_PROVIDER=custom
export DELEGATE_BASE_URL=http://127.0.0.1:1234/v1
export DELEGATE_MODEL=your-loaded-model-id
```

Use a trusted base URL ending before `/chat/completions`. HTTP is limited to loopback. Remote HTTPS requires a dedicated `DELEGATE_API_KEY` environment variable. Loopback servers never receive a key. Never reuse credentials across endpoints. Keep endpoint configuration outside untrusted repositories.

Servers must support non-streaming Chat Completions with system and user messages, `max_tokens` and plain text in `choices[0].message.content`. Models that require a different protocol or include reasoning in that field may fail. The client sends one request with a 1,024-token output limit, a 60-second socket timeout and a 64 KiB response limit. Provider-side routing and charges remain under your account settings.
