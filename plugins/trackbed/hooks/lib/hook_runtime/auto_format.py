"""Choose and run the formatter for a PostToolUse file edit."""

from __future__ import annotations

import contextlib
import errno
import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import TYPE_CHECKING, TypedDict, cast

from .core import EMPTY_RESPONSE, read_json_file, resolve_path, setting

if TYPE_CHECKING:
    from collections.abc import Iterator

SKIP_SUFFIXES = (
    ".png",
    ".jpg",
    ".jpeg",
    ".gif",
    ".ico",
    ".svg",
    ".webp",
    ".woff",
    ".woff2",
    ".ttf",
    ".eot",
    ".otf",
    ".pdf",
    ".zip",
    ".tar",
    ".gz",
    ".tgz",
    ".bz2",
    ".7z",
    ".rar",
    ".exe",
    ".dll",
    ".so",
    ".dylib",
    ".bin",
    ".lock",
    ".map",
    ".min.js",
    ".min.css",
)
LOCK_SUFFIXES = ("-lock.json", "-lock.yaml", "-lock.yml", ".lock.json", ".lock.yaml", ".lock.yml")
SKIP_DIRS = {
    "node_modules",
    "dist",
    "build",
    ".git",
    "vendor",
    "__pycache__",
    ".next",
    "coverage",
    ".cache",
    ".nuxt",
    ".output",
}
PROJECT_MARKERS = ("package.json", "nx.json", "go.mod", "pyproject.toml", "Cargo.toml")
WATCHED_CONFIGS = ("CLAUDE.md", *PROJECT_MARKERS)
WEB_EXTENSIONS = frozenset(
    "js jsx ts tsx mjs cjs json css scss less html htm md mdx yaml yml graphql gql vue svelte".split()
)
SYSTEM_FORMATTERS = {
    "go": ("gofmt", "gofmt", "-w"),
    "rs": ("rustfmt", "rustfmt"),
    "cs": ("dotnet format", "dotnet", "format", "--include"),
    "sh": ("shfmt", "shfmt", "-w"),
    "bash": ("shfmt", "shfmt", "-w"),
}
DIRECTIVE = re.compile(r"^[ \t\r\v\f]*format(?:ter)?[ \t\r\v\f]*[:=]([^\n]*)", re.IGNORECASE | re.MULTILINE)
UNSUPPORTED_SHELL_SYNTAX = re.compile(r"(?<!\\)[;&|<>]|[`\r\n]|\$\(")
DIAGNOSTIC_LIMIT = 65536


class Detection(TypedDict):
    """The cache schema shared with earlier versions of the hook."""

    HAS_PRETTIER: bool
    HAS_BIOME: bool
    HAS_ESLINT: bool
    HAS_BLACK: bool
    HAS_RUFF: bool
    HAS_NX: bool
    FORMAT_SCRIPT_NAME: str
    CLAUDE_FORMATTER: str


def project_root(abs_path: str) -> str:
    parent = os.path.dirname(abs_path)
    directory = parent
    while directory != os.path.dirname(directory):
        candidate = Path(directory)
        if (candidate / ".git").is_dir() or any((candidate / name).is_file() for name in PROJECT_MARKERS):
            return directory
        directory = os.path.dirname(directory)
    return parent


def read_project_text(path: Path) -> str:
    try:
        if path.is_file():
            return path.read_bytes().decode("utf-8", "surrogateescape")
    except OSError:
        pass
    return ""


def detect_formatters(root: Path) -> Detection:
    """Detect formatters by searching the config text without parsing it, so any mention of a tool counts."""
    package_json = read_project_text(root / "package.json")
    pyproject_toml = read_project_text(root / "pyproject.toml")
    directive = DIRECTIVE.search(read_project_text(root / "CLAUDE.md"))
    script = next((name for name in ("format:write", "format") if f'"{name}"' in package_json), "")
    return {
        "HAS_PRETTIER": '"prettier"' in package_json,
        "HAS_BIOME": '"@biomejs/biome"' in package_json,
        "HAS_ESLINT": '"eslint"' in package_json,
        "HAS_BLACK": "black" in pyproject_toml,
        "HAS_RUFF": "ruff" in pyproject_toml,
        "HAS_NX": (root / "nx.json").is_file(),
        "FORMAT_SCRIPT_NAME": script,
        "CLAUDE_FORMATTER": directive[1].strip(" \t\r\v\f").replace("`", "") if directive else "",
    }


def write_private_file(path: Path, data: bytes) -> bool:
    """Publish a complete cache or log without exposing a partial write."""
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, prefix=f".{path.name}.", delete=False) as handle:
            temporary = handle.name
            handle.write(data)
        os.replace(temporary, path)
    except OSError:
        if temporary is not None:
            with contextlib.suppress(OSError):
                os.unlink(temporary)
        return False
    return True


def formatter_cache_key(root: str) -> Path | None:
    cache_base = setting("XDG_CACHE_HOME")
    if not cache_base:
        home = setting("HOME")
        if not home:
            return None
        cache_base = f"{home}/.cache"
    directory = Path(cache_base) / "claude-format"
    directory.mkdir(parents=True, exist_ok=True)
    # Match the historical md5 of the project root followed by echo's newline.
    return directory / hashlib.md5(os.fsencode(root) + b"\n").hexdigest()


def load_detection(root: Path, cache_file: Path) -> Detection | None:
    """Return the cached detection, or None when a watched config is newer or the record is malformed."""
    try:
        cache_mtime = cache_file.stat().st_mtime_ns
        for name in WATCHED_CONFIGS:
            config = root / name
            if config.is_file() and config.stat().st_mtime_ns > cache_mtime:
                return None
    except OSError:
        return None
    data = read_json_file(str(cache_file))
    if not isinstance(data, dict):
        return None
    # Reject malformed legacy records, including values Bash could not represent.
    bool_fields = ("HAS_PRETTIER", "HAS_BIOME", "HAS_ESLINT", "HAS_BLACK", "HAS_RUFF", "HAS_NX")
    if any(not isinstance(data.get(name), bool) for name in bool_fields):
        return None
    for name in ("FORMAT_SCRIPT_NAME", "CLAUDE_FORMATTER"):
        value = data.get(name)
        if not isinstance(value, str) or "\0" in value:
            return None
    return cast("Detection", data)


def detection_for(root: Path, cache_key: Path | None) -> Detection:
    if cache_key is None:
        return detect_formatters(root)
    cache_file = cache_key.with_suffix(".cache.json")
    cached = load_detection(root, cache_file)
    if cached is not None:
        return cached
    detected = detect_formatters(root)
    write_private_file(cache_file, json.dumps(detected).encode())
    return detected


def formatter_candidates(
    ext: str, abs_path: str, root: str, detected: Detection, untrusted: bool
) -> Iterator[tuple[str, str, list[str]]]:
    """Yield each formatter once, in the order it should be tried."""
    if ext in WEB_EXTENSIONS:
        if detected["HAS_BIOME"]:
            yield "Biome", "biome", ["format", "--write", abs_path]
        label = "Prettier" if detected["HAS_PRETTIER"] else "global Prettier"
        yield label, "prettier", ["--write", abs_path]
    elif ext in ("py", "pyi"):
        python_formatters = (
            (detected["HAS_RUFF"], "Ruff", "ruff", ["format", abs_path]),
            (detected["HAS_BLACK"], "Black", "black", [abs_path]),
        )
        for declared, label, executable, args in sorted(python_formatters, key=lambda entry: not entry[0]):
            yield label if declared else f"global {label}", executable, args
    elif ext in SYSTEM_FORMATTERS:
        label, executable, *options = SYSTEM_FORMATTERS[ext]
        yield label, executable, [*options, abs_path]

    if detected["HAS_NX"]:
        prefix = f"{root}/"
        relative = abs_path[len(prefix) :] if abs_path.startswith(prefix) else abs_path
        yield "Nx", "nx", ["format:write", f"--files={relative}"]
    script = detected["FORMAT_SCRIPT_NAME"]
    if script and not untrusted:
        yield f"npm run {script}", "npm", ["run", script]


def run_formatter(
    command: list[str], root: str, diagnostic_log: Path | None, env: dict[str, str] | None = None
) -> tuple[bool, bool]:
    """Run one attempt and return its success and whether it wrote a diagnostic."""
    env = os.environ.copy() if env is None else env
    env["PWD"] = root
    stderr = subprocess.PIPE if diagnostic_log is not None else subprocess.DEVNULL

    def start(args: list[str]) -> subprocess.Popen[bytes]:
        return subprocess.Popen(
            args, cwd=root, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=stderr
        )

    try:
        try:
            process = start(command)
        except OSError as error:
            if error.errno != errno.ENOEXEC:
                raise
            # Match Bash when the kernel cannot execute a script without a shebang.
            process = start(["/bin/bash", "--", *command])

        with process:
            captured = b""
            if process.stderr is not None:
                captured = process.stderr.read(DIAGNOSTIC_LIMIT)
                # Drain the rest before waiting so verbose formatters keep their exit status.
                while process.stderr.read(DIAGNOSTIC_LIMIT):
                    pass
            if process.wait() == 0:
                return True, False
    except OSError as error:
        captured = str(error).encode("utf-8", "backslashreplace")[:DIAGNOSTIC_LIMIT]
    return False, diagnostic_log is not None and write_private_file(diagnostic_log, captured)


def format_directive(command: str, root: str, diagnostic_log: Path | None) -> tuple[bool, bool]:
    if UNSUPPORTED_SHELL_SYNTAX.search(command):
        return False, False
    env = os.environ.copy()
    local_bin = Path(root) / "node_modules" / ".bin"
    if local_bin.is_dir():
        env["PATH"] = f"{local_bin}{os.pathsep}{env.get('PATH', os.defpath)}"
    return run_formatter(["bash", "-lc", command], root, diagnostic_log, env)


def format_file(file_path: str, abs_path: str, root: str) -> str:
    """Run the first formatter that succeeds and return the hook's JSON message.

    A trusted CLAUDE.md command runs alone, with no fallback when it fails. An untrusted one never runs, and the
    project's npm format script is then skipped too.
    """
    cache_key = None
    with contextlib.suppress(OSError):
        cache_key = formatter_cache_key(root)
    diagnostic_log = None
    if cache_key is not None:
        previous_log = cache_key.with_suffix(".last-error.log")
        with contextlib.suppress(OSError):
            previous_log.unlink()
        if setting("TRACKBED_AUTOFORMAT_DEBUG") == "1":
            with contextlib.suppress(OSError):
                cache_key.parent.chmod(0o700)
                diagnostic_log = previous_log

    detected = detection_for(Path(root), cache_key)
    directive = detected["CLAUDE_FORMATTER"]
    trust_file = resolve_path(
        "TRACKBED_AUTOFORMAT_TRUST_FILE", "XDG_CONFIG_HOME", ".config", "autoformat-trusted-roots"
    )
    trusted_roots = read_project_text(Path(trust_file)).split("\n") if directive and trust_file else ()
    trusted = any(line.strip(" \t\r\v\f") == root for line in trusted_roots)
    untrusted = bool(directive) and not trusted
    diagnostics_written = False
    if directive and trusted:
        success, diagnostics_written = format_directive(directive, root, diagnostic_log)
        result = "Formatted" if success else "Format command failed"
        message = f"{result} (CLAUDE.md: {directive})"
    else:
        ext = file_path.rsplit(".", 1)[-1].lower()
        path_entries = [os.path.join(root, entry) for entry in os.get_exec_path()]
        local_bin = os.path.join(root, "node_modules", ".bin")
        attempted = []
        for label, executable, args in formatter_candidates(ext, abs_path, root, detected, untrusted):
            paths = [local_bin, *path_entries] if executable in ("biome", "prettier", "nx") else path_entries
            resolved = shutil.which(executable, path=os.pathsep.join(paths))
            if resolved is None:
                continue
            success, wrote_diagnostic = run_formatter([resolved, *args], root, diagnostic_log)
            diagnostics_written |= wrote_diagnostic
            if success:
                message = f"Formatted with {label}"
                if not label.startswith("npm run "):
                    message += f": {file_path}"
                break
            attempted.append(label[7:] if label.startswith("global ") else label)
        else:
            if attempted:
                message = f"Formatter failed for .{ext} files (tried: {', '.join(attempted)})"
            else:
                message = f"No formatter configured for .{ext} files"
    if untrusted:
        if trust_file:
            message += f" CLAUDE.md formatter not run (project not in {trust_file}; add {root} to enable it)."
        else:
            message += f" CLAUDE.md formatter not run (set TRACKBED_AUTOFORMAT_TRUST_FILE and add {root} to enable it)."
    if diagnostics_written:
        message += f" Formatter diagnostics: {diagnostic_log}"
    return json.dumps({"systemMessage": message})


def run(payload: bytes) -> str:
    if not payload:
        return EMPTY_RESPONSE
    metadata = json.loads(payload)
    tool_input = metadata.get("tool_input") if isinstance(metadata, dict) else None
    file_path = tool_input.get("file_path") if isinstance(tool_input, dict) else None
    if not isinstance(file_path, str) or not file_path or "\0" in file_path:
        return EMPTY_RESPONSE
    if file_path.lower().endswith(SKIP_SUFFIXES) or file_path.endswith(LOCK_SUFFIXES):
        return EMPTY_RESPONSE
    if SKIP_DIRS.intersection(file_path.split("/")[:-1]):
        return EMPTY_RESPONSE

    # The Bash launcher supplies its logical working directory, including symlinks.
    abs_path = os.path.join(setting("PWD") or os.getcwd(), file_path)
    root = project_root(abs_path)
    if not Path(root).is_dir():
        return EMPTY_RESPONSE
    return format_file(file_path, abs_path, root)
