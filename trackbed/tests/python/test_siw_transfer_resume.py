"""Exercise the shipped SIW recovery table against an offline create with a lost reply."""

from __future__ import annotations

import unittest
from pathlib import Path

REFERENCE = Path(__file__).resolve().parents[2] / "skills" / "siw:transfer-to-linear" / "references" / "resume.md"


def decision(evidence: str, verified: bool) -> str:
    """Read the action from the skill. The fake supplies observations, never the decision."""
    section = REFERENCE.read_text().split("## Decide each attempted create", 1)[1].split("\n## ", 1)[0]
    rows = [line.strip("|").split("|") for line in section.splitlines() if line.startswith("|")]
    header, _, *entries = [[cell.strip() for cell in row] for row in rows]
    column = header.index("Same inputs and scope" if verified else "Changed or unverified")
    (match,) = [row for row in entries if row[0] == evidence]
    return match[column]


class FakeLinear:
    def __init__(self) -> None:
        self.issues: dict[str, str] = {}
        self.delayed_reply: str | None = None

    def interrupt_create(self, body: str, *, commit: bool) -> None:
        if commit:
            self.issues["ENG-49"] = body
            self.delayed_reply = "ENG-49"
        raise TimeoutError

    def read(self, identifier: str) -> str | None:
        return self.issues.get(identifier)


def preview(linear: FakeLinear, original: str, current: str, receipt: str | None) -> str:
    """Classify the visible evidence without inspecting the adapter's commit flag."""
    if receipt is None:
        return decision("Outcome unknown", original == current)
    return decision("Receipt without marker", original == current == linear.read(receipt))


class ResumeTests(unittest.TestCase):
    def test_lost_reply_holds_both_histories_even_if_the_source_changed(self) -> None:
        for committed in (False, True):
            with self.subTest(committed=committed):
                linear = FakeLinear()
                with self.assertRaises(TimeoutError):
                    linear.interrupt_create("A", commit=committed)
                self.assertEqual(len(linear.issues), int(committed))
                for version in ("A", "B"):
                    self.assertEqual(preview(linear, "A", version, receipt=None), "hold")

    def test_late_receipt_before_marker_requires_a_current_read(self) -> None:
        linear = FakeLinear()
        with self.assertRaises(TimeoutError):
            linear.interrupt_create("A", commit=True)
        receipt = linear.delayed_reply
        self.assertEqual(preview(linear, "A", "B", receipt), "hold")
        self.assertEqual(preview(linear, "A", "A", receipt), "reuse")
        linear.issues["ENG-49"] = "B"
        self.assertEqual(preview(linear, "A", "B", receipt), "hold")
        self.assertEqual(preview(linear, "A", "A", receipt), "hold")
        linear.issues.clear()
        self.assertEqual(preview(linear, "A", "A", receipt), "hold")

    def test_verified_marker_is_reusable_only_in_the_confirmed_scope(self) -> None:
        self.assertEqual(decision("Verified marker", True), "reuse")
        self.assertEqual(decision("Verified marker", False), "hold")

    def test_only_known_uncommitted_work_is_eligible_for_creation(self) -> None:
        for evidence in ("Never sent", "Confirmed no commit"):
            with self.subTest(evidence=evidence):
                self.assertEqual(decision(evidence, True), "create")
                self.assertEqual(decision(evidence, False), "replan")
