<!-- Adapted from marekkirejczyk/skills: skills/refactor-tests/services.md at commit daf174de8ff6f9e3d71c6b2034cd0b7f05e65310. MIT License, Copyright (c) 2026 Marek Kirejczyk; full notice in marekkirejczyk-skills-LICENSE. -->

# Services

A **service test** builds the service with a **fake** for each dependency that leaves the process, such as a repository, a vendor client, or the mailer. It calls one public method and checks what came back and what each fake now holds. Everything inside the process runs for real.

The service stays thin: each decision it makes is a pure function tested under `pure-functions.md`. Its tests cover each outcome once, not each case of a decision.

## Rules

1. **Real inside, fakes at the edge.** Pure functions and other services run for real, built the same way. Only a dependency that leaves the process gets a fake. Build the service directly in a `setup` helper in the test file, never from the app's configuration, container, or singletons.
2. **One fake per port, typed against it.** A repository's fake implements the repository's interface, lives next to it, and keeps its rows in public collections. A vendor's fake implements the app's own interface for that vendor, records what it receives, and returns canned answers; never fake a vendor SDK's types. Do not patch modules (`vi.mock`, `jest.mock`, `unittest.mock.patch` on the module under test) or pass a mock function for a constructor dependency. Every test file that needs an area's fake shares the one fake, never a copy.
3. **A fake passes the round trips.** A repository fake does what the repository guarantees and nothing more, including what its locks guarantee, because the service relies on it. Run the repository's round-trip suite against both the repository and its fake (`round-trips.md`) so the fake cannot drift. A guard in the fake that no round trip covers is untested: add the round trip. Where the project has no round-trip harness, keep the fake, and report the missing round trips instead of building a database setup (`push-down.md`).
4. **Check state, not calls.** Assert what the method returned, then the state of each fake it changed, each compared whole: a row written, an email sent, a charge created. Assert a call only for a port that changes the outside world, as the fake's recorded list compared whole. Never assert that a read was or was not made, unless the read is itself the requirement, such as a read that costs money or counts against a rate limit; then the fake counts it and the test's name says why.
5. **Time and IDs are arguments.** The service takes the clock and any ID or token source through its constructor. The test fixes both and writes out the values they produce. Do not fake the runtime's timers in a service test. Match an ID by its shape only when the code cannot take it as an argument.
6. **Arrange through the service or the fake's rows.** Reach a state by calling the service's own methods, or by putting rows in the fake when no method creates them. Never read or set the service's private fields.
7. **Fresh fakes per test.** `setup` builds new fakes in every test; share only constants, so tests pass shuffled and alone.
8. **One example per test.** One call under test per test, which differs from its neighbours' in one visible way, and that difference is what the test is about.

## Cases

For each public method, write a test for each of these that applies:

- **Every outcome**: each kind of answer it returns, with the writes and sends that go with it, including a call that changes nothing, such as an unknown ID or an order that is no longer pending.
- **Every dependency failing**: each fake that can throw, and what the caller gets, what was left written, and what was logged. Capture the log and assert the error it records.
- **Repeats**: the same call twice, such as a duplicate webhook or a double click, and a call after one that failed halfway.
- **Time passing**, for an answer that depends on it: one example on each side, by setting the injected clock. The edges of the bound belong to the pure function that decides it.
- **Every setting it reads**, set and unset.

## Speed

**Budget: 5 ms per test on fakes, 50 ms for a test on a real database or subprocess.** Rule 1 stands, so the 50 ms budget is for tests that already exist, and each is a candidate to move onto fakes. Fresh fakes stay (rule 7), because a fake costs almost nothing. The usual causes:

- **A real database, Git, or other subprocess** where a fake belongs.
- **Real timers or sleeps.**
- **A heavy `setup`.**

## Naming

- The outer group is the class, such as `describe("OrderService")` or the runner's equivalent, with one nested group per method, such as `describe("placeOrder")`.
- Each test names the example in a few words: `an order with one item`, `an unknown customer`, `payments down`.

Read only the group and test names: they should list every method and every outcome of each.

## Shape

Shown in TypeScript with Vitest; write the same shape in the project's language and runner.

```ts
const NOW = new Date("2026-10-30T12:00:00Z");
const ORDER_ID = "0f8e2d3c-4b5a-4c6d-8e7f-9a0b1c2d3e4f";

function setup() {
  const orders = new FakeOrderRepository();
  const payments = new FakePayments();
  const service = new OrderService(
    orders,
    payments,
    () => NOW,
    () => ORDER_ID,
  );
  return { service, orders, payments };
}

describe("OrderService", () => {
  describe("placeOrder", () => {
    it("an order with one item", async () => {
      const { service, orders, payments } = setup();

      const result = await service.placeOrder({
        customerId: "customer-1",
        items: [{ sku: "mug", quantity: 1 }],
      });

      expect(result).toEqual({ id: ORDER_ID, total: 1200 });
      expect(orders.rows).toEqual([
        {
          id: ORDER_ID,
          customerId: "customer-1",
          total: 1200,
          state: "pending",
          placedAt: NOW,
        },
      ]);
      expect(payments.charges).toEqual([
        { orderId: ORDER_ID, amount: 1200, currency: "gbp" },
      ]);
    });

    it("payments down", async () => {
      const { service, orders, payments } = setup();
      payments.failNext(new Error("503"));

      await expect(
        service.placeOrder({
          customerId: "customer-1",
          items: [{ sku: "mug", quantity: 1 }],
        }),
      ).rejects.toEqual(new Error("503"));
      expect(orders.rows).toEqual([]);
    });
  });
});
```

`FakeOrderRepository` lives next to `OrderRepository` and passes its round trips. `FakePayments` implements the app's `Payments` interface and records each charge.
