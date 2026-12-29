from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import call, patch

SCRIPTS_DIR = Path(__file__).resolve().parents[2] / "scripts"
sys.path.insert(0, str(SCRIPTS_DIR))

from lint_skill_contracts import script_suites as scanner  # noqa: E402
from lint_skill_contracts.script_suites import matches, script_suites  # noqa: E402

SCRIPT = "plugin/scripts/check.sh"
SUITE = "plugin/tests/check.bats"
SETUP = 'SCRIPT="$BATS_TEST_DIRNAME/../scripts/check.sh"\n'


class ScriptSuitesTests(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.write(SCRIPT)

    def write(self, path: str, text: str = "") -> None:
        file = self.root / path
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(text, encoding="utf-8")

    def suites(self, source: str = SCRIPT) -> list[str]:
        return script_suites(self.root, "plugin").covering.get(source, [])

    def assert_covers(self, expected: bool, *suites: str) -> None:
        for text in suites:
            with self.subTest(suite=text):
                self.write(SUITE, text)
                self.assertEqual(self.suites(), [SUITE] if expected else [])

    def test_a_suite_covers_a_script_it_runs_or_sources(self) -> None:
        self.assert_covers(
            True,
            'run "$BATS_TEST_DIRNAME/../scripts/check.sh" --json\n',
            f'{SETUP}run --separate-stderr env -u HOME MODE="a b" "$SCRIPT"\n',
            f'{SETUP}PATH="$BIN:$PATH" run bash -O nocasematch "$SCRIPT" value\n',
            f'{SETUP}printf x | "$BASH_PATH" "$SCRIPT"\n',
            f'{SETUP}[ "$("$SCRIPT")" = "$before" ]\n',
            f'{SETUP}cd "$WORK" && source "$SCRIPT"\n',
            f'{SETUP}run \\\n  "$SCRIPT"\n',
            'ROOT="$(cd "$BATS_TEST_DIRNAME/.." && pwd -P)"\nlocal helper="$ROOT/scripts/check.sh"\nsh "$helper"\n',
            'for name in "$BATS_TEST_DIRNAME/../scripts/check.sh" other; do\n  run "$name"\ndone\n',
            'cd "$BATS_TEST_DIRNAME/.."\nbash scripts/check.sh --dry-run\n',
        )

    def test_a_suite_does_not_cover_a_script_it_only_mentions(self) -> None:
        self.assert_covers(
            False,
            '# run "$BATS_TEST_DIRNAME/../scripts/check.sh"\n',
            f'{SETUP}grep -q usage "$SCRIPT"\n',
            f'{SETUP}[ -x "$SCRIPT" ]\n',
            f'{SETUP}bash -n "$SCRIPT"\n',
            f'{SETUP}node "$OTHER" "$SCRIPT"\n',
            f"{SETUP}python3 - \"$SCRIPT\" << 'PY'\n",
            f'{SETUP}cp "$SCRIPT" "$FIXTURE/scripts/"\n',
            f'{SETUP}bash -c \'grep -q usage "$1"\' _ "$SCRIPT"\n',
            'grep -qF \'"${CLAUDE_PLUGIN_ROOT}/scripts/check.sh" --json\' "$SKILL"\n',
            'pin "scripts/check.sh" "$SKILL"\n',
            '[[ "$output" == *"run scripts/check.sh"* ]] || false\n',
            f'{SETUP}echo "first; $SCRIPT"\n',
            f'{SETUP}true # then "$SCRIPT"\n',
            "printf '%s\\n' '$(\"$BATS_TEST_DIRNAME/../scripts/check.sh\")'\n",
        )

    def test_a_syntax_check_does_not_cover_a_script(self) -> None:
        self.assert_covers(
            False,
            f'{SETUP}bash -nv "$SCRIPT"\n',
            f'{SETUP}run bash -u -vn "$SCRIPT"\n',
            f'{SETUP}node --check "$SCRIPT"\n',
        )
        self.assert_covers(True, f'{SETUP}python3 -Wignore "$SCRIPT"\n', f'{SETUP}bash --norc "$SCRIPT"\n')

    def test_heredoc_data_does_not_cover_a_script(self) -> None:
        self.assert_covers(
            False,
            f'{SETUP}cat > "$FIXTURE" <<\'SH\'\n"$SCRIPT"\nSH\n',
            f'{SETUP}cat > "$FIXTURE" <<\'SH\'\n$("$SCRIPT")\nSH\n',
            f'{SETUP}cat <<-EOF\n"$SCRIPT" \\$("$SCRIPT")\n\tEOF\n',
        )
        self.assert_covers(
            True,
            f'{SETUP}cat <<EOF\nresult: $("$SCRIPT")\nEOF\n',
            f'{SETUP}run bash -s <<EOF\n"$SCRIPT"\nEOF\n',
            f'{SETUP}cat > "$FIXTURE" <<\'SH\'\ndata\nSH\nrun "$SCRIPT"\n',
        )

    def test_an_inline_shell_command_covers_the_argument_it_runs(self) -> None:
        self.assert_covers(
            True,
            f'{SETUP}run bash -c \'source "$1"; is_enabled "$2"\' _ "$SCRIPT" hook\n',
            f'{SETUP}run bash -c \'printf "%s" "$1" | bash "$2"\' _ "$payload" "$SCRIPT"\n',
            f'{SETUP}bash -uc \'\n  cd "$1"\n  "$2"\n\' _ "$WORK" "$SCRIPT"\n',
            f'{SETUP}bash -c \'"$@"\' _ "$SCRIPT" value\n',
            f'{SETUP}run_with_env "$@" bash -c \'source "$1"\' _ "$SCRIPT"\n',
        )
        self.assert_covers(
            False,
            f'{SETUP}run bash -c \'"$1"; grep -q usage "$2"\' _ "$OTHER" "$SCRIPT"\n',
            f'{SETUP}bash -c \'"$@"\' _ grep "$SCRIPT"\n',
            f'{SETUP}grep -c \'"$1"\' _ "$SCRIPT"\n',
        )

    def test_a_copy_counts_as_the_script_it_was_made_from(self) -> None:
        source = '"$BATS_TEST_DIRNAME/../scripts/check.sh"'
        self.assert_covers(
            True,
            f'HOOK="$FIXTURE/hook.sh"\ncp {source} "$HOOK"\nrun "$HOOK"\n',
            f'cp {source} "$FIXTURE/scripts/"\nrun "$FIXTURE/scripts/check.sh"\n',
            'cp -R "$BATS_TEST_DIRNAME/../scripts" "$FIXTURE/copy"\nrun "$FIXTURE/copy/check.sh"\n',
        )
        # A stub at an unrelated place is not the script.
        self.assert_covers(False, f'cp {source} "$FIXTURE/a.sh"\nrun "$FIXTURE/scripts/check.sh"\n')

    def test_variables_from_a_loaded_helper_resolve_but_its_own_runs_do_not_count(self) -> None:
        self.write("plugin/tests/test_helper/common.bash", f'{SETUP}helper() {{\n  run "$SCRIPT"\n}}\n')
        self.assert_covers(False, "load 'test_helper/common'\n")
        self.assert_covers(True, "load 'test_helper/common'\nrun \"$SCRIPT\"\n")

    def test_shared_helper_is_normalized_once_per_scan_with_separate_suite_variables(self) -> None:
        helper = "plugin/tests/common.bash"
        text = 'SCRIPT="$BATS_TEST_DIRNAME/../scripts/$NAME.sh"\n'
        self.write(helper, text)
        self.write(SCRIPT, "source scripts/step.sh\n")
        self.write("plugin/scripts/step.sh")
        self.write("plugin/scripts/other.sh")
        for name in ("check", "other"):
            self.write(f"plugin/tests/{name}.bats", f'load common\nNAME={name}\nrun "$SCRIPT"\n')

        with patch.object(scanner, "cache", lambda function: function):
            baseline = script_suites(self.root, "plugin")
        with patch.object(scanner, "shell_code", wraps=scanner.shell_code) as normalize:
            found = script_suites(self.root, "plugin")
        self.assertEqual(normalize.call_args_list.count(call(text, self.root.resolve() / "plugin/tests")), 1)
        self.assertEqual(found.direct, baseline.direct)
        self.assertEqual(found.covering, baseline.covering)
        self.assertEqual(found.direct[SCRIPT], [SUITE])
        self.assertEqual(found.covering["plugin/scripts/step.sh"], [SUITE])

        self.write(helper, SETUP)
        self.assertEqual(self.suites(), [SUITE, "plugin/tests/other.bats"])

    def test_shared_helper_uses_the_consuming_folder_for_directory_lookups(self) -> None:
        self.write("plugin/common.bash", 'HERE="$(dirname "$0")"\n')
        for name in ("one", "two"):
            self.write(f"plugin/scripts/{name}/run.sh", 'load ../../common\n"$HERE/step.sh"\n')
            self.write(f"plugin/scripts/{name}/step.sh")
        self.write(SUITE, "run scripts/one/run.sh\nrun scripts/two/run.sh\n")
        found = script_suites(self.root, "plugin")
        for name in ("one", "two"):
            self.assertEqual(found.covering[f"plugin/scripts/{name}/step.sh"], [SUITE])

    def test_variables_that_refer_to_each_other_do_not_stop_the_scan(self) -> None:
        self.assert_covers(False, 'A="$B/x"\nB="$A/y"\nPATH="$A:$PATH"\nrun "$A/scripts/check.sh"\n')

    def test_a_suite_covers_what_its_script_runs_sources_and_imports(self) -> None:
        self.write(
            SCRIPT,
            'SCRIPT_DIR=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)\n'
            "# shellcheck source=check/rules.sh\n"
            '. "$module_dir/rules.sh"\n'
            '"$SCRIPT_DIR/step.sh"\n'
            '"${CLAUDE_PLUGIN_ROOT}/hooks/hook.sh"\n'
            'python3 "$SCRIPT_DIR/tool.py"\n'
            "# See unrelated.sh. shellcheck source=unrelated.sh\n"
            'grep -q x "$SCRIPT_DIR/unrelated.sh"\n',
        )
        covered = ("scripts/check/rules.sh", "scripts/step.sh", "hooks/hook.sh", "scripts/tool.py", "scripts/values.py")
        for name in (*covered, "scripts/unrelated.sh"):
            self.write(f"plugin/{name}", "import values\n" if name.endswith("tool.py") else "")
        self.write(SUITE, f'{SETUP}run "$SCRIPT"\n')
        found = script_suites(self.root, "plugin")
        self.assertEqual(found.direct, {SCRIPT: [SUITE]})
        self.assertEqual(found.covering, {SCRIPT: [SUITE], **{f"plugin/{name}": [SUITE] for name in covered}})

    def test_patterns_include_subdirectories(self) -> None:
        patterns = ["plugin/evals/*/scaffold.sh", "plugin/a.sh"]
        self.assertTrue(matches("plugin/evals/suite/case/scaffold.sh", patterns))
        self.assertTrue(matches("plugin/a.sh", patterns))
        self.assertFalse(matches("plugin/evals/suite/case/other.sh", patterns))


if __name__ == "__main__":
    unittest.main()
