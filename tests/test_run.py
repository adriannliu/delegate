import io
import json
import os
import sys
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from skills.delegate.scripts import delegate as d

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"
LABELS = json.loads((EXAMPLES / "labels.json").read_bytes())
TESTS = json.loads((EXAMPLES / "tests.json").read_bytes())
PAGES = "(n + size - 1) // size"
CASES = [[[0], 1], [[1], 1], [[100], 100], [[101], 100]]
APPROVED = ["groq", "openai/gpt-oss-120b"]


def invoke(spec, *flags, out=None):
    raw = spec if isinstance(spec, bytes) else json.dumps(spec).encode()
    stdin = io.TextIOWrapper(io.BytesIO(raw))
    out = out or io.StringIO()
    with (
        patch.object(sys, "argv", ["delegate", "run", *flags]),
        patch.object(sys, "stdin", stdin),
        redirect_stdout(out),
    ):
        d.main()
    return out.getvalue()


@patch.dict(os.environ, {"DELEGATE_PROVIDER": "groq"}, clear=True)
@patch.object(d, "post")
class Run(unittest.TestCase):
    def test_old_groq_approval_requires_explicit_model(self, post):
        old = "openai/gpt-oss-20b"
        with self.assertRaisesRegex(ValueError, "unapproved"):
            invoke(d.DEMO, "--approved", "groq", old, "1")
        post.assert_not_called()
        os.environ["DELEGATE_MODEL"] = old
        post.return_value = (PAGES, {})
        invoke(d.DEMO, "--approved", "groq", old, "1")
        post.assert_called_once()
        self.assertEqual(post.call_args.args[0]["body"]["model"], old)

    def test_no_implicit_approval(self, post):
        with (
            redirect_stdout(io.StringIO()),
            patch.object(sys, "stderr", io.StringIO()),
            self.assertRaises(SystemExit),
        ):
            invoke(d.DEMO)
        post.assert_not_called()

    def test_whole_batch_validated_before_first_request(self, post):
        for tasks, route, count in [
            (b'{"task":"other",' + json.dumps(d.DEMO).encode()[1:], APPROVED, "1"),
            ([], APPROVED, "0"),
            ([d.DEMO, TESTS], APPROVED, "1"),
            ([d.DEMO, dict(d.DEMO, task="see /tmp/project")], APPROVED, "2"),
            ([d.DEMO, dict(d.DEMO, hidden=[])], APPROVED, "2"),
            ([d.DEMO, d.DEMO], APPROVED, "2"),
            ([d.DEMO] * 11, APPROVED, "11"),
            (d.DEMO, ["nvidia", APPROVED[1]], "1"),
            (d.DEMO, ["groq", "different"], "1"),
        ]:
            with self.subTest(route=route, count=count), self.assertRaises(ValueError):
                invoke(tasks, "--approved", *route, count)
        post.assert_not_called()

    def test_custom_requires_exact_base_url(self, post):
        os.environ.update(
            DELEGATE_PROVIDER="custom",
            DELEGATE_BASE_URL="http://127.0.0.1:8080/v1",
            DELEGATE_MODEL="local",
        )
        for target in ("custom", "http://127.0.0.1:9999/v1"):
            with self.assertRaises(ValueError):
                invoke(d.DEMO, "--approved", target, "local", "1")
        post.assert_not_called()
        post.return_value = (PAGES, {})
        out = invoke(
            d.DEMO, "--approved", os.environ["DELEGATE_BASE_URL"], "local", "1"
        )
        self.assertIn(PAGES, out)
        self.assertNotIn("prompt_tokens", out)
        post.assert_called_once_with(d.request(d.DEMO)[0])

    def test_one_command_preserves_review_and_usage(self, post):
        usage = {"prompt_tokens": 10, "completion_tokens": 2}
        post.side_effect = [(PAGES, usage), (json.dumps(CASES), usage)]
        rows = list(
            map(
                json.loads,
                invoke([d.DEMO, TESTS], "--approved", *APPROVED, "2").splitlines(),
            )
        )
        self.assertEqual(rows[0], {"review_expression": PAGES})
        self.assertEqual(rows[1], {"review_expected_values": CASES})
        self.assertEqual(rows[2]["prompt_tokens"], 20)
        self.assertEqual(rows[2]["completion_tokens"], 4)
        self.assertEqual(
            [c.args[0] for c in post.call_args_list],
            [d.request(s)[0] for s in (d.DEMO, TESTS)],
        )

    def test_no_retry_or_later_calls_after_failure(self, post):
        for problem in [
            ("max(1,(n+size-1)//size)", {}),
            ("open('file')", {}),
            ValueError("HTTP 429"),
        ]:
            post.reset_mock()
            post.side_effect = [problem]
            with self.assertRaises(ValueError):
                invoke([d.DEMO, LABELS], "--approved", *APPROVED, "2")
            post.assert_called_once()

    def test_partial_failure_keeps_only_checked_rows(self, post):
        post.side_effect = [(PAGES, {}), ("open('file')", {})]
        out = io.StringIO()
        with self.assertRaises(ValueError):
            invoke([d.DEMO, LABELS, TESTS], "--approved", *APPROVED, "3", out=out)
        self.assertEqual(post.call_count, 2)
        first, summary = map(json.loads, out.getvalue().splitlines())
        self.assertEqual(first, {"review_expression": PAGES})
        self.assertEqual(summary["checked"], 1)
        self.assertNotIn("prompt_tokens", summary)
