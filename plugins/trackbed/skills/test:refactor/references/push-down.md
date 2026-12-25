<!-- Adapted from marekkirejczyk/skills: skills/refactor-tests/SKILL.md (Push down) at commit daf174de8ff6f9e3d71c6b2034cd0b7f05e65310. MIT License, Copyright (c) 2026 Marek Kirejczyk; full notice in marekkirejczyk-skills-LICENSE. -->

# Push Down

Move each test to the fastest level that can prove what it checks. Be aggressive: a test stays at a slow level only for what the table below says only that level can prove.

The ladder, fastest first: pure function, service, route handler or component, browser. Round trips sit beside services and prove storage. For each test in scope that is not a pure-function test, try the fastest rung first and stop at the first that can prove what the test checks.

## Verdicts

Write a one-line **verdict** per test in your working notes:

- **stays**: what only this level proves.
- **moves**: to which level, and the test it becomes.
- **removed**: the faster or same-level test that already covers it.

| Level | Stays at this level | Moves down |
| --- | --- | --- |
| Browser | One journey per critical flow, and what needs a real browser | Edge cases and logic, to route or component tests |
| Route handler | Each status code once, each outside service's wiring, and each follow-up effect | Every further reason for a status |
| Service | Each outcome once, and what lands in the fakes | Decisions, to pure functions |
| Round trip | SQL behaviour, filter edges, and locks | Row mapping written in the app's language |
| Component | Rendering and interaction | Formatting and state logic |

A level the project has no harness for is not a rung. Do not build a missing harness, such as a whole-app route harness or a database setup for round trips, unless the user asked for it: tests stay at the fastest level an existing harness reaches, and the missing harness goes in the report.

## Extract to Test

Pull out a small pure function when the code holds a real decision, such as a branch, a calculation, or a parse, and the function gets a name from the domain. Move the code unchanged, as a refactoring round, and keep it reachable through its module's real interface. A pass-through, or a private helper made public only for a test, stays where it is. When a test can move only by changing logic, its verdict is _stays_.

## Remove Duplicates

Remove a test whose every assertion a faster or same-level test already proves, slowest first. Search every test that exercises the code in scope, not only the tests in scope. Change and delete only tests in scope; report an out-of-scope duplicate with the faster test that covers it.

## Removal Proof

A test moves or goes only after this proof, run once for each thing it asserted:

1. Name the test that covers it. Write that test first if it does not exist yet.
2. Run the named covering test without the original test and confirm it passes. Temporarily break that behaviour in the code and repeat the same run. The named covering test must fail on that assertion.
3. Always revert the break, confirm the code is byte-for-byte what it was, and check that the covering test passes again.

If only another test fails, the proof is missing and the verdict is _stays_. Keep the break small and local, never commit it, and never leave it in place across rounds.
