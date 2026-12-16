"""Plan Markdown parsing without a repository or validator setup."""

import sys
import unittest
from pathlib import Path

LIB = Path(__file__).resolve().parents[2] / "scripts" / "lib"
sys.path.insert(0, str(LIB))
from plan_text import ValidationError, mask_fenced_blocks, opening_metadata, remove_section, section  # noqa: E402


class PlanTextTests(unittest.TestCase):
    def test_fence_preserves_offsets_until_matching_close(self):
        fenced = "   ~~~~md\r\n## Hidden\r\n```\n~~~\n~~~~ text\n~~~~~  \n"
        masked = "".join(c if c in "\r\n" else " " for c in fenced)
        self.assertEqual(mask_fenced_blocks(fenced + "visible"), masked + "visible")

    def test_metadata_ignores_fenced_headings(self):
        prefix = "# Plan\n```md\n## Scope\n```\nmetadata\n"
        self.assertEqual(opening_metadata(prefix), prefix)
        self.assertEqual(opening_metadata(prefix + "## Scope\nbody"), prefix)

    def test_section_keeps_nested_headings_and_fenced_examples(self):
        body = "body\n#### Detail\n```\n### Target\n## Example\n```"
        for boundary in ("### Peer", "## Parent", "# Title", ""):
            with self.subTest(boundary=boundary):
                self.assertEqual(section(f"### Target\n{body}\n{boundary}", "### Target"), body)

    def test_unclosed_fence_hides_heading(self):
        text = "intro\n```\n## Target\nbody"
        self.assertIsNone(section(text, "## Target"))
        self.assertEqual(remove_section(text, "## Target"), text)

    def test_empty_section_is_present(self):
        self.assertEqual(section("## Target\n\n## Next", "## Target"), "")

    def test_duplicate_diagnostics(self):
        for parse, code, label in (
            (section, "SECTION_DUPLICATE", "Section"),
            (remove_section, "LIFECYCLE_DUPLICATE", "Lifecycle section"),
        ):
            with self.subTest(code=code):
                with self.assertRaises(ValidationError) as raised:
                    parse("## Target\none\n## Target\ntwo", "## Target")
                self.assertEqual(raised.exception.code, code)
                self.assertEqual(raised.exception.message, f"{label} appears more than once: ## Target")

    def test_removal_stops_only_at_next_visible_h2(self):
        text = "before\n\n## Target\nexample\n~~~\n## Hidden\n~~~\n# Title\n### Child\n"
        self.assertEqual(remove_section(text, "## Target"), "before\n")
        self.assertEqual(remove_section(text + "## Next\nafter", "## Target"), "before\n\n## Next\nafter")
