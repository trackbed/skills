# Product Review Summary

**Mode:** {Code-only | Visual + Code} **Agents Run:** {list of agents that ran} **Categories:** {list of categories audited}

**Visual evidence:** {app URL (provided | detected | entered by user[, serving checkout unconfirmed | served from <checkout root>]) | none — reason}

## Relevance Filter

- X findings validated as in-scope (PR/local)
- X findings filtered (pre-existing or out-of-scope)

## Previous Review Context

- Previous report: {path or none}
- Last assigned finding number: {highest number assigned through this run, or 0}
- X parseable previous findings
- X previously addressed findings filtered
- X findings carried forward as active
- X non-addressed findings not carried forward
- X acknowledged or skipped findings settled, not raised again
- X unparseable previous entries

{List settled decisions and unmatched prior findings as finding blocks with their original IDs. Keep the finding ID, location, enclosing block, reviewer category, root cause, severity, resolution status, action taken, and earlier evidence. Keep the original title, recommendation, and resolver decision fields when present. Note any uncertainty about revalidation.}

## Coverage Status (omit when complete)

Coverage degraded: {agent names} failed; findings below exclude {categories}.

Working tree mutated during audit: {paths}; findings citing them were re-verified against disk and {count} were dropped.

UX, visual, and accessibility review not run: no UI-relevant files matched (changed file types: {types}).

## Critical Product Issues (X found)

### PROD-NNN: {Brief title}

**Agent:** {trackbed:ux-reviewer | trackbed:product-reviewer | trackbed:visual-reviewer | trackbed:a11y-auditor} **Category:** {specific category within agent's domain} **File:** `path/to/file.tsx:42` **Confidence:** {0-100} **User Impact:** {High | Medium | Low}

**Issue:** {Description and the specific source or observed behavior the finding concerns}

**Enclosing block:** {qualified function, component, or block, or file for top-level code}

**Resolution status:** open

**Recommendation:** {Specific fix}

---

## Important Product Issues (X found)

{Same format}

## Product Suggestions (X found)

{Same format}

## Open Questions (omit when the product reviewer did not run)

- {What needs product owner input}

## Assumptions Used (omit when the product reviewer did not run)

- {Target user, value, or non-goal the product reviewer inferred from incomplete context}

## Filtered (Pre-existing/Out-of-scope)

<collapsed>
- [file:line]: Brief description - Reason filtered
</collapsed>

## Filtered (Previously Addressed)

<collapsed>
- PROD-NNN [file:line]: {Enclosing block, reviewer category, root cause, severity, evidence, and action taken}. **Resolution status:** addressed
</collapsed>

## Product Strengths

- {What's well-done from a product and UX perspective}

## Recommended Action

1. Fix critical issues first
2. Address important issues
3. Consider suggestions
4. Discuss open questions with the product owner
5. Re-run audit after fixes

**To resolve findings, run:** `$trackbed:pr:resolve-review`
