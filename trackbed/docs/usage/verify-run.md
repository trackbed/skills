# verify:run

Run your project's checks on affected code before calling work done. It discovers commands from instructions, CI, or project type and continues after failures. For CI fixes use `trackbed:pr:fix-ci`.

**What this changes:** Runs checks without fixing or reformatting source. Can cache commands under `.context/`. An optional regression check temporarily stashes the fix; integration tests may change test data.

## Before you run it

- The project names its checks in an instruction file such as `AGENTS.md` or `CLAUDE.md`, or in its CI configuration, or it is an Nx, .NET, Node.js, Python, Go, or Rust project. Otherwise the run stops with `No verification commands found`.
- Base resolution requires `git` and `python3`. The skill uses `jq` to inspect JSON and cache discovery. A check whose project tool is missing is reported as `SKIPPED`.

## Options

| Option | Effect |
| --- | --- |
| `--fast` | Run the quick tier for iterating: the project's documented fast loop, or else formatting, linting, type checking, and unit tests on the affected code. Cannot be combined with `--full`. |
| `--full` | Run the complete tier: the project's documented sweep for before a push or Pull Request, or else every check that applies. This is the default. |
| `--force` | Run the checks even when a passing run from this session already covers the same working tree, and look up the project's commands again instead of using the saved ones. |
| `--base <branch>` | Compare against `<branch>` instead of the detected base branch. |
| `--base-commit <oid>` | Pin the comparison to a local commit using its full lowercase ID (40 characters for SHA-1 or 64 for SHA-256). Needs `--base`. |

## Examples

```text
# Run the full set of checks on the code your changes affect
/trackbed:verify:run

# Run the quick tier while you iterate
/trackbed:verify:run --fast

# Run the full tier and compare against the develop branch
/trackbed:verify:run --full --base develop

# Run the checks again although the same tree already passed in this session
/trackbed:verify:run --force
```

## What you get

- A first-line verdict naming any failed checks and the first error to investigate. When a required check was skipped, the verdict says what remains unverified.
- A `Verification Summary` with the tier, the ID of the working tree it covers, and the base it compared against.
- A result per check: `PASS`, `FAIL`, or `SKIPPED`. Failed checks quote their errors with file paths and line numbers.
- `REUSED` when a passing run from this session still covers the requested tier, tree, scope and applicable base. If an ignored input such as a generated client changed or its state is unknown, the checks run again.
- Ask for per-check evidence to see which attempt ran each check, the tree it covered and how relevant inputs were compared. After a fix, a caller can carry an earlier pass only when it explains why the fix cannot affect that check.
- A saved copy of the discovered commands under `.context/verify-run/` when Git ignores that folder. Check results stay in the session.

Integration and end-to-end suites can change databases or need running services, so the skill skips them when the environment is not prepared and asks you when in doubt. One optional check does touch your files: to prove that a regression test fails without its fix, the skill stashes the fix, restores it, and leaves the stash entry for you to remove. See [Verification](../shipping.md#verification).
