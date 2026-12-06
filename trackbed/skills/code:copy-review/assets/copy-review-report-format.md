# Copy Review Summary

**Date:** {date} **Base Branch:** {base_branch}

## Relevance Filter

- X findings validated as in-scope
- X findings filtered (pre-existing or out-of-scope)
- X findings filtered (previously addressed) {codebase scan mode only}

## Previous Review Context

{Omit this section in codebase scan mode.}

- Previous report: {path or none}
- Last assigned finding number: {highest number assigned through this run, or 0}
- X parseable previous findings
- X previously addressed findings filtered
- X findings carried forward as active
- X non-addressed findings not carried forward
- X acknowledged or skipped findings settled, not raised again
- X unparseable previous entries

{List settled decisions and unmatched prior findings as finding blocks with their original IDs. Keep the finding ID when known, location, enclosing block, root cause, severity, resolution status, action taken, and earlier evidence. Keep any `Selected resolution` with the failed attempt and retain source edits or context that identify a user's reverted occurrence. Keep the original title, recommendation, and resolver decision fields when present. Note any uncertainty about revalidation.}

{In PR/local diff mode, record the enclosing block as `Component` on each active finding and include the specific source or observed behavior in `Issue`.}

## Critical Copy Issues (X found)

### COPY-NNN: {title}

**Severity:** Critical **Category:** {category name} **File:** `path/to/file:42` **Confidence:** {0-100} **User Impact:** High

**Issue:** {what text exists and what the UI already communicates without it}

**Resolution status:** {open in PR/local diff mode}

**Recommendation:** {what to remove or simplify}

---

## Important Copy Issues (X found)

### COPY-NNN: {title}

**Severity:** Important **Category:** {category name} **File:** `path/to/file:42` **Confidence:** {0-100} **User Impact:** Medium

**Issue:** {what text exists and what the UI already communicates without it}

**Resolution status:** {open in PR/local diff mode}

**Recommendation:** {what to remove or simplify}

---

## Copy Suggestions (X found)

### COPY-NNN: {title}

**Severity:** Suggestion **Category:** {category name} **File:** `path/to/file:42` **Confidence:** {0-100} **User Impact:** Low

**Issue:** {what text exists and what the UI already communicates without it}

**Resolution status:** {open in PR/local diff mode}

**Recommendation:** {what to remove or simplify}

---

## Filtered (Pre-existing/Out-of-scope)

<collapsed>
- [file:line]: Brief description - Reason filtered
</collapsed>

## Filtered (Previously Addressed)

<collapsed>
- COPY-NNN [file:line]: {Enclosing block, root cause, severity, evidence, and action taken}. **Resolution status:** addressed
</collapsed>

## Copy Strengths

- {places where the code uses minimal, purposeful text effectively}

## Recommended Next Actions

1. Remove or simplify critical findings first
2. Address important findings
3. Discuss open questions with product owner
4. Re-run after changes

**To resolve findings, run:** `/trackbed:pr:resolve-review`
