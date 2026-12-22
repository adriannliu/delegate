"""Delegate one public task. All I/O lives in the CLI and the one-shot HTTP client."""

import argparse
import ast
import hashlib
import http.client
import json
import keyword
import operator
import os
import re
import sys
import time
from urllib.parse import urlsplit

PROVIDERS = {
    "ollama": ("http://127.0.0.1:11434/v1", "qwen2.5-coder:7b", None),
    "groq": ("https://api.groq.com/openai/v1", "openai/gpt-oss-20b", "GROQ_API_KEY"),
    "nvidia": (
        "https://integrate.api.nvidia.com/v1",
        "meta/llama-3.3-70b-instruct",
        "NVIDIA_API_KEY",
    ),
}
KEY_PAGES = {
    "groq": "https://console.groq.com/keys",
    "nvidia": "https://build.nvidia.com/",
}
MODEL_ID = re.compile(r"[A-Za-z0-9_.:/-]{1,120}")
DEMO = {
    "task": "Pages needed for n items at size items per page. Zero items need zero pages.",
    "args": ["n", "size"],
    "examples": [[[7, 3], 3], [[9, 3], 3]],
    "hidden": [[[0, 5], 0], [[1, 5], 1], [[10, 5], 2]],
}
PROMPTS = {
    "function": (
        "Return only one Python expression using the argument names. "
        "Use integers, booleans, short ASCII labels, + - * // %, comparisons, "
        "conditional expressions, abs(x), min(x,y), max(x,y), .lower(), .strip(). "
        "No markdown, definitions, explanations or comments."
    ),
    "tests": (
        "Return only a JSON array of 4 to 8 new, distinct boundary cases. "
        "Each case is [[arguments],expected]. Match the example types. "
        "Use integers, booleans or short ASCII labels. No markdown or explanations."
    ),
}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def scalar(value):
    if type(value) is int:
        return value.bit_length() <= 64
    if type(value) is str:
        return re.fullmatch(r"[a-zA-Z0-9 _.-]{0,48}", value) is not None
    return type(value) is bool


def cases(rows, arity, known=()):
    require(type(rows) is list and 2 <= len(rows) <= 32, "need 2–32 cases")
    seen = set()
    shape = None
    for row in [*known, *rows]:
        require(type(row) is list and len(row) == 2, "use [[arguments], expected]")
        args, expected = row
        require(type(args) is list and len(args) == arity, "wrong argument count")
        require(
            all(map(scalar, [*args, expected])),
            "use small integers, booleans or short labels",
        )
        types = list(map(type, [*args, expected]))
        require(shape is None or types == shape, "case types must match")
        shape = types
        require(tuple(args) not in seen, "duplicate input")
        seen.add(tuple(args))


def prepare(spec):
    require(type(spec) is dict, "expected a JSON object")
    kind = spec.get("kind", "function")
    require(type(kind) is str and kind in PROMPTS, "unknown task kind")
    fields = {"task", "args", "examples"}
    if kind == "function":
        fields.add("hidden")
    require(set(spec) - {"kind"} == fields, "check task fields and hidden cases")
    names = spec["args"]
    require(type(names) is list and 1 <= len(names) <= 6, "need 1–6 argument names")
    for name in names:
        require(
            type(name) is str
            and re.fullmatch("[a-z][a-z0-9_]{0,23}", name)
            and not keyword.iskeyword(name)
            and name not in ("abs", "min", "max"),
            "use simple Python argument names",
        )
    require(len(set(names)) == len(names), "duplicate argument name")
    cases(spec["examples"], len(names))
    if kind == "function":
        cases(spec["hidden"], len(names), spec["examples"])
    task = spec["task"]
    require(
        type(task) is str
        and 1 <= len(task) <= 500
        and task.isascii()
        and task.isprintable()
        and task.strip(),
        "use one short line of public text",
    )
    public = json.dumps({k: spec[k] for k in ("task", "args", "examples")})
    # A tripwire only. The person or agent preparing the task must review the preview.
    require(
        not re.search(
            r"https?:|[/\\@$\x60]|\b(?:password|secret|bearer|token|api[ _-]?key)\b|(?:sk-|gsk_|ghp_|nvapi-)[\w-]{8}|[\w-]{32,}",
            public,
            re.IGNORECASE,
        ),
        "possible private data or path in public fields",
    )
    return [
        {"role": "system", "content": PROMPTS[kind]},
        {"role": "user", "content": public},
    ]


BINARY = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
}
COMPARE = {
    ast.Lt: operator.lt,
    ast.LtE: operator.le,
    ast.Gt: operator.gt,
    ast.GtE: operator.ge,
    ast.Eq: operator.eq,
    ast.NotEq: operator.ne,
}


def expression(node, names):
    """Build a tiny interpreter for the allowed operations, including untaken branches."""

    def child(n):
        return expression(n, names)

    if isinstance(node, ast.Constant) and scalar(node.value):
        return lambda env: node.value
    if isinstance(node, ast.Name) and node.id in names:
        return lambda env: env[node.id]
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
        arg = child(node.operand)
        return lambda env: -arg(env)
    if isinstance(node, ast.BinOp) and type(node.op) in BINARY:
        left, right = child(node.left), child(node.right)

        def binary(env):
            a, b = left(env), right(env)
            require(type(a) is int and type(b) is int, "integer arithmetic only")
            result = BINARY[type(node.op)](a, b)
            require(scalar(result), "integer out of range")
            return result

        return binary
    if (
        isinstance(node, ast.Compare)
        and len(node.ops) == 1
        and type(node.ops[0]) in COMPARE
    ):
        left, right = child(node.left), child(node.comparators[0])
        return lambda env: COMPARE[type(node.ops[0])](left(env), right(env))
    if isinstance(node, ast.IfExp):
        test, yes, no = child(node.test), child(node.body), child(node.orelse)
        return lambda env: yes(env) if test(env) else no(env)
    if isinstance(node, ast.Call) and not node.keywords:
        if isinstance(node.func, ast.Name):
            args = [child(a) for a in node.args]
            if node.func.id == "abs" and len(args) == 1:
                return lambda env: abs(args[0](env))
            if node.func.id in ("min", "max") and len(args) == 2:
                fn = min if node.func.id == "min" else max
                return lambda env: fn(args[0](env), args[1](env))
        if isinstance(node.func, ast.Attribute) and not node.args:
            arg = child(node.func.value)
            if node.func.attr == "strip":
                return lambda env: str.strip(arg(env))
            if node.func.attr == "lower":
                return lambda env: str.lower(arg(env))
    raise ValueError("unsupported expression")


def check(spec, answer):
    require(type(answer) is str and answer.isascii(), "expected ASCII text")
    if spec.get("kind") == "tests":
        rows = json.loads(answer)
        require(type(rows) is list and 4 <= len(rows) <= 8, "need 4–8 test cases")
        cases(rows, len(spec["args"]), spec["examples"])
        return {"review_expected_values": rows}
    answer = answer.strip()
    require(
        0 < len(answer) <= 512 and answer.isprintable() and "#" not in answer,
        "expected a single expression",
    )
    try:
        tree = ast.parse(answer, mode="eval").body
        run = expression(tree, spec["args"])
        for group in ("examples", "hidden"):
            for index, (args, expected) in enumerate(spec[group], 1):
                actual = run(dict(zip(spec["args"], args)))
                require(
                    type(actual) is type(expected) and actual == expected,
                    f"{group} case {index} failed",
                )
    except (SyntaxError, TypeError, ArithmeticError, RecursionError):
        raise ValueError("invalid expression or arithmetic") from None
    return {
        "review_expression": ast.unparse(tree),
        "examples": len(spec["examples"]),
        "hidden": len(spec["hidden"]),
    }


def route(name=None):
    if name is None:
        name = os.getenv("DELEGATE_PROVIDER")
    if name == "custom":
        base, model, key = os.getenv("DELEGATE_BASE_URL", ""), "", "DELEGATE_API_KEY"
    else:
        require(
            name in PROVIDERS, "set DELEGATE_PROVIDER to ollama, groq, nvidia or custom"
        )
        base, model, key = PROVIDERS[name]
    model = os.getenv("DELEGATE_MODEL", model)
    require(MODEL_ID.fullmatch(model), "set DELEGATE_MODEL")
    url = urlsplit(base)
    local = url.hostname in ("127.0.0.1", "::1", "localhost")
    require(
        url.hostname
        and (url.scheme == "https" or (local and url.scheme == "http"))
        and url.username is None
        and not url.query
        and not url.fragment
        and re.fullmatch(r"[a-zA-Z0-9.:/\[\]_-]+", base)
        and url.port != 0,
        "use HTTPS or loopback HTTP, without credentials, query or fragment",
    )
    if name == "custom" and local:
        key = None
    return base.rstrip("/") + "/chat/completions", model, key


def ollama_models():
    conn = http.client.HTTPConnection("127.0.0.1", 11434, timeout=2)
    try:
        conn.request("GET", "/api/tags")
        response = conn.getresponse()
        require(response.status == 200, f"Ollama HTTP {response.status}")
        raw = response.read(65537)
        require(len(raw) <= 65536, "Ollama model list too large")
        data = json.loads(raw)
        require(
            isinstance(data, dict) and isinstance(data.get("models"), list),
            "invalid Ollama model list",
        )
        return [
            row["name"]
            for row in data["models"]
            if isinstance(row, dict)
            and not row.get("remote_host")
            and not row.get("remote_model")
            and isinstance(row.get("name"), str)
            and MODEL_ID.fullmatch(row["name"])
            and not row["name"].endswith((":cloud", "-cloud"))
        ]
    finally:
        conn.close()


def setup(name):
    if not name:
        print("Choose a worker with setup <provider>. No settings changed.")
        print("ollama   List models on this computer (no key)")
        for provider in KEY_PAGES:
            key = PROVIDERS[provider][2]
            state = "present" if os.getenv(key) else "missing"
            print(f"{provider:<9}{key} {state}")
        print("custom   Use a compatible Chat Completions server")
        return
    if name == "ollama":
        try:
            models = ollama_models()
        except OSError:
            print(
                "Start Ollama and run setup ollama again. https://ollama.com/download"
            )
            return
        if not models:
            print(
                "No eligible models. Choose a local model, for example "
                "ollama pull qwen2.5-coder:7b (multi-GB download)."
            )
            return
        print("Confirm a local model and use its settings for preview and send.")
        for model in models:
            print(f"DELEGATE_PROVIDER=ollama DELEGATE_MODEL={model}")
        return
    if name == "custom" and not all(
        os.getenv(k) for k in ("DELEGATE_BASE_URL", "DELEGATE_MODEL")
    ):
        print(
            "Set DELEGATE_BASE_URL and DELEGATE_MODEL in the agent environment. "
            "Remote servers also need DELEGATE_API_KEY."
        )
        return
    endpoint, model, key = route(name)
    print(f"DELEGATE_PROVIDER={name} DELEGATE_MODEL={model}")
    print(endpoint)
    if key and not os.getenv(key):
        if name in KEY_PAGES:
            print("Create a key at", KEY_PAGES[name])
        print(
            f"Set {key} outside chat and restart your agent. Check the provider's billing settings."
        )
    else:
        print("Use this provider for preview and send. Access and billing unchecked.")


def request(spec):
    messages = prepare(spec)
    endpoint, model, key = route()
    payload = {
        "model": model,
        "messages": messages,
        "max_tokens": 1024,
        "stream": False,
    }
    preview = {"endpoint": endpoint, "key_env": key, "body": payload}
    digest = hashlib.sha256(
        json.dumps([preview, spec], sort_keys=True).encode()
    ).hexdigest()[:16]
    return preview, digest


def post(preview):
    url = urlsplit(preview["endpoint"])
    headers = {"Content-Type": "application/json"}
    key = preview["key_env"]
    if key:
        value = os.getenv(key, "")
        require(
            value and value.isascii() and value.isprintable() and " " not in value,
            f"set {key} in the agent's environment",
        )
        headers["Authorization"] = "Bearer " + value
    client = (
        http.client.HTTPSConnection
        if url.scheme == "https"
        else http.client.HTTPConnection
    )
    conn = client(url.hostname, url.port, timeout=60)
    try:
        conn.request("POST", url.path, json.dumps(preview["body"]), headers)
        response = conn.getresponse()
        require(
            response.status == 200, f"HTTP {response.status}, stopped without retry"
        )
        raw = response.read(65537)
        require(len(raw) <= 65536, "response too large")
        data = json.loads(raw)
        choice = data["choices"][0]
        require(choice.get("finish_reason") in (None, "stop"), "incomplete response")
        answer = choice["message"]["content"]
        usage = data.get("usage") or {}
        tokens = {
            k: usage[k]
            for k in ("prompt_tokens", "completion_tokens")
            if type(usage.get(k)) is int and usage[k] >= 0
        }
        return answer, tokens
    except (
        KeyError,
        IndexError,
        TypeError,
        AttributeError,
        UnicodeError,
        json.JSONDecodeError,
    ):
        raise ValueError("malformed provider response") from None
    finally:
        conn.close()


def demo():
    prepare(DEMO)
    print("Delegate   /   offline demo   /   two built-in drafts, no API calls")
    print("Task       How many pages do we need?")
    for draft in ("max(1, (n + size - 1) // size)", "(n + size - 1) // size"):
        try:
            result = check(DEMO, draft)
        except ValueError as error:
            print(f"Rejected   {draft}   ({error}, empty input)")
        else:
            print(
                f"Review     {result['review_expression']}   (2 public + 3 hidden passed)"
            )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("demo", help="try two built-in drafts offline")
    commands.add_parser(
        "setup", help="choose a provider without saving credentials"
    ).add_argument("provider", nargs="?", choices=[*PROVIDERS, "custom"])
    commands.add_parser("doctor", help="check provider settings offline")
    commands.add_parser("preview", help="show outbound request for JSON on stdin")
    commands.add_parser(
        "send", help="send the reviewed task on stdin once"
    ).add_argument("id")
    args = parser.parse_args()
    if args.command == "demo":
        return demo()
    if args.command == "setup":
        return setup(args.provider)
    if args.command == "doctor":
        endpoint, model, key = route()
        print(endpoint, model)
        require(not key or os.getenv(key), f"missing {key}")
        print("Configuration present. Connectivity and billing unchecked.")
        return
    raw = sys.stdin.buffer.read(16385)
    require(len(raw) <= 16384, "task too large")
    spec = json.loads(raw)
    preview, digest = request(spec)
    if args.command == "preview":
        print(json.dumps(preview, indent=2))
        print(f"Review ID   {digest}")
        return
    require(args.id == digest, "task or provider changed, preview again")
    start = time.monotonic()
    answer, usage = post(preview)
    print(
        json.dumps(
            {"worker_usage": usage, "seconds": round(time.monotonic() - start, 2)}
        )
    )
    print(json.dumps(check(spec, answer)))


if __name__ == "__main__":
    try:
        main()
    except (OSError, http.client.HTTPException):
        sys.exit("delegate: connection failed, check the endpoint and server")
    except (json.JSONDecodeError, UnicodeError, RecursionError):
        sys.exit("delegate: invalid JSON or encoding")
    except ValueError as error:
        sys.exit(f"delegate: {error}")
