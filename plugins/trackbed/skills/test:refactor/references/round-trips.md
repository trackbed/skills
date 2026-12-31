<!-- Adapted from marekkirejczyk/skills: skills/refactor-tests/round-trips.md at commit daf174de8ff6f9e3d71c6b2034cd0b7f05e65310. MIT License, Copyright (c) 2026 Marek Kirejczyk; full notice in marekkirejczyk-skills-LICENSE. -->

# Database Round Trips

A **round trip** checks that a repository stores data faithfully: write an item through the repository under test, read it back through the same repository, and compare the result with the item.

## Rules

1. **Short.** Build the item, write it, read it back, and compare the whole value: two to four lines in the test, with every step visible.
2. **Plain repository.** A repository puts data in and gets data out, so a round trip tests storage, never behaviour. Filtering, state changes, and choosing between cases belong in the service and are tested there with fakes. Extract logic written in the repository's own language, such as row mapping, unchanged into a pure function with its own tests. Logic in SQL stays in the round trips, tested by its filter edges; report it when it belongs in the service.

   The one exception is **locking**. A repository may read a row, apply a change, and write it under a lock (`SELECT … FOR UPDATE` in a transaction), because the lock is a storage guarantee. Any non-trivial decision made under the lock is a pure function in its own module with its own tests, and the repository only calls it. Give each guarantee the lock makes one test of its own, named for the guarantee: `a change sees what is stored`, `two claims at once create one order`.

3. **Whole value.** The read-back equals the item written, compared whole.
4. **One example per test.** Each item differs from its neighbours in one visible way, and that difference is what the test is about: nullable columns all null against all filled, an empty JSON column against a full one, a value at a type's edge.
5. **Isolated data.** Every test writes items with keys of its own: its own ID and its own value in every unique or looked-up column, such as a customer's email. It then reads back only what it wrote. A query over many rows gets a range of its own too, such as a time window or a customer no other test writes for. Tests then pass in any order, alone or together, on a database other tests have already written to.
6. **The fake too.** When a repository has an in-memory fake for service tests (`services.md`), the same round trips run against both: one list of cases, run once per implementation with the runner's parametrized groups. A case the fake fails is a fake to fix, never a case to skip.

## Cases

For each repository method, write a test for each of these that applies:

- **Every shape of a stored item**: nullable columns all filled and all null, an empty and a full JSON column, and each value of an enum column that a later query or lock reads.
- **Every way to read it back**: by each key the repository looks items up by.
- **A missing item**: an unknown key, read back as the repository's empty answer.
- **Every edge of a query's filter**: one item just inside each bound, one just outside, and one exactly on it; one item per condition the filter rejects on.
- **Every guarantee a lock makes**: the change sees what is stored, the change is written, a change that returns nothing writes nothing, and two changes at once apply one after the other.

## Speed

**Budget: 50 ms per test.** The usual causes:

- **Migrations run per file or per test.** Run them once per run into a template, then start each file from it: a Postgres template database (`CREATE DATABASE … TEMPLATE`), a copied SQLite file, or an in-process database's saved data directory, such as PGlite's `dumpDataDir` and `loadDataDir`.
- **Many writes** where one proves the point.
- **Sleeps in lock tests.** Make the second change wait on the first with a promise, a barrier, or an event.

## Naming

- The outer group is the class, such as `describe("OrderRepository")` or the runner's equivalent.
- A nested group names the round trip and its subject, such as `describe("order round trip")`: one per entity, or one per method when methods store different things.
- Each test names the example item in a few words: `a new order`, `a paid order with every item`, `an order with every optional field empty`.

Read only the group and test names: they should tell you what is covered and why each example differs from the others.

## Shape

Shown in TypeScript with Vitest; write the same shape in the project's language and runner.

```ts
describe("OrderRepository", () => {
  describe("order round trip", () => {
    it("a new order", async () => {
      await repository.save(NEW_ORDER);
      expect(await repository.order(NEW_ORDER.id)).toEqual(NEW_ORDER);
    });

    it("a paid order with every item", async () => {
      await repository.save(PAID_ORDER);
      expect(await repository.order(PAID_ORDER.id)).toEqual(PAID_ORDER);
    });
  });
});
```

`NEW_ORDER` and `PAID_ORDER` carry different IDs and customers, so neither test can read the other's order. The database runs the app's own migrations once per run into a template, starts from that template once per file, and is shared by the file's tests.
