import json
import os
import subprocess
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

from skills.delegate.scripts import delegate as d

ROOT = Path(__file__).resolve().parents[1]
RUNNER = ROOT / "skills/delegate/scripts/delegate.py"


def example(name):
    return json.loads((ROOT / f"examples/{name}.json").read_text())


class Tasks(unittest.TestCase):
    def test_demo_and_examples(self):
        self.assertEqual(example("pages"), d.DEMO)
        for name in ("pages", "labels", "tests"):
            d.prepare(example(name))
        result = subprocess.run(
            [sys.executable, "-I", RUNNER, "demo"],
            env={},
            capture_output=True,
            check=True,
            text=True,
        )
        self.assertIn("Rejected", result.stdout)
        self.assertIn("3 hidden passed", result.stdout)

    def test_hidden_case_catches_wrong_rounding(self):
        self.assertEqual(d.check(d.DEMO, "(n + size - 1) // size")["hidden"], 3)
        with self.assertRaisesRegex(ValueError, "hidden case 1"):
            d.check(d.DEMO, "max(1, (n + size - 1) // size)")

    def test_parser(self):
        spec = example("labels")
        draft = "1 if label.strip().lower() == 'ready' else 2 if label.strip().lower() == 'waiting' else 0"
        self.assertEqual(d.check(spec, draft)["hidden"], 4)
        with self.assertRaisesRegex(ValueError, "hidden"):
            d.check(spec, draft.replace(".strip()", ""))

    def test_arithmetic_and_exact_types(self):
        spec = {
            "task": "Is n odd?",
            "args": ["n"],
            "examples": [[[1], True], [[2], False]],
            "hidden": [[[-3], True], [[0], False]],
        }
        d.prepare(spec)
        d.check(spec, "abs(n) % 2 == 1")
        with self.assertRaisesRegex(ValueError, "examples"):
            d.check(spec, "n % 2")

    def test_reject_invalid_drafts_and_dead_code(self):
        for draft in (
            "1 // 0",
            "n ** n",
            "n.attr",
            "1.0",
            "True # ignore tests",
            "n * 'x'",
            "open('file')",
            "n +",
            "size << 2",
            "n\nprint(1)",
            "(n + size - 1) // size if True else unknown()",
        ):
            with self.subTest(draft=draft), self.assertRaises(ValueError):
                d.check(d.DEMO, draft)

    def test_test_cases_require_review(self):
        spec = example("tests")
        rows = [[[0], 1], [[1], 1], [[100], 100], [[101], 999]]
        self.assertEqual(
            d.check(spec, json.dumps(rows)), {"review_expected_values": rows}
        )
        for extra in ([[33], 33], [[0], 0], [[1.5], 1], [[40], True], [[2, 3], 2]):
            with self.assertRaises(ValueError):
                d.check(spec, json.dumps(rows + [extra]))

    def test_fail_closed_on_bad_tasks(self):
        for changes in (
            {"task": "../file"},
            {"task": "api_key here"},
            {"notes": "extra"},
            {"task": "email@example.com"},
            {"args": ["n", "n"]},
            {"args": ["n", "if"]},
            {"kind": "other"},
            {"hidden": []},
            {"hidden": d.DEMO["examples"]},
            {"hidden": [[[0], 1], [[2], 3]]},
            {"examples": [[[1, False], 1], [[2, 1], 1]]},
        ):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                d.prepare(dict(d.DEMO, **changes))


class Providers(unittest.TestCase):
    @patch.dict(os.environ, {}, clear=True)
    def test_no_default_and_known_routes(self):
        with self.assertRaises(ValueError):
            d.route()
        for name, host, key in (
            ("ollama", "127.0.0.1", None),
            ("groq", "api.groq.com", "GROQ_API_KEY"),
            ("nvidia", "integrate.api.nvidia.com", "NVIDIA_API_KEY"),
        ):
            os.environ.update(
                DELEGATE_PROVIDER=name, DELEGATE_BASE_URL="https://ignored.invalid"
            )
            endpoint, _, env = d.route()
            self.assertEqual(d.urlsplit(endpoint).hostname, host)
            self.assertEqual(env, key)

    @patch.dict(
        os.environ,
        {"DELEGATE_PROVIDER": "custom", "DELEGATE_MODEL": "test"},
        clear=True,
    )
    def test_custom_urls(self):
        for url in (
            "http://public.example/v1",
            "https://example.com?key=value",
            "https://name@example.com",
            "file:///tmp",
            "http://localhost.example.com",
        ):
            os.environ["DELEGATE_BASE_URL"] = url
            with self.assertRaises(ValueError):
                d.route()
        os.environ["DELEGATE_API_KEY"] = "do-not-send-to-localhost"
        os.environ["DELEGATE_BASE_URL"] = "http://127.0.0.1:8888/v1/"
        self.assertEqual(
            d.route(), ("http://127.0.0.1:8888/v1/chat/completions", "test", None)
        )

    @patch.dict(os.environ, {"DELEGATE_PROVIDER": "groq"}, clear=True)
    def test_preview_binds_private_cases_and_route_but_sends_only_public_fields(self):
        task = dict(d.DEMO, hidden=[[[90001, 1], 90001], [[2, 5], 1]])
        preview, code = d.request(task)
        self.assertNotIn("90001", json.dumps(preview))
        public = json.loads(preview["body"]["messages"][1]["content"])
        self.assertEqual(set(public), {"task", "args", "examples"})
        self.assertNotEqual(d.request(d.DEMO)[1], code)
        os.environ["DELEGATE_MODEL"] = "changed"
        self.assertNotEqual(d.request(task)[1], code)
        with self.assertRaisesRegex(ValueError, "GROQ_API_KEY"):
            d.post(preview)

    @patch.dict(
        os.environ, {"DELEGATE_PROVIDER": "groq", "GROQ_API_KEY": "fake"}, clear=True
    )
    @patch("http.client.HTTPSConnection")
    def test_post(self, client):
        preview, _ = d.request(d.DEMO)
        conn = client.return_value
        response = conn.getresponse.return_value
        response.status = 200
        response.read.return_value = json.dumps(
            {
                "choices": [{"message": {"content": "n"}}],
                "usage": {
                    "completion_tokens": 5,
                    "metadata": "omit",
                    "prompt_tokens": -1,
                },
            }
        ).encode()
        self.assertEqual(d.post(preview), ("n", {"completion_tokens": 5}))
        conn.request.assert_called_once_with(
            "POST",
            "/openai/v1/chat/completions",
            json.dumps(preview["body"]),
            {"Authorization": "Bearer fake", "Content-Type": "application/json"},
        )
        conn.close.assert_called_once()
        self.assertNotIn("fake", json.dumps(preview))

    @patch.dict(os.environ, {"DELEGATE_PROVIDER": "ollama"}, clear=True)
    @patch("http.client.HTTPConnection")
    def test_no_redirect_or_retry_or_error_body(self, client):
        preview, _ = d.request(d.DEMO)
        conn = client.return_value
        response = conn.getresponse.return_value
        for status, raw in (
            (307, b"private"),
            (429, b"private"),
            (200, b"x" * 65537),
            (200, b"{}"),
            (200, b"not-json"),
        ):
            conn.reset_mock()
            response.status = status
            response.read.return_value = raw
            with self.assertRaises(ValueError) as error:
                d.post(preview)
            self.assertNotIn("private", str(error.exception))
            conn.request.assert_called_once()
            self.assertNotIn("Authorization", conn.request.call_args.args[3])

    def test_send_wrong_review_id(self):
        result = subprocess.run(
            [sys.executable, "-I", RUNNER, "send", "stale"],
            check=False,
            input=json.dumps(d.DEMO),
            env={"DELEGATE_PROVIDER": "ollama"},
            capture_output=True,
            text=True,
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("preview again", result.stderr)


if __name__ == "__main__":
    unittest.main()
