# Runner Commands and Idioms

Read only the section for each runner the scope uses. Prefer the project's own scripts and wrappers (`npm test`, `make test`, `nx test`, `tox`) and pass the runner's flags through them. Before using a flag, confirm that the project's installed version lists it in its `--help` output, and leave out a flag it does not list. Never add a dependency or change the project's configuration to get one of these features: record the missing check in the report instead.

`<skill-dir>` is `${CODEX_HOME:-$HOME/.codex}/plugins/cache/trackbed/trackbed/1.6.1/skills/test:refactor`, and `<tmp>` is the temporary directory from `speed.md`.

Each section gives:

- **Focused**: run one file or one test, for a round's checks and for running each test file alone. For regex filters, escape metacharacters in the test name first, including `(`, `)`, `.`, and `?`. For an exact match, wrap the escaped full name in `^…$`. Check that the intended test ran.
- **Shuffled**: run the scope's tests in random order.
- **Skip**: the marker for a pinned bug's correct-behaviour test.
- **Whole value / shape**: the deep-equality assertion, and how to match a value by its shape.
- **Timing**: the command for the speed pass in `speed.md`.

## Vitest

- **Focused:** `vitest run <file>`, or `vitest run <file> -t "<full test name>"`.
- **Shuffled:** `vitest run --sequence.shuffle <files>`.
- **Skip:** `it.skip(...)`.
- **Whole value / shape:** `toEqual` on the whole value, with `expect.stringMatching(/^…$/)` inside it for a shape.
- **Timing:** `vitest run --no-file-parallelism --reporter=<skill-dir>/scripts/vitest-speed-reporter.mjs > <tmp>/pass.log`, in the package. Reruns add the files `--over` lists.

## Jest

- **Focused:** `jest <file>`, or `jest <file> -t "<full test name>"`.
- **Shuffled:** `jest --randomize <files>`.
- **Skip:** `it.skip(...)`.
- **Whole value / shape:** `toEqual` on the whole value, with `expect.stringMatching(/^…$/)` inside it for a shape.
- **Timing:** only when the project already has `jest-junit`: `jest --runInBand --reporters=default --reporters=jest-junit`, with `JEST_JUNIT_OUTPUT_FILE=<tmp>/pass.xml` and `JEST_JUNIT_ADD_FILE_ATTRIBUTE=true`. Otherwise the suite's CPU time only.

## Playwright

- **Focused:** `playwright test <file>`, or `playwright test <file> -g "<test title>"`.
- **Shuffled and repeated, then serially:** `playwright test --retries=0 --shuffle --repeat-each=3 --fail-on-flaky-tests`, then `playwright test --retries=0 --workers=1`. `--shuffle` orders the files at random, and the tests within a file only in parallel mode.
- **Skip:** `test.skip(...)`.
- **Whole value / shape:** auto-retrying assertions on the page; `expect.poll(...).toEqual(...)` for a fake or a route.
- **Timing:** `playwright test --retries=0 --workers=1 --reporter=<skill-dir>/scripts/playwright-speed-reporter.mjs > <tmp>/pass.log`. The map's keys are paths relative to Playwright's `rootDir`. For the suite's CPU time, run the same command under `/usr/bin/time -p`.

## pytest

- **Focused:** `pytest <file>::<test>`, or `pytest <file>::<Class>::<test>`.
- **Shuffled:** with `pytest-randomly` installed, every run is shuffled; with `pytest-random-order`, add `--random-order`. Otherwise pass the scope's test IDs, from `pytest --collect-only -q`, in a shuffled order: pytest runs explicit IDs in the order given.
- **Skip:** `@pytest.mark.skip(reason="bug: …")`.
- **Whole value / shape:** `assert actual == expected` on the whole value. For a shape, put a matcher object in the expected value whose `__eq__` returns whether `re.fullmatch` finds the pattern in the other value, or use `dirty-equals` (`IsStr(regex=...)`) when the project has it. `unittest.mock.ANY` matches anything, so it is not a shape.
- **Timing:** `pytest -o junit_family=xunit1 --junitxml=<tmp>/pass.xml`, adding `-n 0` when `pytest-xdist` is installed and `-p no:randomly` when `pytest-randomly` is. Per-file setup is not measured.

## Go

- **Focused:** `go test ./<package> -run '^TestName$'`, adding `/<subtest>` for a subtest.
- **Shuffled:** `go test -shuffle=on -count=1 ./...`.
- **Skip:** `t.Skip("bug: …")`.
- **Whole value / shape:** `cmp.Diff(want, got)` when the project uses `go-cmp`, otherwise `reflect.DeepEqual`. For a shape, check the field with `regexp.MustCompile(...).MatchString`, copy it into `want`, then compare whole.
- **Timing:** JUnit only through a tool the project already uses, such as `gotestsum --junitfile <tmp>/pass.xml`. Otherwise the suite's CPU time only.

## Rust

- **Focused:** `cargo test <exact test path> -- --exact`.
- **Shuffled:** no stable option in `cargo test`; record shuffled runs as unavailable. Add `-- --test-threads=1` to run tests one after another.
- **Skip:** `#[ignore = "bug: …"]`.
- **Whole value / shape:** `assert_eq!` on the whole value. For a shape, check the field with a regex the project already depends on, copy it into the expected value, then compare whole.
- **Timing:** `cargo nextest run` with a JUnit profile when the project already configures one. Otherwise the suite's CPU time only.

## Node's Test Runner

- **Focused:** `node --test --test-name-pattern="<name>" <file>`.
- **Shuffled:** `node --test --test-randomize <files>`.
- **Skip:** `it.skip(...)` or `test(name, { skip: "bug: …" }, fn)`.
- **Whole value / shape:** `assert.deepStrictEqual` on the whole value. For a shape, `assert.match` on the field, copy it into the expected value, then compare whole.
- **Timing:** `node --test --test-concurrency=1 --test-reporter=junit --test-reporter-destination=<tmp>/pass.xml <files>`.

## Other Runners

| Runner | Shuffled | Skip | Timing |
| --- | --- | --- | --- |
| RSpec | `--order random` | `skip "bug: …"` | `rspec_junit_formatter`, when installed |
| PHPUnit | `--order-by=random` | `$this->markTestSkipped('bug: …')` | `--log-junit <tmp>/pass.xml` |
| JUnit 5 (Maven, Gradle) | With Maven, pass `'-Djunit.jupiter.testmethod.order.default=org.junit.jupiter.api.MethodOrderer$Random'` and `'-Djunit.jupiter.testclass.order.default=org.junit.jupiter.api.ClassOrderer$Random'`. Gradle has no command-line route, so record shuffled runs as unavailable there | `@Disabled("bug: …")` | The Surefire or Gradle test report directory |
| .NET (xUnit, NUnit, MSTest) | No built-in option | `[Fact(Skip = "bug: …")]`, `[Ignore("bug: …")]` | A JUnit logger, when installed |
| Mocha | No built-in option | `it.skip(...)` | A JUnit reporter, when installed |

Where a runner has no shuffle option, run the scope's tests in reverse order when the runner honours the order it is given, and say which you did.
