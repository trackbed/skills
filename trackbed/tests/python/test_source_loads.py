from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parents[2] / "scripts"
sys.path.insert(0, str(SCRIPTS_DIR))

from lint_skill_contracts.source_loads import reached, source_loaders  # noqa: E402

LIBRARY = "plugin/scripts/lib"


class SourceLoadsTests(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        for name in ("values.py", "gates.py", "helpers.sh", "check.py", "usage.js"):
            self.write(f"{LIBRARY}/{name}")

    def write(self, path: str, text: str = "") -> None:
        file = self.root / path
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(text, encoding="utf-8")

    def loaders(self, target: str) -> set[str]:
        return source_loaders(self.root, "plugin").get(target, set())

    def test_python_imports_resolve_to_siblings_libraries_and_packages(self) -> None:
        user = "plugin/skills/a/scripts/user.py"
        self.write("plugin/skills/a/scripts/rules.py")
        self.write("plugin/scripts/package/module.py")
        self.write(
            user,
            "import json, rules as r  # gates\n"
            "from values import (\n    as_list,\n)\n"
            "def late():\n    from package import module\n",
        )
        self.assertEqual(self.loaders("plugin/skills/a/scripts/rules.py"), {user})
        self.assertEqual(self.loaders(f"{LIBRARY}/values.py"), {user})
        self.assertEqual(self.loaders("plugin/scripts/package/module.py"), {user})
        self.assertEqual(self.loaders(f"{LIBRARY}/gates.py"), set())

    def test_a_sibling_wins_over_a_library_file_with_the_same_name(self) -> None:
        self.write("plugin/skills/a/scripts/values.py")
        self.write("plugin/skills/a/scripts/user.py", "import values\n")
        self.assertEqual(self.loaders(f"{LIBRARY}/values.py"), set())

    def test_syntax_newer_than_the_running_python_does_not_stop_the_scan(self) -> None:
        self.write("plugin/scripts/new.py", "import values\nmatch value:\n    case type() as x if x: pass\n!\n")
        self.assertEqual(self.loaders(f"{LIBRARY}/values.py"), {"plugin/scripts/new.py"})

    def test_shell_scripts_load_the_library_files_they_name(self) -> None:
        self.write("plugin/scripts/run.sh", 'source "$SCRIPT_DIR/lib/helpers.sh"\n')
        self.write("plugin/skills/a/scripts/push.sh", 'python3 "$SCRIPT_LIB/check.py"\n')
        self.write(f"{LIBRARY}/wrapper.sh", 'source "$script_dir/helpers.sh"\n')
        self.write("plugin/tests/python/test_text.py", 'FIXTURE = "source lib/helpers.sh"\n')
        self.assertEqual(self.loaders(f"{LIBRARY}/helpers.sh"), {"plugin/scripts/run.sh", f"{LIBRARY}/wrapper.sh"})
        self.assertEqual(self.loaders(f"{LIBRARY}/check.py"), {"plugin/skills/a/scripts/push.sh"})

    def test_node_loads_resolve_with_and_without_the_extension(self) -> None:
        self.write("plugin/scripts/usage-cli.js", 'const { read } = require("./lib/usage");\n')
        self.write("plugin/tests/node/usage.test.js", 'import { read } from "../../scripts/lib/usage.js";\n')
        self.assertEqual(
            self.loaders(f"{LIBRARY}/usage.js"), {"plugin/scripts/usage-cli.js", "plugin/tests/node/usage.test.js"}
        )

    def test_a_missing_file_keeps_its_loaders_only_when_it_is_requested(self) -> None:
        gone = [f"{LIBRARY}/gone.py", f"{LIBRARY}/gone.sh", f"{LIBRARY}/gone.js"]
        self.write("plugin/scripts/a.py", "import gone\n")
        self.write("plugin/scripts/b.sh", 'source "$SCRIPT_DIR/lib/gone.sh"\n')
        self.write("plugin/scripts/c.js", 'require("./lib/gone");\n')
        self.assertEqual(source_loaders(self.root, "plugin"), {})
        self.assertEqual(
            source_loaders(self.root, "plugin", gone),
            {gone[0]: {"plugin/scripts/a.py"}, gone[1]: {"plugin/scripts/b.sh"}, gone[2]: {"plugin/scripts/c.js"}},
        )

    def test_reached_follows_loads_through_cycles_and_stops_outside_the_given_folder(self) -> None:
        loaders = {"a": {"tests/helper", "scripts/b"}, "tests/helper": {"tests/one"}, "scripts/b": {"a", "scripts/c"}}
        self.assertEqual(reached(loaders, "a"), ["scripts/b", "scripts/c", "tests/helper", "tests/one"])
        self.assertEqual(reached(loaders, "a", only_under="tests"), ["scripts/b", "tests/helper", "tests/one"])


if __name__ == "__main__":
    unittest.main()
