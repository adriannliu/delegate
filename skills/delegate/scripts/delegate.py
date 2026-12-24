"""Draft public tasks with one worker request per task."""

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
import tempfile
import time
from pathlib import Path
from urllib.parse import urlsplit

PROVIDERS = {
    "ollama": ("http://127.0.0.1:11434/v1", "qwen2.5-coder:7b", None),
    "groq": ("https://api.groq.com/openai/v1", "openai/gpt-oss-120b", "GROQ_API_KEY"),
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
    "simple": (
        "Prefer one Python expression. Integer + - * // %, single comparisons, "
        "x if c else y, abs or binary min/max. Or use up to 8 fresh lowercase assignments then return."
    ),
    "numeric": (
        "Python body only. Up to 8 new lowercase assignments, one per line, then return. "
        "Only integer + - * // %, single comparisons, x if c else y, abs or binary min/max. "
        "No boolean arithmetic or markdown. Check boundaries."
    ),
    "labels": (
        "Python body only. Use .strip(), .lower(), equality or literal tuples. "
        "No lists, dicts, boolean operators or markdown. Example:\ns = word.strip().lower()\n"
        "return 1 if s in ('yes','y') else 0"
    ),
    "function": (
        "Python body only. Up to 8 new lowercase assignments, one per line, then return. "
        "Use only arguments, locals, small integers, booleans, short ASCII labels, integer + - * // %, "
        "single comparisons, x if c else y, abs(x), min(x,y), max(x,y), .strip(), .lower() "
        "and membership in literal label tuples. No comments, markdown, boolean operators or boolean arithmetic. "
        "Example:\ns = word.strip().lower()\nreturn 1 if s in ('yes','y') else 0"
    ),
    "tests": (
        "JSON array only. Give 4–8 new boundary cases as [[arguments],expected]. "
        "Use distinct inputs and match example types. Use integers, booleans or short ASCII labels."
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


def valid_name(name):
    return (
        type(name) is str
        and re.fullmatch("[a-z][a-z0-9_]{0,23}", name)
        and not keyword.iskeyword(name)
        and name not in ("abs", "min", "max")
    )


def template_for(spec):
    # Select only from validated public fields. Case types match across all rows.
    if spec.get("kind") == "tests":
        return "tests"
    args, expected = spec["examples"][0]
    if len(args) == 1 and type(args[0]) is str:
        return "labels"
    if any(type(x) is str for x in [*args, expected]):
        return "function"
    if (
        len(args) <= 2
        and len(spec["task"]) <= 120
        and all(type(x) is int for x in args)
    ):
        return "simple"
    return "numeric"


def check_public(public):
    # A tripwire only. The person or agent preparing the task must inspect all public fields.
    require(
        not re.search(
            r"https?:|[/\\@$\x60]|\b(?:password|secret|bearer|token|api[ _-]?key)\b|(?:sk-|gsk_|ghp_|nvapi-)[\w-]{8}|[\w-]{32,}",
            public,
            re.IGNORECASE,
        ),
        "possible private data or path in public fields",
    )


def prepare(spec):
    require(type(spec) is dict, "expected a JSON object")
    kind = spec.get("kind", "function")
    require(kind in ("function", "tests"), "unknown task kind")
    fields = {"task", "args", "examples"}
    if kind == "function":
        fields.add("hidden")
    require(set(spec) - {"kind"} == fields, "check task fields and hidden cases")
    names = spec["args"]
    require(type(names) is list and 1 <= len(names) <= 6, "need 1–6 argument names")
    for name in names:
        require(valid_name(name), "use simple Python argument names")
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
    public = json.dumps(
        {k: spec[k] for k in ("task", "args", "examples")}, separators=(",", ":")
    )
    check_public(public)
    return [
        {"role": "system", "content": PROMPTS[template_for(spec)]},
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
    if (
        isinstance(node, ast.Compare)
        and len(node.ops) == 1
        and isinstance(node.ops[0], ast.In)
    ):
        labels = node.comparators[0]
        require(
            isinstance(labels, ast.Tuple)
            and all(
                isinstance(item, ast.Constant)
                and type(item.value) is str
                and scalar(item.value)
                for item in labels.elts
            ),
            "membership requires literal labels",
        )
        arg = child(node.left)
        values = tuple(item.value for item in labels.elts)
        return lambda env: arg(env) in values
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


def function_body(answer, args):
    require(
        len(answer) <= 1024
        and answer.replace("\n", "").isprintable()
        and "#" not in answer
        and ";" not in answer,
        "invalid function body",
    )
    tree = ast.parse(answer)
    if len(tree.body) == 1 and isinstance(tree.body[0], ast.FunctionDef):
        # Discard only a plain wrapper. The same interpreter checks the entire body.
        fn = tree.body[0]
        require(
            not fn.decorator_list
            and not getattr(fn, "type_params", ())
            and fn.returns is None
            and ast.unparse(fn.args) == ", ".join(args)
            and isinstance(fn.body[-1], ast.Return),
            "expected a plain function with the specified arguments",
        )
        tree.body = fn.body
    require(1 <= len(tree.body) <= 9, "expected up to eight assignments and a result")
    *steps, result = tree.body
    if isinstance(result, ast.Expr) and not steps:
        require(len(answer) <= 512, "expression too long")
        return (
            "review_expression",
            ast.unparse(result.value),
            expression(result.value, args),
        )
    require(
        isinstance(result, ast.Return) and result.value is not None,
        "expected a final return",
    )

    names = set(args)
    assignments = []
    for step in steps:
        require(
            isinstance(step, ast.Assign)
            and len(step.targets) == 1
            and isinstance(step.targets[0], ast.Name),
            "expected a simple assignment",
        )
        name = step.targets[0].id
        require(valid_name(name) and name not in names, "expected a new local name")
        assignments.append((name, expression(step.value, names)))
        names.add(name)
    final = expression(result.value, names)

    def run(env):
        for name, compute in assignments:
            env[name] = compute(env)
        return final(env)

    return "review_body", ast.unparse(tree), run


def check(spec, answer):
    require(type(answer) is str and answer.strip(), "missing draft text")
    require(answer.isascii(), "expected ASCII text")
    if spec.get("kind") == "tests":
        rows = json.loads(answer)
        require(type(rows) is list and 4 <= len(rows) <= 8, "need 4–8 test cases")
        cases(rows, len(spec["args"]), spec["examples"])
        return {"review_expected_values": rows}
    try:
        field, draft, run = function_body(answer.strip(), spec["args"])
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
        field: draft,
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


def read_text(path, limit):
    require(path.is_absolute() and path.is_file(), "expected an absolute file path")
    with path.open("rb") as f:
        data = f.read(limit + 1)
    require(len(data) <= limit, "file too large")
    require(data.isascii(), "expected ASCII text")
    return data.decode("ascii").strip()


def request(spec):
    messages = prepare(spec)
    endpoint, model, key = route()
    payload = {
        "model": model,
        "messages": messages,
        "stream": False,
    }
    if os.getenv("DELEGATE_PROVIDER") == "groq" and model in (
        "openai/gpt-oss-20b",
        "openai/gpt-oss-120b",
    ):
        # Reasoning and visible output share the completion budget.
        payload.update(max_completion_tokens=4096, reasoning_effort="low")
    else:
        payload["max_tokens"] = 1024
    preview = {"endpoint": endpoint, "key_env": key, "body": payload}
    style = os.getenv("DELEGATE_STYLE")
    if style == "embedded":
        require(
            os.getenv("DELEGATE_PROVIDER") == "ollama" and os.getenv("DELEGATE_MODEL"),
            "embedded style requires an explicit Ollama model",
        )
        # A system message here would replace Ollama's Modelfile SYSTEM.
        instruction = messages.pop(0)["content"]
        messages[0]["content"] = instruction + "\n" + messages[0]["content"]
        preview["style_id"] = "embedded"
    elif style:
        guide = read_text(Path(style), 1024)
        require(guide and guide.replace("\n", "").isprintable(), "invalid style text")
        check_public(guide)
        messages[0]["content"] = guide + "\n\n" + messages[0]["content"]
        preview["style_id"] = hashlib.sha256(
            json.dumps([endpoint, model, guide]).encode()
        ).hexdigest()[:16]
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
        reason = choice.get("finish_reason")
        require(reason != "length", "worker reached its token limit, draft discarded")
        require(reason in (None, "stop"), "incomplete response")
        answer = choice["message"]["content"]
        usage = data.get("usage") or {}
        tokens = {
            k: usage[k]
            for k in ("prompt_tokens", "completion_tokens")
            if type(usage.get(k)) is int and usage[k] >= 0
        }
        details = usage.get("prompt_tokens_details")
        if isinstance(details, dict):
            cached = details.get("cached_tokens")
            if type(cached) is int and 0 < cached <= tokens.get("prompt_tokens", 0):
                tokens["cached_tokens"] = cached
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


def fetch(spec, preview):
    directory = os.getenv("DELEGATE_CACHE")
    path = None
    if directory and spec.get("kind") != "tests":
        root = Path(directory)
        require(root.is_absolute(), "use an absolute cache directory")
        root.mkdir(mode=0o700, parents=True, exist_ok=True)
        info = root.stat()
        require(
            not root.is_symlink()
            and not info.st_mode & 0o077
            and (not hasattr(os, "getuid") or info.st_uid == os.getuid()),
            "use a private cache directory",
        )
        # Only the outbound request selects a draft. Recheck every hidden case locally.
        key = hashlib.sha256(json.dumps(preview, sort_keys=True).encode()).hexdigest()
        path = root / key
        require(not path.is_symlink(), "invalid cache entry")
        if path.exists():
            return (
                read_text(path, 1024),
                {"reused": 1, "prompt_tokens": 0, "completion_tokens": 0},
                None,
            )
    answer, usage = post(preview)
    return answer, usage, path


def review(spec, answer, path):
    result = check(spec, answer)
    if path:
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
            f.write(answer.strip().encode("ascii"))
        os.replace(f.name, path)
    return result


def unique_fields(pairs):
    obj = dict(pairs)
    require(len(obj) == len(pairs), "duplicate JSON field")
    return obj


def run_approved(spec, approval):
    tasks = spec if isinstance(spec, list) else [spec]
    target, model, count = approval
    require(
        1 <= len(tasks) <= 10 and str(len(tasks)) == count,
        "expected the approved number of tasks (1–10)",
    )

    # Freeze and check the entire batch before the first possible charge.
    requests = [request(task)[0] for task in tasks]
    provider = os.environ["DELEGATE_PROVIDER"]
    seen = set()
    for preview in requests:
        body = preview["body"]
        destination = (
            provider
            if provider in PROVIDERS
            else preview["endpoint"].removesuffix("/chat/completions")
        )
        require(
            (destination, body["model"]) == (target, model),
            "unapproved destination or model",
        )
        require(
            preview.get("style_id") == os.getenv("DELEGATE_STYLE_ID"),
            "style changed, preview and approve the style ID first",
        )
        public = body["messages"][-1]["content"]
        require(public not in seen, "duplicate public task")
        seen.add(public)

    start = time.monotonic()
    usage = []
    checked = 0
    try:
        for task, preview in zip(tasks, requests):
            answer, tokens, path = fetch(task, preview)
            usage.append(tokens)
            result = review(task, answer, path)
            result.pop("examples", None)
            result.pop("hidden", None)
            print(json.dumps(result, separators=(",", ":")), flush=True)
            checked += 1
    finally:
        summary = {"checked": checked, "seconds": round(time.monotonic() - start, 2)}
        for key in ("reused", "cached_tokens"):
            total = sum(item.get(key, 0) for item in usage)
            if total:
                summary[key] = total
        if len(usage) == len(tasks):
            for key in ("prompt_tokens", "completion_tokens"):
                if all(key in item for item in usage):
                    summary[key] = sum(item[key] for item in usage)
        print(json.dumps(summary, separators=(",", ":")), flush=True)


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
    commands.add_parser(
        "preview", help="show outbound request for JSON on stdin"
    ).add_argument(
        "--brief",
        action="store_true",
        help="name the fixed template and show all variable fields",
    )
    commands.add_parser(
        "send", help="send the reviewed task on stdin once"
    ).add_argument("id")
    commands.add_parser(
        "run",
        allow_abbrev=False,
        help="send already authorized synthetic tasks once each",
    ).add_argument(
        "--approved",
        required=True,
        nargs=3,
        metavar=("TARGET", "MODEL", "CALLS"),
        help="approved preset or custom base URL, model ID and exact task count",
    )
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
    spec = json.loads(raw, object_pairs_hook=unique_fields)
    if args.command == "run":
        return run_approved(spec, args.approved)
    preview, digest = request(spec)
    if args.command == "preview":
        if args.brief:
            body = preview["body"]
            messages = body.pop("messages")
            template = template_for(spec)
            public = messages[-1]["content"]
            if len(messages) == 1:
                public = public.removeprefix(PROMPTS[template] + "\n")
            elif "style_id" in preview:
                body["style"] = messages[0]["content"].removesuffix(
                    "\n\n" + PROMPTS[template]
                )
            body.update(template=template, public=json.loads(public))
        print(json.dumps(preview, separators=(",", ":")))
        print(f"Review ID   {digest}")
        return
    require(args.id == digest, "task or provider changed, preview again")
    start = time.monotonic()
    answer, usage, path = fetch(spec, preview)
    print(
        json.dumps(
            {"worker_usage": usage, "seconds": round(time.monotonic() - start, 2)}
        )
    )
    print(json.dumps(review(spec, answer, path)))


if __name__ == "__main__":
    try:
        main()
    except (FileNotFoundError, PermissionError, FileExistsError, NotADirectoryError):
        sys.exit("delegate: check file paths and permissions")
    except (OSError, http.client.HTTPException):
        sys.exit("delegate: connection failed, check the endpoint and server")
    except (json.JSONDecodeError, UnicodeError, RecursionError):
        sys.exit("delegate: invalid JSON or encoding")
    except ValueError as error:
        sys.exit(f"delegate: {error}")
