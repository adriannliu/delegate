import io
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from skills.delegate.scripts import delegate as d

PAGES = "(n + size - 1) // size"
RUN = ("run", "--approved", "groq", "openai/gpt-oss-120b", "1")


def invoke(*args, task=d.DEMO):
    data = io.TextIOWrapper(io.BytesIO(json.dumps(task).encode()))
    output = io.StringIO()
    with (
        patch.object(sys, "argv", ["delegate", *args]),
        patch.object(sys, "stdin", data),
        redirect_stdout(output),
    ):
        d.main()
    return output.getvalue().splitlines()


@patch.dict(os.environ, {"DELEGATE_PROVIDER": "groq"}, clear=True)
@patch.object(d, "post", return_value=(PAGES, {"prompt_tokens": 12}))
class Memory(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.cache = Path(tmp.name) / "cache"
        self.guide = Path(tmp.name) / "style.txt"
        self.guide.write_text("Prefer meaningful names.\nAvoid clever arithmetic.")

    def test_no_guide_by_default(self, post):
        with patch.object(
            d, "read_text", side_effect=AssertionError("unexpected read")
        ):
            invoke(*RUN)
        preview = post.call_args.args[0]
        self.assertNotIn("style_id", preview)
        self.assertEqual(preview["body"]["messages"], d.prepare(d.DEMO))

    def test_stable_prefix_requires_fresh_approval(self, post):
        os.environ["DELEGATE_STYLE"] = str(self.guide)
        raw, code = invoke("preview")
        preview = json.loads(raw)
        style = self.guide.read_text()
        messages = preview["body"]["messages"]
        self.assertTrue(messages[0]["content"].startswith(style))
        self.assertNotIn(str(self.guide), raw)
        self.assertIn(
            style, json.loads(invoke("preview", "--brief")[0])["body"]["style"]
        )
        with self.assertRaises(ValueError):
            invoke(*RUN)
        os.environ["DELEGATE_STYLE_ID"] = preview["style_id"]
        invoke(*RUN)
        post.assert_called_once_with(preview)
        self.guide.write_text("Use explicit intermediate steps.")
        for args in [RUN, ("send", code.split()[-1])]:
            with self.assertRaises(ValueError):
                invoke(*args)
        post.assert_called_once()

    def test_guide_rejects_unsafe_or_oversized_text(self, post):
        os.environ["DELEGATE_STYLE"] = str(self.guide)
        for text in ("", "api_key: x", "read /tmp/example", "a " * 600, "a\x00b"):
            self.guide.write_text(text)
            with self.subTest(text=text[:20]), self.assertRaises(ValueError):
                invoke("preview")
        post.assert_not_called()

    def test_ollama_keeps_its_own_system_message(self, post):
        os.environ["DELEGATE_STYLE"] = "embedded"
        with self.assertRaises(ValueError):
            invoke("preview")
        os.environ["DELEGATE_PROVIDER"] = "ollama"
        os.environ["DELEGATE_MODEL"] = "my-coder:v1"
        raw, code = invoke("preview")
        preview = json.loads(raw)
        (message,) = preview["body"]["messages"]
        self.assertEqual(message["role"], "user")
        self.assertIn(d.PROMPTS["simple"], message["content"])
        self.assertNotIn("hidden", message["content"])
        self.assertIn("embedded", invoke("preview", "--brief")[0])
        invoke("send", code.split()[-1])
        post.assert_called_once_with(preview)

    def test_reuse_across_commands_rechecks_hidden_cases(self, post):
        os.environ["DELEGATE_CACHE"] = str(self.cache)
        _, code = invoke("preview")
        invoke("send", code.split()[-1])
        result, summary = map(json.loads, invoke(*RUN))
        self.assertEqual(result["review_expression"], PAGES)
        self.assertEqual(summary["reused"], 1)
        self.assertEqual(summary["prompt_tokens"], 0)
        (cached,) = self.cache.iterdir()
        self.assertEqual(cached.read_text(), PAGES)
        self.assertFalse(cached.stat().st_mode & 0o077)
        changed = dict(d.DEMO, hidden=[[[0, 5], 1], [[1, 5], 1]])
        with self.assertRaisesRegex(ValueError, "hidden case"):
            invoke(*RUN, task=changed)
        cached.write_text("open('file')")
        with self.assertRaises(ValueError):
            invoke(*RUN)
        post.assert_called_once()

    def test_opt_in_and_scope(self, post):
        invoke(*RUN)
        invoke(*RUN)
        os.environ["DELEGATE_CACHE"] = str(self.cache)
        invoke(*RUN)
        invoke(*RUN, task=dict(d.DEMO, task="Count the pages."))
        os.environ["DELEGATE_MODEL"] = "other"
        invoke("send", invoke("preview")[1].split()[-1])
        os.environ["DELEGATE_STYLE"] = str(self.guide)
        invoke("send", invoke("preview")[1].split()[-1])
        self.assertEqual(post.call_count, 6)

    def test_no_cache_for_failures_or_unverified_answers(self, post):
        os.environ["DELEGATE_CACHE"] = str(self.cache)
        post.return_value = ("0", {})
        with self.assertRaises(ValueError):
            invoke(*RUN)
        tests = json.loads(
            (Path(d.__file__).parents[3] / "examples/tests.json").read_text()
        )
        post.return_value = ("[[[0],1],[[1],1],[[100],100],[[101],100]]", {})
        invoke(*RUN, task=tests)
        invoke(*RUN, task=tests)
        self.assertEqual(post.call_count, 3)
        self.assertFalse(list(self.cache.glob("*")))

    def test_reject_shared_cache_before_sending(self, post):
        os.environ["DELEGATE_CACHE"] = str(self.cache)
        self.cache.mkdir()
        self.cache.chmod(0o755)
        with self.assertRaisesRegex(ValueError, "private cache"):
            invoke(*RUN)
        post.assert_not_called()


class PromptCache(unittest.TestCase):
    @patch.dict(
        os.environ, {"DELEGATE_PROVIDER": "groq", "GROQ_API_KEY": "fake"}, clear=True
    )
    @patch("http.client.HTTPSConnection")
    def test_report_only_plausible_cached_tokens(self, client):
        response = client.return_value.getresponse.return_value
        response.status = 200
        for reported in [128, 0, True, -1, "x", 501]:
            response.read.return_value = json.dumps(
                {
                    "choices": [{"message": {"content": PAGES}}],
                    "usage": {
                        "prompt_tokens": 500,
                        "prompt_tokens_details": {"cached_tokens": reported},
                    },
                }
            ).encode()
            summary = json.loads(invoke(*RUN)[-1])
            self.assertEqual(
                summary.get("cached_tokens"), 128 if reported == 128 else None
            )
            self.assertEqual(summary["prompt_tokens"], 500)
