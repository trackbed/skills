# From messy branch to verified code

A shopper saves three mugs, leaves **Market Basket**, and restores just one. Find out why, decide what to fix, and verify the result without publishing. This is a standalone example: no Linear project or live shop required. The code and report excerpts are illustrative.

![Three mugs are saved. Before the fix only one returns; after it all three return.](../../site/public/images/cart-review.svg)

## 1. Start with a small branch

Use your own unpublished feature branch with a committed change and working tests. For this example, the [snapshot feature](tutorial-ship.md) is already on the base branch. The new branch adds `restoreCart` and also has an unrelated button-label change. Review includes staged, unstaged, and untracked files, so look at `git status --short` first.

The example branch contains this code in `cart.ts`:

```ts
function restoreCart(saved: CartItem[]) {
  return saved.map(({ productId }) => ({ productId, quantity: 1 }));
}
```

The existing test saves one item with quantity one. Can it catch the bug?

## 2. Review without edits

This command writes a report without editing source. `--no-diff-comments` keeps findings off the Conductor diff. Leave off `--loop` so you can inspect the evidence first.

**Claude Code**

```text
/trackbed:pr:code-review --no-diff-comments
```

**Codex**

```text
$trackbed:pr:code-review --no-diff-comments
```

Open `REVIEW_OVERVIEW.md` in the project root, or in `.context/` in a Conductor workspace where Git ignores that folder. First check **Coverage Status**. `INCOMPLETE` means you cannot treat an empty findings list as a clean review. If interrupted, see [resuming a review](review.md#resuming-interrupted-reviews-and-audits).

> **Important · CR-001 · `cart.ts`, `restoreCart`**  
> **Evidence:** `[{ productId: "mug", quantity: 3 }]` comes back with `quantity: 1`. The test would pass even if every quantity were discarded.  
> **Action class:** `gated_auto` · **Resolution status:** open
>
> **Suggestion · CR-002** — Rename the restore button for consistency.

**Decision:** Fix the lost quantity now; leave the label for a separate design discussion. If the review found nothing, stop and verify the scenario yourself. Don't ask for a fix just to produce a commit.

## 3. Fix the important finding only

This step edits files, runs fast checks, and commits eligible fixes locally. It does not push. On a branch with an open Pull Request it can also update your own description if a finding calls for it. Choose the local report if prompted. The filter selects **all** Important findings, just one in this example.

**Claude Code**

```text
/trackbed:pr:resolve-review --source local --severity important
```

**Codex**

```text
$trackbed:pr:resolve-review --source local --severity important
```

Inspect `git show --stat HEAD` and the updated report. Expect a `review:` commit touching `cart.ts` and `cart.test.ts`, not the button. Check the actual change:

```diff
- return saved.map(({ productId }) => ({ productId, quantity: 1 }));
+ return saved.map(({ productId, quantity }) => ({ productId, quantity }));
```

Look for a regression test that would fail with the old code. For example:

```ts
const saved = [{ productId: "mug", quantity: 3 }];
expect(restoreCart(saved)).toEqual([{ productId: "mug", quantity: 3 }]);
```

If a new failure persists after the repair attempt, the [resolver](usage/pr-resolve-review.md#what-you-get) offers a rollback rather than committing the broken fix. Check the working tree before retrying.

## 4. Verify the branch, not just the fix

Run `/trackbed:verify:run` in Claude Code or `$trackbed:verify:run` in Codex. This runs the project's checks without fixing failures. Here's an abbreviated example:

```text
Unit tests passed. Browser restore remains unverified.
Verification Summary:
- Linting: PASS
- Type Checking: PASS
- Unit Tests: PASS
- E2E Tests: SKIPPED (test server unavailable)
```

If the browser test is required, start the project's test server and rerun with `--force`. Check that the result now says `E2E Tests: PASS` for the current tree. If the project has no such test, try saving three mugs, reloading, and restoring them in a test environment. Record that as a manual check, not a passing automated suite.

**Done:** The fix is committed locally, the label suggestion remains open, and nothing was pushed. You can stop here. To publish later, [review the publishing options](usage/pr-create.md) first.
