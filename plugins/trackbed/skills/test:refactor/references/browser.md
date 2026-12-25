<!-- Adapted from marekkirejczyk/skills: skills/refactor-tests/browser.md at commit daf174de8ff6f9e3d71c6b2034cd0b7f05e65310. MIT License, Copyright (c) 2026 Marek Kirejczyk; full notice in marekkirejczyk-skills-LICENSE. -->

# Browser Tests

A **browser test** drives a real browser through the whole app, as a person would: the production build with its real configuration, services, and repositories, on a real database with the app's migrations, and each outside service replaced by a **fake**. A test of browser-side code with its dependencies mocked is a unit test, whatever its file is called.

The rules name Playwright's features. For Cypress, WebDriver, or another browser tool, apply each rule through that tool's equivalent, and report a rule the tool cannot follow.

Browser tests are the slowest and the fewest. Push down leaves one journey per critical flow here, and what needs a real browser. Every decision and edge case is proved at a faster level, and these tests prove that the pieces work together.

Browser tests are **optional**. This file applies to the browser tests already in scope, and its **Cases** to the flows they cover. A project or flow without browser tests stays without them, and a missing one is not a gap. **Never add the first browser test to a project**, nor a browser tool, its configuration, or a web server for it: a case only a browser could prove goes in the report as untested.

## Rules

1. **Whole app, outside world faked.** The app runs from a production build, made once and reused until the app's own code changes. The runner starts it and each fake once for the whole run, shared by every test and worker, with the app's configuration pointing at the fakes. In Playwright that is `webServer`, with `reuseExistingServer: !process.env.CI` to keep a running server between local runs. A round that changes only tests rebuilds nothing. A fake here is a server of its own, because the app runs in its own process and workers share no memory: it implements the endpoints the app calls, with the real API's authentication, and has a read endpoint that answers what it received for one record. Request interception (`page.route`) reaches only the requests the browser makes, so use it for third parties the page calls itself, such as analytics or a widget's scripts. The run sends nothing to the real outside world.
2. **Black box, as the user sees it.** Find each element by role, then label, then text, such as `getByRole("button", { name: "Pay" })`, narrowed by chaining or filtering. Locators name what the user sees, independent of CSS classes, XPath, and position. An element with no accessible name gets a test ID, and the missing name goes in the report. A test reaches the app only through the browser and its HTTP routes, never its database or modules.
3. **Auto-retrying assertions.** Assert on the page with assertions that retry until true, such as `await expect(locator).toBeVisible()`, in place of reading a value once. Read a fake or a route with a polling assertion (`expect.poll`). Every wait is an assertion on the thing waited for, which replaces fixed timeouts and waiting for network idle. Where the project lints TypeScript, `@typescript-eslint/no-floating-promises` makes a missing `await` fail.
4. **The journey in the test.** Write each navigation, click, fill, and assertion in the test, in the user's order, so the test reads as the journey. Fixtures and helpers only arrange. Where the project has page objects, they find elements and act, and every assertion stays in the test.
5. **Arrange over HTTP.** Only the flow under test goes through the UI. Reach its starting state through the app's routes with a request client that shares the browser's cookies (`page.request`), and through what the fakes hold. One test signs in through the UI; every other test starts signed in, through a request or a saved session (`storageState`), with one account per worker when tests change server state.
6. **Isolated data, clean start.** Every test works on records of its own and reads back only those from the fakes. Each starts in a fresh browser context and runs alone in any order. A flow spread across serial tests becomes one journey.
7. **One journey per test.** One flow, from its start to its outcome. It has as many steps and assertions as the flow has, with one assertion per thing a step shows.
8. **Time.** A browser clock (`page.clock`) moves only the browser's time: fix it for what the page computes itself, such as a countdown or a date it formats. A case that depends on the server's clock moves to a route test, where the test controls it.
9. **A retry is a failure to fix.** Retry on CI only, with a trace on the first retry. A test reported as flaky has a cause to find: a wait on the wrong thing, shared data, or a race in the app, which is a bug to report. Retries and timeouts stay at their values.

## Cases

For each critical flow in scope, write a test for each of these that applies:

- **The flow, once, to its outcome**: what the user sees at the end, what each fake received, and what is still there after a reload.
- **One failure the user recovers from**, such as a declined payment followed by a successful one.
- **What only a real browser proves**, where the flow depends on it: the first click after hydration, a redirect to a third party and back, cookies or storage across a reload or a second tab, focus and keyboard use, or a layout that changes at a breakpoint.
- **Signing in through the UI**, once.
- **An accessibility scan**, where the project already has a scanner such as `@axe-core/playwright`, at each page the journey reaches, once its state is showing, expecting no violations. A clean scan proves only that the problems it checks for are absent. A violation is a bug: pin it by disabling that one rule in the scan, next to a skipped test that scans with the rule on. Note a project without a scanner in the report.

Prove each validation message, status code, and format at a faster level. Screenshot assertions and extra browser projects stay where the project already has them, and a refactor adds neither.

## Running

Browser tests run under their own runner in place of the unit test command, for each round and for the final check. They pass with retries off, shuffled and repeated, then serially on one worker. `runners.md` gives the Playwright commands.

## Speed

**Budget: 3 s per test.** The file level has no budget here: the web server and the sign-in setup are paid once per run, and the build once per change to the app's code. Measure as `speed.md` says, in a table of its own with a `Browser` category at `"budget_ms": 3000` and a category with no budget for setup projects.

The usual causes:

- **Signing in through the UI** in every test.
- **Arranging by clicking** what a request could set up.
- **A dev server** compiling each route on first visit.
- **Rebuilding the app** for a round that changed only tests.
- **Fixed sleeps**, fixed timeouts, or waiting for network idle.
- **Real third-party requests** the page waits on: stub them with request interception.
- **Trace or video always on.**

## Naming

- The outer group is the flow, such as `test.describe("Checkout")`.
- Each test names who does what, and its outcome: `a customer buys a mug`, `a declined card, then a good one`.

Read only the group and test names: they should list every critical flow and every case of each.

## Shape

Shown with Playwright.

```ts
test.describe("Checkout", () => {
  test("a customer buys a mug", async ({ page, payments }) => {
    const customer = await signUp(page.request);

    await page.goto("/basket");
    await page.getByRole("button", { name: "Pay £12.00" }).click();

    await expect(
      page.getByRole("heading", { name: "Order confirmed" }),
    ).toBeVisible();
    await expect
      .poll(() => payments.chargesFor(customer.id))
      .toEqual([{ amount: 1200, currency: "gbp" }]);
    await page.reload();
    await expect(page.getByText("Paid")).toBeVisible();
  });
});
```

`signUp` creates a customer through the app's own route, and its session cookie lands in the browser. `payments` is a fixture that reads what the fake payments server received.
