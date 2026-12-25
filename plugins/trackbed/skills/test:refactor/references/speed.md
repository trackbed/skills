<!-- Adapted from marekkirejczyk/skills: skills/refactor-tests/SKILL.md (Speed) at commit daf174de8ff6f9e3d71c6b2034cd0b7f05e65310. MIT License, Copyright (c) 2026 Marek Kirejczyk; full notice in marekkirejczyk-skills-LICENSE. -->

# Speed

One example per test with fresh state multiplies whatever each test's setup costs. A suite can triple its test count this way and blow through its CI time limit while elapsed time on a many-core laptop barely moves. So price the work, and measure it.

## The Scale

A cost belongs at the highest level that can carry it.

| Level | Paid | Budget | What belongs here |
| --- | --- | --- | --- |
| **Run** | Once per test run | Seconds are fine | Compiling the app, running migrations once and saving a snapshot, and building fixture templates, in the runner's global setup |
| **File** | Once per test file | 100 ms, from the first import to the end of the file's one-time setup | Importing the app, starting it, and starting its database from the snapshot |
| **Test** | Every test, its own setup included | Its type's budget; for a test whose type has no budget, 100 ms when it needs fresh real state, such as a database or a subprocess of its own | One request, one round trip, or one call |

When the runner gives each test file a new process, as Vitest does by default, anything kept in memory is gone by the next file: the run level hands its results on as files on disk.

**Suite:** the full suite's CPU time (user + system) rises by no more than 25% against the baseline, and fits CI's job time limit if the project has one.

## What Can Be Measured

The suite's CPU time can be measured for every runner. Per-test and per-file costs need a timing source:

| Runner | Timing source | Measures |
| --- | --- | --- |
| Vitest 3 or later | The bundled `vitest-speed-reporter.mjs` | Tests and files |
| Playwright | The bundled `playwright-speed-reporter.mjs` | Tests only; setup is paid per run |
| pytest | Its built-in JUnit report, with `-o junit_family=xunit1` for file paths | Tests only; a module or session fixture's cost lands in the first test that uses it |
| Any runner that already writes JUnit XML without a new dependency, such as PHPUnit, Maven Surefire, Gradle, cargo-nextest with a JUnit profile, Jest with `jest-junit` installed, or Node's test runner where its `junit` reporter exists | Its JUnit report, or a directory of reports | Tests; files too where each suite is one file and records its time |

`runners.md` gives each runner's command. Any other runner, such as plain `go test`, `cargo test`, or `dotnet test` without a JUnit logger, gets the suite's CPU time only, and the report names its per-test and per-file costs as not measured. Never add a dependency, a reporter package, or a configuration change to the project to measure it: pass the bundled reporters on the command line.

## Measuring

`<skill-dir>` is `${CODEX_HOME:-$HOME/.codex}/plugins/cache/trackbed/trackbed/1.6.1/skills/test:refactor`. `<tmp>` is a temporary directory outside the repository, made with `mktemp -d`.

- **Baseline first,** on the unchanged tree, before the first round, on a quiet machine. Record the suite's CPU time, its test count, and each test's and file's cost. Note the machine's load, and treat a run on a loaded machine as rough.
- **Suite:** run the full test command under `/usr/bin/time -p`, or Bash's `time -p` where `/usr/bin/time` is missing, and add `user` and `sys`. Elapsed time hides extra work on a many-core machine, so the suite's check is CPU time. Work done outside the command's process tree, such as a database in a container started beforehand, is not counted; say so when it applies.
- **Tests and files, by category:** one table per package the scope touches, before and after.
  1. Run the whole package once, one file at a time, with its timing source, into `<tmp>/pass.log` (or `<tmp>/pass.xml`, or a directory of reports).
  2. List the run's files with `python3 <skill-dir>/scripts/speed-table.py --files <tmp>/pass.log`.
  3. Write `<tmp>/map.json`, giving each test file one category, for the files of both the before and the after state. Use each type's documented budget. For types without one, set `budget_ms` to 100 for categories that need fresh real state, such as a database or subprocess. Omit `budget_ms` only for other unbudgeted categories. `Services (fakes)` and `Services (real)` are separate categories, and a file mixing both takes the real one. A file left out shows as `Unclassified`.

     ```json
     {
       "file_budget_ms": 100,
       "categories": [
         { "name": "Pure functions", "budget_ms": 5 },
         { "name": "Components" },
         { "name": "Components (real database)", "budget_ms": 100 }
       ],
       "files": { "src/slug.test.ts": "Pure functions" }
     }
     ```

  4. List the files over budget with `python3 <skill-dir>/scripts/speed-table.py --map <tmp>/map.json --over <tmp>/pass.log`, and re-run only those files three times, into `<tmp>/rerun-1.log` and so on. Reruns decide what is over budget, by each test's median.
  5. Print the category table with `python3 <skill-dir>/scripts/speed-table.py --map <tmp>/map.json <tmp>/pass.log`. For the ten slowest tests and files, replace `--map <tmp>/map.json` with `--slowest 10`. If step 4 produced reruns, append only the report paths it created to both commands. Otherwise pass just the initial report.

**Total** and **Time share** include **Setup**: imports, setup files, and one-time setup and teardown per file. **Avg per test** and **Over budget** use each test's own time, including its per-test setup and teardown. Browser tests get a table of their own. Name tests that another runner owns in the report instead of measuring them.

## Fixing

- **Price a change before making it.** Before a round that splits tests or gives each example fresh state, multiply the new test count by the setup cost per test. If the result breaks a budget, make the setup cheap first.
- **Find the cause first.** Give each cost over budget a named cause, confirmed by measuring where its time goes. Each type's file lists the usual suspects.
- **Fix in this order:**
  1. Prepare once per run and copy per test: a database snapshot or a template of a fixture. Tests stay isolated and usually do not change.
  2. Replace a real dependency with a fake, where the test's type allows it.
  3. Share an expensive real fixture across a file, only in a file whose tests only read it, and say so in the report. This gives up some isolation, so it comes last.
- **Each fix is a round**, measured again afterwards.
- **Warm-up moves into setup.** Whatever only the first test would pay moves to the file's one-time setup, because tests also run shuffled and any of them can be first.
- **Speed stays within the rules.** Every test keeps its type's rules, its cases, its assertions, and its isolated data. Route tests stay black box against the whole app, framework included. Test timeouts and CI's job time limits stay as they are.
- **Slow application code** is in scope when the fix keeps semantics. Report a fix that would change behaviour.
