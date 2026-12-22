import json
import os
import subprocess
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

from skills.delegate.scripts import delegate as d

ROOT = Path(__file__).resolve().parents[1]


def task(name):
    return json.loads((ROOT / f"docs/queue/examples/{name}.json").read_bytes())


class Prompts(unittest.TestCase):
    def test_shape_and_complexity(self):
        specs = {
            "simple": d.DEMO,
            "numeric": task("finish"),
            "labels": task("rank"),
            "tests": json.loads((ROOT / "examples/tests.json").read_bytes()),
        }
        for key, spec in specs.items():
            with self.subTest(key=key):
                self.assertEqual(d.prepare(spec)[0]["content"], d.PROMPTS[key])
        self.assertEqual(
            d.prepare(task("duration"))[0]["content"], d.PROMPTS["numeric"]
        )
        self.assertLess(len(d.PROMPTS["simple"]), len(d.PROMPTS["numeric"]))

    def test_short_hint_does_not_limit_multistep_answers(self):
        short = dict(d.DEMO, task="Sum the number of pages. ".ljust(120))
        self.assertEqual(d.template_for(short), "simple")
        self.assertEqual(
            d.template_for(dict(short, task=short["task"] + ".")), "numeric"
        )
        self.assertEqual(
            d.check(short, "top = n + size - 1\nreturn top // size")["hidden"], 3
        )

    def test_mixed_types_and_template_names_are_not_new_kinds(self):
        mixed = {
            "task": "Add one for yes",
            "args": ["value", "label"],
            "examples": [[[2, "yes"], 3], [[2, "no"], 2]],
            "hidden": [[[0, "no"], 0], [[1, "yes"], 2]],
        }
        self.assertEqual(d.prepare(mixed)[0]["content"], d.PROMPTS["function"])
        for key in ("labels", "numeric", "simple"):
            with self.assertRaises(ValueError):
                d.prepare(dict(d.DEMO, kind=key))

    @patch.dict(os.environ, {"DELEGATE_PROVIDER": "groq"}, clear=True)
    def test_hidden_cases_cannot_change_worker_prompt(self):
        changed = dict(d.DEMO, hidden=[[[81111, 1], 81111], [[8, 4], 2]])
        before, first = d.request(d.DEMO)
        after, second = d.request(changed)
        self.assertEqual(before, after)
        self.assertNotEqual(first, second)

    @patch.dict(os.environ, {"DELEGATE_PROVIDER": "groq"}, clear=True)
    def test_brief_preview_round_trip(self):
        for spec in (
            task("rank"),
            task("finish"),
            d.DEMO,
            json.loads((ROOT / "examples/tests.json").read_bytes()),
        ):
            expected, code = d.request(spec)
            out = subprocess.check_output(
                [sys.executable, "-I", d.__file__, "preview", "--brief"],
                input=json.dumps(spec),
                text=True,
            )
            raw, review = out.splitlines()
            self.assertEqual(review.split()[-1], code)
            brief = json.loads(raw)
            self.assertNotIn("hidden", raw)
            body = brief["body"]
            body["messages"] = [
                {"role": "system", "content": d.PROMPTS[body.pop("template")]},
                {
                    "role": "user",
                    "content": json.dumps(body.pop("public"), separators=(",", ":")),
                },
            ]
            self.assertEqual(brief, expected)
