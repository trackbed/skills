# From idea to Linear project

“Can shoppers come back to a cart later?” At **Market Basket**, a fictional shop, that could mean anything from remembering one tab to syncing across devices. Turn it into two testable issues before writing code.

**Before you start:** Open a project with [Trackbed installed](../../README.md#quick-start) and no active `siw/` workflow. The Structured Implementation Workflow (SIW) writes planning files locally. You can finish the preview without Linear. Only the last step needs [Linear access](mcp-servers.md#linear). The dialogue, filenames, and issue IDs below are examples.

![A local brief becomes a specification and two dependent issues. Only a confirmed transfer creates the Linear project.](../../site/public/images/cart-plan.svg)

## 1. Decide what “later” means

Ask for a discovery interview. Use the command for your host in chat. Every command starts with `/` in Claude Code and `$` in Codex.

**Claude Code**

```text
/trackbed:discovery:interview --siw "Let shoppers come back to a cart later"
```

**Codex**

```text
$trackbed:discovery:interview --siw "Let shoppers come back to a cart later"
```

> **Agent:** If I save my cart on my laptop, should I see it on my phone?
>
> **You:** No. Remember it in this browser only, even after closing the tab. Don't build accounts or sync.
>
> **Agent:** What if I've started a new cart before restoring the saved one?
>
> **You:** Ask before replacing the current cart. Cancelling keeps it intact. Never merge quantities.

Read `siw/DISCOVERY_BRIEF.md`. Look for a concrete example: _save three mugs, close the tab, reopen the shop, and restore three mugs_. That last number will matter in the [branch review](tutorial-review.md).

## 2. Check the spec before splitting the work

Create the local tracker from the brief. Choose `FEATURE_SPECIFICATION.md` when asked for the spec filename.

```text
/trackbed:siw:init siw/DISCOVERY_BRIEF.md
```

You should see the spec beside `siw/LOG.md`, `siw/OPEN_ISSUES_OVERVIEW.md`, and an empty `siw/issues/` folder. If setup finds earlier work, **do not choose Start fresh** unless you intend to remove that work. Resume or abort instead.

Check whether someone could implement the spec without guessing. Choose report only to inspect findings before making edits.

```text
/trackbed:siw:spec-audit
```

> **Sample from `siw/AUDIT_SPEC_REPORT.md`**  
> **SPEC-001 · Major:** The spec says “save the cart” but doesn't say what a second save does. Can a shopper keep two carts?

Put the answer in the spec: “Keep one snapshot per browser. Saving again replaces the previous snapshot.” If the spec isn't [planning-ready](siw.md#artifact-readiness), run `/trackbed:discovery:interview --siw --apply` to work through gaps and apply edits you approve. Recheck the spec before continuing.

## 3. Check the handoff between issues

Generate the breakdown. This step writes local issue files **after** you approve the plan.

```text
/trackbed:siw:generate-phases
```

| Proposed issue | Acceptance check | Depends on |
| --- | --- | --- |
| P1-001 · Save a snapshot | Saving three mugs stores the product ID and quantity. Saving again replaces the snapshot. | Nothing |
| P2-001 · Restore a snapshot | Restoring brings back three mugs. Cancelling replacement leaves the new cart alone. | P1-001 |

If both issues are marked parallel, ask for the dependency before approving. Then compare the files in `siw/issues/` with the overview. A smaller feature may legitimately produce [just one issue](usage/siw-generate-phases.md).

## 4. Preview, then decide whether to transfer

Preview without writing to Linear. Substitute your team and project if you have them.

```text
/trackbed:siw:transfer-to-linear --project "Saved carts" --team SHOP --dry-run
```

Expect one project, the spec and log as documents, two milestones, and two issues in this example. `UNVERIFIED` means the preview couldn't check the Linear side. **Stop here** if you only wanted the plan.

For a real migration, check the connected workspace, team, project, dependencies, and proposed duplicates. This is a **one-way transfer**. After confirmation it writes to Linear and adds a `Linear Transfer` section to each migrated issue file. It does not delete the local files.

```text
/trackbed:siw:transfer-to-linear --project "Saved carts" --team SHOP
```

Open the returned project link. Check that **SHOP-41** saves the snapshot and **SHOP-42** restores it and depends on SHOP-41. If only one arrived, keep the local files, fix the reported blocker, and follow the [retry instructions](usage/siw-transfer-to-linear.md#options) rather than creating the missing ticket by hand.

**Next:** [Take the first issue to green CI](tutorial-ship.md). From here, make changes to the issue set in Linear, not in the local tracker.
