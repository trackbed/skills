<!-- Adapted from marekkirejczyk/skills: skills/refactor-tests/route-handlers.md at commit daf174de8ff6f9e3d71c6b2034cd0b7f05e65310. MIT License, Copyright (c) 2026 Marek Kirejczyk; full notice in marekkirejczyk-skills-LICENSE. -->

# Route Handlers

A **route test** is a black-box, end-to-end test of one HTTP route. It starts the whole app as it runs in production: the framework serving the handlers, with the real configuration, services, and repositories, on a real database with the app's migrations. It replaces only the outside world: each service the app calls is a **fake**, a small HTTP server in the test's own process. A request goes in over HTTP, and the test checks the answer and what each fake received.

The handler stays thin: what it parses or checks is a pure function tested under `pure-functions.md`. Its route tests cover each outcome once, not each case.

These rules describe the target. Where the project's route tests use another established harness, such as an in-process test client, keep that harness unless the user asked for the change, and apply every rule it allows.

## Rules

1. **Whole app, nothing mocked.** Start the app once per file, before its tests, and stop it after them. The app reaches each outside service through a URL in its configuration, so the harness points those URLs at the fakes, as an environment would. A fake implements the endpoints the app calls, with the real API's authentication, and keeps what it receives in memory for the test to read. Add an endpoint to a fake when the app starts calling it.
2. **Black box.** A test touches the app only over HTTP. It never reads or writes the app's database or imports its modules. An effect the app keeps to itself shows through a **follow-up request**: the order now reads as paid, or the token just used now gets a 403.
3. **The request in the test.** Write the request out in the test, with its method, path, headers, and body, so the test reads as the request it sends. Helpers only arrange: they put data in a fake, or bring the app to a state through its own routes.
4. **Arrange through the front door.** Reach every state the way production does: through the app's routes and through what the fakes hold or send, such as a webhook the fake signs. For time passing, move only the clock the app reads, using a clock setting or the runner's date-only fake, while timers, sockets, and the database run on.
5. **Isolated data.** Every test works on records of its own, such as a customer, an order, or an ID no other test uses, and reads back only those from the fakes. A route that answers about everything, such as a batch job, gets a check that the test's own record is among the answers.
6. **One environment per file.** The app reads its configuration once, so a case that needs a setting unset, such as a secret not configured yet, gets a file of its own with the app started without it.
7. **One example per test.** One request under test per test, which differs from its neighbours' in one visible way, and that difference is what the test is about. Follow-up requests only observe.

Work the handler leaves for after its answer runs after the response: wait for its effect on a fake with the runner's polling assertion. Where it should do nothing, prove that the work after the answer has finished, by a signal the app already gives or a follow-up request, then check that no fake received anything.

## Cases

For each route, write a test for each of these that applies:

- **Every status code** the handler answers with, once. Test each further reason for a status where it is decided: a missing and a wrong token are two pure-function or service tests, and one 401 here.
- **Every outcome** of the request: what each outside service receives and what a follow-up request shows, including requests that change nothing.
- **An outside service down**, with its fake answering 503, and what the caller gets.
- **Work after the answer**: its effect, and that a request it ignores sends nothing.
- **Time passing**, for a route whose answer depends on it, such as an expiry or a timeout: one example on each side.
- **Every setting the handler itself reads**, set and unset. Test a setting passed on to a service or a pure function there.

## Speed

**Budget: 100 ms per test.** The usual causes:

- **Routes compiled on first request.** Build the app once per run.
- **Fixed sleeps**, in the test or the app.
- **Polling at a slow interval.** Give the polling assertion a short interval.
- **Real retry backoff or timeouts in the app.** Make the delay a setting the harness shortens.
- **An outside service with no fake**, waiting on DNS or a connection.
- **Deliberately expensive work**, such as password hashing at production cost.
- **Long arrange chains** through many routes.

## Naming

- The outer group is the method and path, such as `describe("POST /api/orders")` or the runner's equivalent, with `, without PAYMENTS_KEY` appended in a file with a setting unset.
- Each test starts with the status, then names the request in a few words: `201: an order with one item`, `401: no bearer token`, `409: an order paid twice`.

Read only the test names: they should list every status the route answers with.

## Shape

Shown in TypeScript with Vitest; write the same shape in the project's language and runner.

```ts
let app: TestApp;
beforeAll(async () => {
  app = await startApp();
});
afterAll(() => app.close());

describe("POST /api/orders", () => {
  it("201: an order with one item", async () => {
    const customer = addCustomer(app);

    const response = await fetch(`${app.url}/api/orders`, {
      method: "POST",
      headers: { authorization: `Bearer ${customer.token}` },
      body: JSON.stringify({ items: [{ sku: "mug", quantity: 1 }] }),
    });

    expect(response.status).toBe(201);
    const order = await response.json();
    expect(order).toEqual({ id: expect.stringMatching(UUID), total: 1200 });
    expect(app.payments.chargesFor(customer.id)).toEqual([
      { amount: 1200, currency: "gbp" },
    ]);
    const read = await fetch(`${app.url}/api/orders/${order.id}`, {
      headers: { authorization: `Bearer ${customer.token}` },
    });
    expect(await read.json()).toEqual({ ...order, state: "paid" });
  });

  it("401: no bearer token", async () => {
    const response = await fetch(`${app.url}/api/orders`, {
      method: "POST",
      body: JSON.stringify({ items: [{ sku: "mug", quantity: 1 }] }),
    });

    expect(response.status).toBe(401);
    expect(await response.json()).toEqual({ error: "unauthorized" });
  });
});
```

`startApp` starts the fakes, the database, and the app, and points the app's configuration at them. `addCustomer` puts a customer of the test's own in the fakes.
