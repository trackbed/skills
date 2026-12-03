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

{List settled decisions and unmatched addressed findings as history bullets. Keep the finding ID when known, location, root cause, severity, resolution status, action taken, and earlier evidence so later runs can match them and check what changed. Note any uncertainty about revalidation.}

{In PR/local diff mode, include `Action class: manual` and `Manual blocker` on active findings that match a user revert, as the shared lifecycle's copy review notes require.}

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
- COPY-NNN [file:line]: {Root cause, severity, evidence, and action taken}. **Resolution status:** addressed
</collapsed>

## Copy Strengths

- {places where the code uses minimal, purposeful text effectively}

## Recommended Next Actions

1. Remove or simplify critical findings first
2. Address important findings
3. Discuss open questions with product owner
4. Re-run after changes

**To resolve findings, run:** `/trackbed:pr:resolve-review`
