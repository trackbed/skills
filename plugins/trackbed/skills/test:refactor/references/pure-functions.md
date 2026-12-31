<!-- Adapted from marekkirejczyk/skills: skills/refactor-tests/pure-functions.md at commit daf174de8ff6f9e3d71c6b2034cd0b7f05e65310. MIT License, Copyright (c) 2026 Marek Kirejczyk; full notice in marekkirejczyk-skills-LICENSE. -->

# Pure Functions

A **pure function** computes its output from its input alone: no I/O, no clock, no randomness, and no state it changes. Its tests are a table of examples: this input gives that output.

## Rules

1. **Pure first.** Most decisions live in pure functions, at every layer: domain logic and the helpers of services, repositories, route handlers, and UI. Classes, I/O, and framework code stay thin: they gather the input, call the pure function, and act on its output. Pass what would make a function impure, such as the time or a generated ID, in as an argument.
2. **Input, call, output.** Each test builds the input, calls the function once, and compares the whole output with an expected value. Write both the input and the expected output in the test as literal values.
3. **One example per test.** Each example differs from its neighbours in one visible way, and that difference is what the test is about. A table-driven or parametrized test counts as one test per row when each row has its own name.
4. **Tested directly.** Test each pure function by calling it, in its own module's test file, and not only through the class that calls it.

## Cases

For each non-trivial pure function, write a test for each of these that applies:

- **Every branch**: one example per path through the function.
- **Every edge of a bound**: one example just inside, one just outside, and one exactly on it.
- **Empty and full input**: an empty string, list, or object, and one with every optional field set.
- **Values at a type's edge**: zero, a negative number, the longest allowed string, and characters outside ASCII.

A trivial function, such as a one-line rename, getter, or pass-through, needs no test of its own.

## Speed

**Budget: 5 ms per test.** A pure function has nothing to wait for. One over budget has hidden I/O or a very large input; find out which.

## Naming

- The outer group is the function, such as `describe("slugOf")` or `class TestSlugOf`. A module of several functions gets one group per function.
- Each test names the example input in a few words: `a plain title`, `a title that ends in punctuation`.

## Shape

Shown in TypeScript with Vitest; write the same shape in the project's language and runner.

```ts
describe("slugOf", () => {
  it("a plain title", () => {
    expect(slugOf("Show mileage as a chart")).toEqual(
      "show-mileage-as-a-chart",
    );
  });

  it("a title that ends in punctuation", () => {
    expect(slugOf("Fix: plates!")).toEqual("fix-plates");
  });
});
```
