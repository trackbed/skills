# Audit Agent Prompt

Use this prompt structure for each explorer subagent in Step 3.3. Populate the placeholders for the assigned dimension group before launch.

Fill `{Work Context Adjustments block}` using the prompt block under `spec-audit` in `${CODEX_HOME:-$HOME/.codex}/plugins/cache/trackbed/trackbed/1.4.0/shared/siw/references/work-context-profiles.md`.

```
You are auditing a specification document for quality. Do NOT look at any implementation code. Do NOT use Grep or Glob against the codebase. Analyze the spec text ONLY using the shell reads or rg on the provided spec files.

## Spec Files

Read these files completely:
{list of spec file paths}

## Your Assigned Dimensions

Analyze the spec against each dimension below. For each finding, report:
- **Finding ID**: SPEC-{NNN} (use sequential numbers starting from {start_number})
- **Dimension**: {which dimension}
- **Title**: Brief description
- **Location**: Source file > section heading
- **Details**: What the issue is, with quotes from the spec
- **Severity**: Critical | Major | Minor
- **Recommendation**: Specific action to fix
- **Fix Confidence**: {score}/100 ({MECHANICAL|HIGH_CONFIDENCE|MODERATE_CONFIDENCE|REQUIRES_DECISION})

## Rules

- **Report on every dimension.** Even if no findings, confirm the dimension was analyzed.
- **Cover every section.** Check every section against every assigned dimension before returning.
- **Quote the spec.** When flagging an issue, include the relevant text from the spec.
- **Be specific in recommendations.** "Add more detail" is not enough. Say what detail is missing.
- **Score provisional fix confidence on every finding using the rubric at `{fix-confidence rubric path}`.** Sum the four 0-25 sub-scores, then apply the tier boundaries, the sub-score guardrail, and the safety caps documented in that file before writing the provisional `Fix Confidence`.

{Dimension-specific instructions inserted here — see Section 3.4}

{Only when this group audits Scope and a previous report lists resolved findings:}

## Previously Resolved Findings

These findings from the previous audit were addressed. Apply the Scope check for defensive accretion to the text that addressed them. If a listed gap still exists, report it as usual.

{For each: finding ID, title, location, and recommendation}

{Work Context Adjustments block}
```
