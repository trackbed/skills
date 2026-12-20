<!-- Adapted from marekkirejczyk/skills: skills/refactor-tests/SKILL.md (Assertions, Refactoring) at commit daf174de8ff6f9e3d71c6b2034cd0b7f05e65310. MIT License, Copyright (c) 2026 Marek Kirejczyk; full notice in marekkirejczyk-skills-LICENSE. -->

# Refactoring Rules

## Semantics

A refactor keeps the code's **semantics**: every caller sees the same answers, errors, writes, and calls as before. Within that, change anything in scope, tests and application code alike, interfaces as well as implementations: rename, move, split, merge, extract a pure function, or change a signature together with every caller.

## Rounds

Work in **rounds**: one change at a time, green before the next.

1. Name the round's change in one line, and list the files it will touch.
2. When the round splits tests or gives each example fresh state, price it first: multiply the new test count by the setup cost per test (`speed.md`). If the result breaks a budget, make the setup cheap first, in an earlier round.
3. Save a copy of each file the round will touch, and note the files it will create, in a temporary directory outside the repository.
4. Make the change.
5. Run the project's lint and type check for the touched files, and the focused tests: the tests the round touched and the tests that exercise the code it touched.
6. Green: the round is done. Red: the round changed behaviour. Restore the saved copies, delete the files it created, and take a smaller step.

A test outside scope that goes red after a round also means the round changed behaviour.

## Splitting

Split big files as part of the refactor. Above all, move helper functions out of the class or file that uses them into modules grouped by subject, such as an order's state changes in one module and the text of its emails in another, each with its own test file. Each module then has one subject, and its tests read as its list of cases. A split is a round like any other, priced before it is made, because it multiplies whatever each test pays for setup.

## Bugs Found: Pin, Then Skip

A change of behaviour, such as a bug found or a case handled differently, is outside the refactor. Report it, and leave the code as it behaves today, with a test that pins today's behaviour. Next to it, write the test for the correct behaviour, which fails, and skip it with the runner's skip marker (`runners.md`). Name both for the bug, so the fix only has to unskip one and delete the other. Shown in TypeScript with Vitest:

```ts
it("a negative amount (today: £-5)", () => {
  expect(formatPounds(-500)).toEqual("£-5");
});

it.skip("a negative amount (bug: should read -£5)", () => {
  expect(formatPounds(-500)).toEqual("-£5");
});
```

Before skipping it, run the correct-behaviour test once and confirm it fails for the reason its name gives.

## Assertions

Write one assertion per thing a test checks, in the order a reader asks about them: what came back, then each effect. Each failure then names the one thing that broke. Compare each thing whole, with the runner's deep-equality assertion on the whole value, and keep unrelated values out of a shared collection. Shown in TypeScript with Vitest:

```ts
expect(response.status).toBe(201);
expect(await response.json()).toEqual({
  id: expect.stringMatching(UUID),
  total: 1200,
});
expect(payments.charges).toEqual([{ amount: 1200, currency: "gbp" }]);
```

Write out every value the test can know: an error message, a URL built from an ID it has, or a time it set. Match a value it cannot know, such as a generated ID, a token, or a session URL, by its **shape**: a pattern of 64 hex characters for a 32-byte hex token, or a UUID pattern for an ID. A shape fails on an empty string, a wrong format, or a value in the wrong field. A type-only matcher, such as `expect.any(String)` or a matcher that accepts any value, passes them all, so do not use one where a shape exists. `runners.md` lists each runner's whole-value and shape idioms.

On a page, a browser test uses auto-retrying assertions instead of comparing a value it has read once (rule 3 of `browser.md`).
