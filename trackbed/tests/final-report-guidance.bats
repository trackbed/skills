#!/usr/bin/env bats

load 'test_helper/common'

@test "the shared final report puts the outcome and attention items before the narrative and status block" {
  run bash -c '
		set -e
		cd "'"$BATS_TEST_DIRNAME"'/.."
		format="shared/implementation/references/final-report.md"

		# Order: outcome, attention, what was done, what review uncovered, status block last.
		outcome=$(grep -nF "1. **Outcome:**" "$format" | cut -d: -f1)
		attention=$(grep -nF "2. **Needs your attention:**" "$format" | cut -d: -f1)
		done_part=$(grep -nF "3. **What was done:**" "$format" | cut -d: -f1)
		review=$(grep -nF "4. **What review uncovered:**" "$format" | cut -d: -f1)
		status_block=$(grep -nF "5. **Status block:**" "$format" | cut -d: -f1)
		[ "$outcome" -lt "$attention" ]
		[ "$attention" -lt "$done_part" ]
		[ "$done_part" -lt "$review" ]
		[ "$review" -lt "$status_block" ]
		pin "Include the Pull Request link when one exists" "$format"
		pin "with its field names unchanged, because later steps and tools read them" "$format"
		pin "It does not shorten the report: every fact the workflow reports keeps a place." "$format"
		pin "A stopped run shows a decision request instead." "$format"

		# Attention sources, item wording, and the empty case.
		pin "questions the issue or plan left open;" "$format"
		pin "choices the workflow made on its own that the user may want to change;" "$format"
		pin "things the workflow could not verify;" "$format"
		pin "judgment calls, risk areas, and advisory notes that review surfaced;" "$format"
		pin "Open with the outcome sentence, unlabeled" "$format"
		pin "Start each item with what to check or decide" "$format"
		pin "End with a suggested answer when the workflow has one" "$format"
		pin "When nothing qualifies, say so in one line instead of leaving the part out" "$format"
		pin "never claim one that is not true" "$format"

		# The example follows the order it defines.
		ex_attention=$(grep -nFx "**Needs your attention**" "$format" | cut -d: -f1)
		ex_done=$(grep -nFx "**What was done**" "$format" | cut -d: -f1)
		ex_review=$(grep -nFx "**What review uncovered**" "$format" | cut -d: -f1)
		ex_status=$(grep -nF "Pull Request: https://github.com/org/repo/pull/123" "$format" | cut -d: -f1)
		[ "$ex_attention" -lt "$ex_done" ]
		[ "$ex_done" -lt "$ex_review" ]
		[ "$ex_review" -lt "$ex_status" ]
	'

  [ "$status" -eq 0 ] || {
    echo "$output"
    false
  }
}

@test "issue-to-pr and plan-to-pr load the shared final report and end with their status blocks" {
  run bash -c '
		set -e
		cd "'"$BATS_TEST_DIRNAME"'/.."
		issue="skills/linear:issue-to-pr/SKILL.md"
		plan="skills/code:plan-to-pr/SKILL.md"
		plan_shipping="skills/code:plan-to-pr/references/shipping-contract.md"
		guide="docs/shipping.md"
		read_rule="read \`\${CLAUDE_PLUGIN_ROOT}/shared/implementation/references/final-report.md\` and follow it."

		pin -i "$read_rule" "$issue"
		pin -i "$read_rule" "$plan"

		# issue-to-pr: four prose parts in order, then the status block.
		step5=$(sed -n "/^## Step 5: Report the Outcome$/,/^## Artifact Lifecycle$/p" "$issue")
		printf "%s\n" "$step5" | pin "post them with the status block for this result last, as one message."
		sections=$(printf "%s\n" "$step5" | sed -n "/^### Report Sections$/,/^### Clarity Pass$/p")
		o=$(printf "%s\n" "$sections" | grep -nF -- "- **Outcome**" | cut -d: -f1)
		a=$(printf "%s\n" "$sections" | grep -nF -- "- **Needs your attention**" | cut -d: -f1)
		d=$(printf "%s\n" "$sections" | grep -nF -- "- **What was done**" | cut -d: -f1)
		r=$(printf "%s\n" "$sections" | grep -nF -- "- **What review uncovered**" | cut -d: -f1)
		[ "$o" -lt "$a" ]
		[ "$a" -lt "$d" ]
		[ "$d" -lt "$r" ]
		printf "%s\n" "$sections" | pin "decisions this workflow made autonomously that the issue did not settle"
		printf "%s\n" "$step5" | pin "list it under **Needs your attention** as well"

		# The clarity pass stays and the workflow continues after it.
		printf "%s\n" "$step5" | pin "raw text to \`trackbed:text:clarify\`"
		printf "%s\n" "$step5" | pin "the rewrite is one step of this workflow, which continues after it"
		printf "%s\n" "$step5" | pin "The clarify output is input to this report, not the report itself."
		printf "%s\n" "$step5" | pin "never end the turn on the rewrite alone"
		pin_absent "What to focus on in review" "$issue" || exit 1

		# plan-to-pr: same order; the completion result stays intact for archive finalization.
		step7=$(sed -n "/^## Step 7: Report$/,/^## Error Handling$/p" "$plan")
		o=$(printf "%s\n" "$step7" | grep -nF -- "- **Outcome**" | cut -d: -f1)
		a=$(printf "%s\n" "$step7" | grep -nF -- "- **Needs your attention**" | cut -d: -f1)
		d=$(printf "%s\n" "$step7" | grep -nF -- "- **What was done**" | cut -d: -f1)
		r=$(printf "%s\n" "$step7" | grep -nF -- "- **What review uncovered**" | cut -d: -f1)
		s=$(printf "%s\n" "$step7" | grep -nF "End with the shared completion result from Step 6, its field names unchanged because archive finalization and usage tooling read them" | cut -d: -f1)
		[ "$o" -lt "$a" ]
		[ "$a" -lt "$d" ]
		[ "$d" -lt "$r" ]
		[ "$r" -lt "$s" ]
		printf "%s\n" "$step7" | pin "each assumption from the implementation closeout'"'"'s \`ASSUMPTIONS\` list as a choice to confirm (on a completion resume, that none were recorded)"
		pin "JSON-decode its \`Reviewer handoff JSON\` field, require exactly \`gut_check\`, \`findings\`, and \`focus\` arrays" "$plan"
		pin "retain it as the only source for the Step 7 review sections" "$plan"
		pin "as the source for the Step 7 report'"'"'s review sections" "$plan_shipping"
		pin_absent "this workflow does not summarize it" "$plan_shipping" || exit 1

		# The shipping guide describes the order.
		pin "## Final Reports" "$guide"
		pin "its report puts what needs you first" "$guide"
	'

  [ "$status" -eq 0 ] || {
    echo "$output"
    false
  }
}

@test "Linear selects one status template only after the owner and shipping gates pass" {
  cd "$BATS_TEST_DIRNAME/.."
  local skill=skills/linear:issue-to-pr/SKILL.md
  local ready=skills/linear:issue-to-pr/references/review-ready-status.md
  local shipped=skills/linear:issue-to-pr/references/shipped-status.md
  local template

  assert_concepts "$skill" "Stop or Ship" "merging" "decision request" "merge waits for the owner"
  assert_concepts "$skill" "Stop or Ship" "anything else" "stop before" "success report"
  assert_concepts "$skill" "Report the Outcome" "blocker" "decision request" "skip both template reads"
  assert_concepts "$skill" "Status Block" "After Step 4 succeeds" "read only" "before drafting"
  assert_concepts "$skill" "Status Block" "without \`--ship\`" "references/review-ready-status.md"
  assert_concepts "$skill" "Status Block" "verified final state" "references/shipped-status.md"
  assert_concepts "$skill" "Status Block" "missing or unreadable" "stop" "blocker" "do not claim success" "substitute the other template"

  assert_absent_text "$skill" "Linear issue: {issue-id}"
  for template in "$ready" "$shipped"; do
    assert_text_count "$skill" "references/${template##*/}" 1
    assert_required_text "$template" "Linear issue: {issue-id}"
    assert_text_count "$template" "Issue title: {issue-title}" 1
    assert_required_text "$template" "Linear transition: {transition-outcome}"
    assert_required_text "$template" "Conductor workspace: {conductor-rename-outcome}"
    assert_required_text "$template" "Owner review: {none | accepted — source | pending — merge waits for {owner or role}}"
  done
  assert_required_text "$ready" "Pull Request: not created (--ship was not supplied)"
  assert_absent_text "$ready" "Pull Request: {url}"
  assert_required_text "$shipped" "Pull Request: {url}"
  assert_absent_text "$shipped" "Next: "
}

@test "final reports are written for a reader who did not watch the run" {
  cd "$BATS_TEST_DIRNAME/.."
  format="shared/implementation/references/final-report.md"
  grep -qF "Write for a reader who did not watch the run." "$format"
  grep -qF "The status block keeps its field names and values, which later steps and tools read." "$format"
  grep -qF "do not lean on names the workflow coined for its own bookkeeping" "$format"
  reader=$(grep -nFx "## Reader" "$format" | cut -d: -f1)
  order=$(grep -nFx "## Order" "$format" | cut -d: -f1)
  [ -n "$reader" ]
  [ "$reader" -lt "$order" ]

  consumers=$(grep -rlF "shared/implementation/references/final-report.md" skills --include='*.md' | cut -d/ -f2 | sort -u)
  [ -n "$consumers" ]
  for consumer in $consumers; do
    for entry in "id: anthropic-prompting-claude-fable-5-2" "url: https://developers.openai.com/api/docs/guides/latest-model.md"; do
      grep -qF "$entry" "skills/$consumer/references/sources.yaml" || {
        echo "$consumer does not declare $entry"
        return 1
      }
    done
  done
}
