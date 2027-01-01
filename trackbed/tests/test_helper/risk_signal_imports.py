"""Report direct local imports of risk-signals.py missing from the Codex build."""

import ast
import sys
from pathlib import Path


def required_modules(script: Path) -> set[str]:
    # Parse only module-level statements. Imports inside guards or functions
    # need runtime context, and importing the script would execute plugin code.
    names: set[str] = set()
    for node in ast.parse(script.read_bytes(), filename=str(script)).body:
        if isinstance(node, ast.Import):
            names.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and not node.level and node.module:
            names.add(node.module)
    return names


def missing_imports(source: Path, built: Path) -> list[str]:
    scripts = source / "scripts"
    missing = []
    for name in sorted(required_modules(scripts / "risk-signals.py")):
        package, _, module = name.partition(".")
        if package == "lib" and module and "." not in module:
            candidates = [scripts / "lib" / f"{module}.py"]
        elif not module:
            # The entry point also adds scripts/lib to the import path.
            candidates = [folder / f"{name}.py" for folder in (scripts / "lib", scripts)]
        else:
            continue
        matches = [file for file in candidates if file.is_file()]
        if len(matches) != 1:
            continue
        relative = matches[0].relative_to(source)
        target = built / relative
        if target.is_symlink() or not target.is_file():
            missing.append(relative.as_posix())
    return missing


if __name__ == "__main__":
    for dependency in missing_imports(Path(sys.argv[1]), Path(sys.argv[2])):
        print(dependency)
