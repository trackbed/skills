#!/usr/bin/env bats

load 'test_helper/common'

setup() {
	cd "$BATS_TEST_DIRNAME/../.."
}

SKILL=".agents/skills/trackbed:skill:audit-sources/SKILL.md"
NORMALIZATION_RULES=".agents/skills/trackbed:skill:audit-sources/references/normalization-rules.md"
REPORT_TEMPLATE=".agents/skills/trackbed:skill:audit-sources/references/report-template.md"
COMPARISON_PROMPT=".agents/skills/trackbed:skill:audit-sources/references/comparison-prompt.md"

@test "source audit routes raw source code through lossless plain-text normalization" {
	grep -qF 'Use `--type markdown` as the lossless plain-text mode' "$SKILL"
	grep -qF 'raw source code, and any other non-HTML `text/plain` response' "$SKILL"
	grep -qF 'source code served as `text/plain`' "$NORMALIZATION_RULES"
	grep -qF '`--type markdown` option is the lossless mode for all such non-HTML text' "$NORMALIZATION_RULES"
}

@test "source audit persists a hash initialized on an unchanged GitHub source" {
	grep -qF 'mark "baseline initialized", and stage the new hash for Phase 5' "$SKILL"
	grep -qF 'for each changed or baseline-initialized source' "$SKILL"
	grep -qF 'on an `unchanged` GitHub source that step 1 does not cover' "$SKILL"
}

@test "source audit report covers moved sources and truncated commit windows" {
	grep -qF 'report the count as "at least `commit_count`"' "$SKILL"
	grep -qF 'moved or gone sources with `path_status` and `move_candidates`' "$SKILL"
	grep -qF '| Moved or gone |' "$REPORT_TEMPLATE"
	grep -qF '### Moved or gone sources' "$REPORT_TEMPLATE"
	grep -qF '**Commit window:**' "$REPORT_TEMPLATE"
}

@test "source audit report lists skipped vendored runtime libraries" {
	grep -qF 'vendored runtime libraries under `Skipped` with their pinned `version`' "$SKILL"
	grep -qF 'moved or gone, skipped, errors, bootstrapped' "$SKILL"
	grep -qF '| Moved or gone | Skipped |' "$REPORT_TEMPLATE"
	grep -qF '### Skipped' "$REPORT_TEMPLATE"
}

@test "source audit compares a GitHub directory source as its text files" {
	grep -qF 'run `python3 scripts/github_directory.py --url "<head_url>" --output "<tmp>/body"`' "$SKILL"
	grep -qF "Never fetch GitHub's HTML directory page instead." "$SKILL"
	grep -qF 'and a raw `SKILL.md` entry against only that file' "$SKILL"
	grep -qF 'Its fetch mode is `github-directory`.' "$SKILL"
	grep -qF 'Any nonzero exit is a source error: record the helper' "$SKILL"
	grep -qF '| `github-directory` |' "$NORMALIZATION_RULES"
	grep -qF '**Directory files:**' "$REPORT_TEMPLATE"
}

@test "source audit includes reviewer files named in source rationales" {
	assert_required_text "$COMPARISON_PROMPT" 'Include any `trackbed/agents/<name>.md` file explicitly named in the current entry'
	assert_required_text "$COMPARISON_PROMPT" 'the agent files named in the source rationale'
	assert_required_text 'trackbed/skills/pr:code-review/references/sources.yaml' '`trackbed/agents/performance-oracle.md`'
	assert_required_text 'trackbed/skills/pr:product-review/references/sources.yaml' '`trackbed/agents/product-reviewer.md`'
}
