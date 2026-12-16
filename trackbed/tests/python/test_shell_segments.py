"""Behavioral tests for shell command segmentation."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "lib"))
from shell_segments import shell_segments


class ShellSegmentsTests(unittest.TestCase):
    def test_keep_quoted_and_escaped_operators_in_arguments(self):
        command = r"""printf '%s' ';' "a&&b" a\|b && (pytest -q) # ignore ; npm lint
cat path 2>&1
cat</repo/skills/demo/SKILL.md"""
        self.assertEqual(
            list(shell_segments(command)),
            [
                ["printf", "%s", ";", "a&&b", "a|b"],
                ["pytest", "-q"],
                ["cat", "path", "2", ">&", "1"],
                ["cat", "<", "/repo/skills/demo/SKILL.md"],
            ],
        )

    def test_malformed_words_discard_even_completed_segments(self):
        for command in ("pytest && echo 'unterminated; npm test", "pytest; echo trailing\\"):
            for include in (True, False):
                with self.subTest(command=command, include=include):
                    self.assertEqual(list(shell_segments(command, include_redirections=include)), [])

    def test_handle_line_continuations_and_escaped_comment_boundaries(self):
        command = "npm " + "\\" + "\n" + r""" ci && printf '%s' one\ #literal && go te""" + "\\" + "\n" + "st ./..."
        self.assertEqual(
            list(shell_segments(command)),
            [["npm", "ci"], ["printf", "%s", "one #literal"], ["go", "test", "./..."]],
        )

    def test_keep_quoted_redirects_and_skip_heredoc_bodies(self):
        command = """cat <<-'EOF' <<"OTHER"
	This isn't a command
	pytest
	EOF
sh -c 'fake
OTHER
npm install >test && printf '%s' '>'"""
        self.assertEqual(
            list(shell_segments(command, include_redirections=False)),
            [["cat"], ["npm", "install"], ["printf", "%s", ">"]],
        )
        self.assertEqual(
            list(shell_segments(command)),
            [["cat", "<<-", "EOF", "<<", "OTHER"], ["npm", "install", ">", "test"], ["printf", "%s", ">"]],
        )


if __name__ == "__main__":
    unittest.main()
