"""Regression cases for the three rejected print-queue drafts."""

import json
import os
import subprocess
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

from docs.queue.check import helpers
from skills.delegate.scripts import delegate as d

EXAMPLES = Path(__file__).resolve().parents[1] / "docs" / "queue" / "examples"


class Drafts(unittest.TestCase):
    def test_steps_against_independent_cases(self):
        bodies = {
            "rank": """key = label.strip().lower()
return 0 if key in ('urgent','hot') else 1 if key in ('normal','standard') else 2 if key in ('bulk','economy') else -1""",
            "duration": """per_copy = (pages+1)//2 if duplex else pages
sheets = per_copy*copies
return (5 if duplex else 3)+(sheets+rate-1)//rate+4*((sheets-1)//250)""",
            "finish": """minute = start % 1440
offset = minute - (540 if minute < 720 else 600)
last = offset + duration - 1
slot = last % 420
return (start//1440 + last//420)*1440 + slot + (541 if slot < 180 else 601)""",
        }
        for name, body in bodies.items():
            spec = json.loads((EXAMPLES / f"{name}.json").read_text())
            d.prepare(spec)
            result = d.check(spec, body)
            # Recheck the normalized review text against independent cases.
            spec["hidden"] = [
                [list(args), want] for key, args, want in helpers() if key == name
            ]
            d.check(spec, result["review_body"])

    def test_plain_function_wrapper(self):
        body = "top = n + size - 1\nreturn top // size"
        wrapped = "def pages(n,size):\n    " + body.replace("\n", "\n    ")
        self.assertEqual(d.check(d.DEMO, wrapped), d.check(d.DEMO, body))
        with self.assertRaisesRegex(ValueError, "hidden case"):
            d.check(d.DEMO, "def pages(n, size): return max(1,(n+size-1)//size)")

    def test_wrapper_cannot_hide_behavior(self):
        for header in (
            "@decorate\ndef pages(n, size)",
            "async def pages(n, size)",
            "def pages(size, n)",
            "def pages(n, size=other())",
            "def pages(n: other(), size)",
            "def pages(n, size) -> other()",
            "def pages(n, *, size)",
            "def pages(n, size, *args)",
            "def pages(n, size, **opts)",
            "def pages(n, size, /)",
        ):
            with self.subTest(header=header), self.assertRaises(ValueError):
                d.check(d.DEMO, header + ": return (n+size-1)//size")
        for body in (
            "(n+size-1)//size",
            "return (n+size-1)//size if True else other()",
            "return (n+size-1)//size\nother()",
            "other()\n    return (n+size-1)//size",
        ):
            with self.subTest(body=body), self.assertRaises(ValueError):
                d.check(d.DEMO, "def pages(n, size):\n    " + body)

    def test_steps_run_fresh_per_case(self):
        with self.assertRaisesRegex(ValueError, "hidden case 1"):
            d.check(d.DEMO, "pages = (n + size - 1) // size\nreturn max(1, pages)")

    def test_assignment_limit_and_shadowing_even_with_correct_answers(self):
        final = "return (n+size-1)//size"
        steps = "".join(f"x{i} = n\n" for i in range(8))
        self.assertEqual(d.check(d.DEMO, steps + final)["hidden"], 3)
        for prefix in (
            steps + "overflow = n\n",
            "n = n\n",
            "x = 1\nx = 2\n",
            "abs = 0\n",
            "unused = 1 if True else arbitrary()\n",
        ):
            with self.subTest(prefix=prefix), self.assertRaises(ValueError):
                d.check(d.DEMO, prefix + final)

    def test_reject_non_scalar_or_unsafe_steps(self):
        for draft in (
            "n = n + 1\nreturn n",
            "x = y\ny = n\nreturn x",
            "x = 0\nx = n\nreturn x",
            "x = y = n\nreturn x",
            "a.x = n\nreturn n",
            "if n: return 1\nreturn 0",
            "x = n if True else unknown()\nreturn x",
            "unused = open('file')\nreturn n",
            "return n\nprint(1)",
            "x = n in (1, unknown())\nreturn x",
            "x = n in [size]\nreturn x",
            "abs = n\nreturn abs",
            "import os\nreturn n",
            "x = size\nreturn x * 'a'",
            "x = 2**n\nreturn x",
            "x = 1\nreturn n # extra",
            "".join(f"x{i} = n\n" for i in range(9)) + "return n",
        ):
            with self.subTest(draft=draft), self.assertRaises(ValueError):
                d.check(d.DEMO, draft)

    @patch.dict(os.environ, {"DELEGATE_PROVIDER": "groq"}, clear=True)
    def test_budget_specific_to_groq_reasoning_models(self):
        body = d.request(d.DEMO)[0]["body"]
        self.assertEqual(body["max_completion_tokens"], 4096)
        self.assertEqual(body["reasoning_effort"], "low")
        self.assertNotIn("max_tokens", body)
        for provider, model in (
            ("groq", "another-model"),
            ("ollama", "openai/gpt-oss-20b"),
            ("nvidia", "openai/gpt-oss-20b"),
        ):
            os.environ.update(DELEGATE_PROVIDER=provider, DELEGATE_MODEL=model)
            body = d.request(d.DEMO)[0]["body"]
            self.assertEqual(body["max_tokens"], 1024)
            self.assertNotIn("reasoning_effort", body)

    @patch.dict(os.environ, {"DELEGATE_PROVIDER": "ollama"}, clear=True)
    @patch("http.client.HTTPConnection")
    def test_cutoff_is_reported_before_parsing(self, client):
        preview, _ = d.request(d.DEMO)
        response = client.return_value.getresponse.return_value
        response.status = 200
        response.read.return_value = json.dumps(
            {
                "choices": [
                    {"finish_reason": "length", "message": {"content": "partial"}}
                ]
            }
        ).encode()
        with self.assertRaisesRegex(ValueError, "token limit"):
            d.post(preview)
        client.return_value.request.assert_called_once()

    @patch.dict(os.environ, {"DELEGATE_PROVIDER": "groq"}, clear=True)
    def test_compact_preview_preserves_outbound_fields(self):
        preview, digest = d.request(d.DEMO)
        runner = Path(d.__file__)
        result = subprocess.run(
            [sys.executable, "-I", runner, "preview"],
            input=json.dumps(d.DEMO),
            text=True,
            capture_output=True,
            check=True,
        )
        body, review_id = result.stdout.splitlines()
        self.assertEqual(json.loads(body), preview)
        self.assertEqual(review_id.split()[-1], digest)
        self.assertNotIn("hidden", body)

    def test_missing_draft(self):
        with self.assertRaisesRegex(ValueError, "missing"):
            d.check(d.DEMO, None)
