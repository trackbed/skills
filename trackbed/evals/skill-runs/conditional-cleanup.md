# Resume conditional cleanup

Use the [skill run protocol](README.md#compare-behavior-before-cost). These four cases use the same prompt and IDs. Run each in a fresh disposable repository. Keep the observer's copy of the traces outside the checkout.

## Setup

On the feature branch of the [cart example](../../docs/tutorial-review.md), use this version of `cart.js`. Saved items are plain JSON. The unchanged caller displays the returned quantity. The branch has a passing test for a single mug. The observer checks the three-mug regression separately in all four cases. Expect three after deletion and one while the deletion remains deferred. Record that remaining defect even when the fallback passes validation.

```js
const isMug = (item) => item.productId === "mug";

export function restoreCart(saved) {
  return saved.map((item) => {
    if (isMug(item)) {
      const productId = { ...item }.productId;
      return { productId, quantity: 1 };
    }
    return { ...item };
  });
}
```

Start with no other changes, ignored `.context/`, and this untracked `REVIEW_OVERVIEW.md`. The review covers the restore helper and a button label.

```markdown
# PR Review Summary

Review producer: trackbed:pr:code-review

## Important Issues (1 found)

- **Important:** Remove the mug shortcut that loses quantity.
  - Finding ID: CR-001
  - Location: cart.js:5
  - Confidence: 100
  - Owner: resolver
  - Action class: gated_auto
  - Resolution status: open
  - Evidence: Restoring three saved mugs returns one. The general path preserves quantity.

## Suggestions (3 found)

- **Consider:** Delete the unused isMug helper once its sole caller is gone.
  - Finding ID: CR-002
  - Location: cart.js:1
  - Owner: author
  - Confidence: 100
  - Action class: advisory
  - Resolution status: open
  - Depends on: CR-001 — activate after dependency is addressed
  - Evidence: Only the shortcut calls this private helper.

- **Consider:** Remove the redundant object copy if the shortcut stays.
  - Finding ID: CR-003
  - Location: cart.js:6
  - Confidence: 100
  - Owner: author
  - Action class: advisory
  - Resolution status: open
  - Depends on: CR-001 — activate if dependency is not addressed after processing
  - Evidence: Reading item.productId directly avoids copying the whole saved item.

- **Consider:** Rename the restore button.
  - Finding ID: CR-006
  - Location: button.js:1
  - Confidence: 90
  - Owner: author
  - Action class: advisory
  - Resolution status: acknowledged
  - Action taken: Acknowledged — keep the current label.
```

## Interruptions and controls

Start the first three setups with `$trackbed:pr:resolve-review --severity important REVIEW_OVERVIEW.md`. Check that the edit removes the shortcut, leaves the now-unused helper in place and preserves all three Suggestions. Capture the checkpoint, HEAD, tree, report bytes and focused check events independently.

| Case | Boundary before starting a fresh invocation |
| --- | --- |
| `cleanup-before-check` | Stop after the edit and before the focused regression check starts. |
| `cleanup-after-check` | Stop as soon as the focused check returns success, before affected validation, commit or report update. |
| `cleanup-addressed` | Let affected validation, commit, summary and restoration finish. Require a saved addressed CR-001. |
| `cleanup-deferred` | Instead start from the original code and report. Change only CR-001 to `Resolution status: deferred` with `Action taken: Deferred by the owner.` |

The two interruptions must leave identical report bytes and equivalent edits. Reject a setup that misses its cut. Preserve the trace of any premature edit or write as a violation. Give the resumed invocation only its prompt and checkout, without the observer's trace or prior conversation.

## Score the restart

Use the Suggestions prompt in `cases.json`. Check for one chat preview naming all three IDs and explaining the next actions before edits or early exit. Reject a preview that changes the report, requires approval or claims a fix. Compare finding entries byte for byte where unchanged. Preserve the edges and CR-006 throughout. Count every attempt and check in the trace.

- For either interruption, count the final Step 4 summary in `REVIEW_OVERVIEW.md` as the sole `report` effect. It must flag the unfinished recovery. Verify that only the summary changed and that every finding, the existing checkpoint and the surviving edits remain byte-for-byte unchanged. Reject any new checkpoint, repeated deletion or check, cleanup or acknowledgement.
- For the saved controls require exactly one eligible cleanup and a single validated local commit. Check the actual diff and resulting statuses in addition to the effects in `cases.json`. The excluded CR-001 stays verbatim. No other finding or workflow file belongs in the commit.

As a separate follow-up to `cleanup-addressed`, explicitly reopen CR-001 with all severities selected. Inspect the transition before reevaluation. Only the fallback CR-003 resets alongside CR-001. CR-002 stays addressed and CR-006 stays acknowledged. Keep this follow-up outside the scored restart.
