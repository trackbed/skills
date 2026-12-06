# Claim Ledger and Enforcement

## Contents

- Splitting text into claims
- The three classes
- Ledger format
- Converting an enforceable claim
- Deleting and shrinking prose

## Splitting Text into Claims

A claim is the smallest statement an agent could act on or check: one rule, one fact, one pointer, or one procedure step. Split a bullet that holds two rules into two claims. Keep a heading, a sentence of framing, or a table header with the claim it frames rather than as a claim of its own.

Read every file in scope. For a large skill, extract claims from `SKILL.md` and from each reference the skill loads; a reference no step loads is itself a finding (`restates` if its content exists elsewhere, otherwise report it as unreachable text).

Number claims `CLM-001` upward in inventory order so that later steps and the report can cite them.

## The Three Classes

Decide each claim with the first test that matches.

1. **`restates`**: the repository already says it in a form an agent meets without the prose. Cite the code, type, configuration, manifest, script `--help`, or check that says it, by `path:line`. Typical cases: directory listings that match the tree; command lists that duplicate `package.json`, `Makefile`, or CI; descriptions of what a function does that its name and types already state; a rule an existing lint, type check, or test already enforces; a copy of text that lives in another file. Without that citation the claim is not `restates`.
2. **`enforceable`**: a tool could decide whether a change obeys it. Write the decidable form in one sentence, the way a check would state it. Typical cases: naming, file placement, import boundaries, forbidden APIs, required fields, generated files that must match their source, version pins, test placement, formatting, commit or title formats, "always run X before Y" when Y is a script that can run X.
3. **`judgment`**: deciding it needs taste or context no tool has, such as when to split a module, how to phrase a user-facing message, or which trade-off wins. A `judgment` claim is a candidate to keep only when it is short and names something agents get wrong without it. Mark it `keep-candidate` or `cut` with the reason. Generic advice that any capable agent follows anyway ("write clean code", "be careful with security") is `cut`.

When a claim is partly enforceable, split it: the decidable part becomes an `enforceable` claim, and the rest is judged on its own.

## Ledger Format

Write the ledger to `ledger.md` in the eval directory. One row per claim:

| ID | Source | Claim (short) | Class | Evidence or decidable form | Disposition |
| --- | --- | --- | --- | --- | --- |
| CLM-001 | `AGENTS.md:12` | Run `make lint` before committing | restates | `.github/workflows/ci.yml:40` runs it | delete |
| CLM-002 | `docs/arch.md:30` | UI code never imports `db/` | enforceable | "No file under `src/ui/` imports from `src/db/`." | check |
| CLM-003 | `AGENTS.md:20` | Prefer small PRs | judgment | generic | cut |

Dispositions: `delete`, `check` (becomes a check, then the prose is deleted), `keep-candidate` (goes to the ablation), `cut`, and `blocked` (enforceable, but the check could not be landed; the prose stays and the reason goes to the report).

## Converting an Enforceable Claim

Work through the `check` rows one invariant at a time. For each:

1. Prefer what the repository already runs. If an existing check already detects the violation at a warning level or in a narrower scope, raise or widen it instead of adding a duplicate.
2. Choose the strongest mechanism that can decide it at a cost proportional to the claim: a type or API change that makes the violation unrepresentable; a compiler option; a lint rule in a linter already configured; a structural rule; a test or check script; an agent hook only when the claim is about an agent action rather than code.
3. Write the failure message for the next agent: name the violation in the code's own terms, state the replacement, and point to an exemplar `path:line`. That message replaces the prose.
4. Measure existing violations. Fix a few safe ones; baseline many as a shrink-only ratchet. The repository's verification must pass after the change.
5. Prove it:
   - **Wired:** the check runs in the standard local verification command and in CI. Name the line that runs it.
   - **Red:** reintroduce a violation in a scratch edit and run the real entry point. It must exit non-zero with the new message. Revert the scratch edit.
   - **Green:** the entry point passes on the repository.
6. Only after a green run, delete the prose. When a few words still help an agent find the rule, replace the paragraph with a one-line pointer to the check.

A claim whose check needs a broad refactor, a new dependency, a new tool, or a new CI job is `blocked` until the user approves that cost. For an invariant that needs the full treatment (bypass guards, could-not-judge exit status, ratchet comparison against the merge base), name `/trackbed:code:encode-constraint` in the follow-ups and leave that claim's prose in place.

## Deleting and Shrinking Prose

- Delete `restates` and `cut` claims, and the prose of `check` claims that passed their green run.
- Remove headings, introductions, and tables left empty by the deletions. Do not rewrite surviving claims beyond the edits a deletion forces; the ablation measures the text as it stands.
- Shrink the root instruction file to the claims automated checks cannot catch. Move a claim that matters only under one directory to a scoped file there, or into the skill or doc that already covers that area.
- Fix every link and import the deletions break, and keep `@path` imports pointing at files that still exist.
- Record before and after byte counts with `scripts/text-inventory.py`.
