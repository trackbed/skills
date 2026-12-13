# From Linear issue to green CI

**Market Basket** needs to save one shopping cart in the current browser. Take the first issue from the [planning tutorial](tutorial-plan.md) through implementation, review, and CI. You can start with your own ready issue instead. `SHOP-41`, paths, and output are fictional examples.

![Both routes start the issue, commit changes, and verify. Only the shipping route publishes the branch and pushes CI fixes. Neither merges.](../../site/public/images/cart-ship.svg)

## 1. Choose an issue you can finish independently

Use a GitHub repository with a clean working tree, a connected [Linear workspace](mcp-servers.md#linear), authenticated `gh`, and the project's checks installed. Run `/trackbed:setup` in Claude Code or `$trackbed:setup` in Codex. Check that Git ignores `.context/` and that `trash` is available for automatic cleanup if you intend to ship.

> **SHOP-41 · Save a cart snapshot**  
> Store product ID and quantity for each item in this browser. Saving again replaces the snapshot. Test both cases. No restore button, accounts, or cross-device sync.

Pick this issue, not the parent project or the restore issue that depends on it. Check the proposed branch has no existing local branch, remote branch, or Pull Request. Replace `SHOP-41` throughout with your own ID.

## 2. Choose one stopping point

**Both routes change Linear and Git.** The workflow can move a Backlog issue to the team's started status without asking, create its branch, edit files, commit, review, and fix findings. For other states, expect a [start decision](shipping.md#starting-the-issue). If you want to approve the implementation plan first, use [guided implementation](usage/linear-issue-implement.md) instead.

### Stop before publishing

Use this route if you want to inspect the commits yourself. It is not a dry run.

- **Claude Code:** `/trackbed:linear:issue-to-pr SHOP-41`
- **Codex:** `$trackbed:linear:issue-to-pr SHOP-41`

Look for `Verification: passed` and `Pull Request: not created (--ship was not supplied)`. Stop here. If you later want to publish the completed branch, inspect it and use [the publishing workflow](usage/pr-create.md) with `--manual`. Don't start the same issue again.

### Publish and fix CI

Choose this **instead** to delegate publication from the start. `--ship` also removes disposable reports and plans from this project, including ones from other work. Save anything you need first. The workflow rewrites local commits with a backup, pushes the new branch, opens a Pull Request, and pushes fixes. It does **not** merge.

**Claude Code**

```text
/trackbed:linear:issue-to-pr SHOP-41 --ship
```

**Codex**

```text
$trackbed:linear:issue-to-pr SHOP-41 --ship
```

## 3. Answer a question without restarting

Suppose an existing test covers saving an item, but not replacing an old cart. Review has spent its fix budget. A [decision request](shipping.md#decision-requests) might look like this:

> **Decision needed · SHOP-41: Resume review or stop here?**  
> The test checks one save. Appending instead of replacing would still pass.
>
> 1. Resume review (recommended). Add the second-save case and rerun verification.
> 2. Stop here. Keep the branch local for manual follow-up.
>
> **State:** Local commits only. Nothing pushed. No Pull Request.

Reply in the same chat: **“1. Save three mugs, then save one plate. Assert that only the plate remains.”** Check that the resulting test in `cart.test.ts` checks the whole saved list, not just whether it contains a plate.

## 4. Check the published result

Imagine the browser CI job finds a failure the local tests missed: after reload the saved list is empty. The run changes `cart.ts` to use persistent browser storage instead of in-memory state, adds a reload test, and pushes a fix commit. The first green local run no longer proves the published version works.

> **Sample final report, abbreviated**  
> **Outcome:** SHOP-41 implemented and published. Browser CI passed on the latest commit.  
> **Needs your attention:** Verify that a shared browser profile is acceptable for saved carts.  
> **What was done:** Saved IDs and quantities; a second save replaces the list.  
> **What review uncovered:** Added the missing replacement test and fixed persistence after reload.  
> **CI coverage:** Complete mapped CI evidence. **Base drift:** In sync.

Open the link in your actual report. Match the latest commit to the passing checks and inspect the final changes. `CI: none configured` is **not** a green CI run. Check the [verification evidence](shipping.md#final-reports) and decide what still needs testing before merging.

## If the session stops

- **Before publication:** If Linear shows the issue as started and you are on its exact unpublished branch with only issue-related work, check the [resume conditions](shipping.md#before-implementation). To resume **and authorize publication**, use `/trackbed:linear:issue-to-pr SHOP-41 --continue --ship` or `$trackbed:linear:issue-to-pr SHOP-41 --continue --ship`. Omit `--ship` to stay local.
- **After publication:** On the published branch, run `/trackbed:pr:fix-ci --no-consolidate` in Claude Code or `$trackbed:pr:fix-ci --no-consolidate` in Codex. [CI repair](usage/pr-fix-ci.md) pushes fixes and keeps the fix commits separate. If base drift affects the Pull Request, it asks before rebasing.

**Next:** Once the snapshot work lands, [review the restore branch](tutorial-review.md).
