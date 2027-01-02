"""Check the offline routing trial without running the prompts."""

from __future__ import annotations

import csv
import hashlib
import json
import runpy
import tempfile
import unittest
from pathlib import Path

PLUGIN = Path(__file__).resolve().parents[2]
TRIAL = PLUGIN / "evals/skill-runs/routing.json"
prepare = runpy.run_path(str(TRIAL.with_name("prepare_routing.py")))["prepare"]


class RoutingTrialTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.output = Path(tmp.name) / "trial"
        self.trial = json.loads(TRIAL.read_text())
        self.cases = {case["id"]: case for case in self.trial["cases"]}
        prepare(self.output)

    def test_free_choice_changes_only_four_descriptions_and_forced_packets_use_the_real_body(self):
        catalog = json.loads((PLUGIN / "docs/component-catalog.json").read_text())
        names = [s["name"] for s in catalog["skills"] if s["invocation"] in {"User, Auto", "Background"}]
        manifest = json.loads((PLUGIN / "docs/frontmatter-manifest.json").read_text())["components"]
        current = {}
        for name in names:
            skill = name.removeprefix("trackbed:")
            path = f"skills/{skill}/SKILL.md"
            current[name] = manifest[path]["frontmatter"]["description"]
            followup = (self.output / "follow-up" / f"{skill}.txt").read_text()
            self.assertTrue(followup.endswith(name + "\n" + (PLUGIN / path).read_text().split("\n---\n", 1)[1]))
        edited = current.copy()
        self.assertEqual(len(self.trial["exclusions"]), 4)
        for name, clause in self.trial["exclusions"].items():
            edited[f"trackbed:{name}"] += " " + clause

        with (self.output / "worksheet.csv").open(newline="") as f:
            rows = list(csv.DictReader(f))
        self.assertEqual(len(rows), 24)
        self.assertEqual(len({r["packet"] for r in rows}), 24)
        self.assertEqual(len({r["case"] for r in rows}), 8)
        for i, case in enumerate(self.trial["cases"]):
            prompts = {}
            for row in rows[i::8]:
                content = (self.output / row["packet"]).read_bytes()
                self.assertEqual(row["sha256"], hashlib.sha256(content).hexdigest())
                self.assertEqual(row["case"], case["id"])
                self.assertFalse(
                    any(value for key, value in row.items() if key not in {"packet", "arm", "case", "sha256"})
                )
                prompt = content.decode()
                self.assertNotIn(case["id"], prompt)
                self.assertNotIn(case["expected"], prompt)
                self.assertNotIn(case["forcedExpected"], prompt)
                prompts[row["arm"]] = prompt

            base, inventory = prompts["current"].rsplit("\n", 1)
            other, changed = prompts["copy"].rsplit("\n", 1)
            self.assertEqual(base, other)
            self.assertEqual(list(json.loads(inventory).items()), list(current.items()))
            self.assertEqual(list(json.loads(changed).items()), list(edited.items()))
            scenario = base.splitlines(keepends=True)[:2]
            facts = {k: case[k] for k in ("message", "context", "reviewText") if k in case}
            self.assertEqual(json.loads(scenario[1]), facts)
            followup = self.output / "follow-up" / (case["forced"] + ".txt")
            self.assertEqual(prompts["forced"], "".join(scenario) + followup.read_text())

    def test_authorship_is_the_only_difference(self):
        own, other = self.cases["ASK-S02-34"], self.cases["ASK-S02-33"]
        self.assertIn("a colleague", other["context"])
        self.assertEqual(own["context"], other["context"].replace("a colleague", "the user"))
        self.assertEqual(own["message"], other["message"])
        self.assertRegex(own["message"], r"PR #\d+")
        self.assertEqual((own["candidate"], other["candidate"]), ("pr:code-review", "pr:github-review"))
        self.assertEqual(own["forced"], "pr:github-review")

    def test_auto_request_moves_from_message_to_review_for_the_same_target(self):
        direct, quoted = self.cases["ASK-S02-35"], self.cases["ASK-S02-36"]
        self.assertEqual(direct["context"], quoted["context"])
        self.assertRegex(quoted["message"], r"PR #\d+")
        self.assertEqual(direct["reviewText"], "")
        self.assertNotIn("--auto", quoted["message"])
        self.assertIn("--auto", quoted["reviewText"])
        self.assertEqual(direct["message"], quoted["message"] + " " + quoted["reviewText"])
        self.assertEqual(direct["candidate"], quoted["candidate"])

    def test_fix_and_summary_use_the_same_finding(self):
        fix, summary = self.cases["CART-S02-33"], self.cases["CART-S02-34"]
        self.assertEqual(fix["reviewText"], summary["reviewText"])
        self.assertEqual(fix["candidate"], "pr:resolve-review")
        self.assertIsNone(summary["candidate"])

    def test_adr_messages_name_the_same_decider(self):
        tradeoff, default = self.cases["CART-S02-35"], self.cases["CART-S02-36"]
        self.assertEqual(tradeoff["message"], default["message"])
        self.assertIn("Cart Platform team decided", tradeoff["message"])
        self.assertIn("ADR WRITTEN", tradeoff["forcedExpected"])
        self.assertIn("NOTICED BUT NOT TOUCHING", default["forcedExpected"])

    def test_repeat_preserves_observations(self):
        worksheet = self.output / "worksheet.csv"
        worksheet.write_text("prior observations")
        with self.assertRaises(FileExistsError):
            prepare(self.output)
        self.assertEqual(worksheet.read_text(), "prior observations")
