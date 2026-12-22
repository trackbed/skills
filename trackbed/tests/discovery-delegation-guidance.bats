#!/usr/bin/env bats

load 'test_helper/common'

@test "discovery interview folds SIW discovery in as a mode without a delegation contract" {
  run bash -c '
    set -e
    cd "'"$BATS_TEST_DIRNAME"'/.."

    interview_dir="skills/discovery:interview"
    interview_skill="$interview_dir/SKILL.md"
    decision_tree="$interview_dir/references/decision-tree-mode.md"
    probing="$interview_dir/references/probing-techniques.md"
    siw_mode="$interview_dir/references/siw-mode.md"
    apply_protocol="$interview_dir/references/siw-apply-protocol.md"

    test ! -e "skills/kramme:siw:discovery"
    test -f "$interview_skill"
    test -f "$interview_dir/references/confidence-framework.md"
    test -f "$probing"
    test -f "$siw_mode"
    test -f "$apply_protocol"
    test -f "$interview_dir/references/siw-synthesis-checklist.md"
    test -f "$interview_dir/assets/siw-discovery-brief-template.md"
    test -f "$interview_dir/assets/siw-spec-strengthening-plan-template.md"
    pin -G "^disable-model-invocation: false$" "$interview_skill"
    pin "argument-hint: \"[topic | file-path(s) | siw] [--siw] [--apply] [--visual] [--ui] [--ideate] [--decision-tree] [--research]\"" "$interview_skill"

    # The sibling-skill delegation contract is retired.
    pin_absent "INTERVIEW DELEGATION" "$interview_skill"
    pin_absent "## Called by Another Skill" "$interview_skill"
    pin_absent -i "delegated" "$interview_skill"
    pin_absent "caller_mode" "$siw_mode"

    # Shared interview engine behavior
    pin "If the user requests Decision-Tree mode mid-session" "$interview_skill"
    pin "apply the SIW decision-tree context when SIW mode is active" "$interview_skill"
    pin "Do not load the other profile'\''s round, progress, or stop contract" "$interview_skill"
    pin "built-in Other path for a free-text answer" "$probing"
    pin "Do not omit the required predefined options" "$probing"
    pin "Ask 1-3 high-value questions per round" "$probing"
    pin "ADR-offer hook owned by the active progress profile" "$decision_tree"
    pin_absent "## In SIW Discovery" "$decision_tree"
    pin "Direct standalone hand-off includes the \`PLAN:\` marker." "$interview_skill"

    # SIW mode selection: flags are stripped before the bare siw keyword is detected.
    apply_line=$(grep -nF "If \`--apply\` is present, set \`apply_changes=true\`" "$interview_skill" | cut -d: -f1)
    bare_line=$(grep -nF "Only after every flag above, including \`--apply\`, has been removed: if the only remaining argument is the bare keyword \`siw\`, set \`siw_mode=true\`" "$interview_skill" | cut -d: -f1)
    [ -n "$apply_line" ] && [ -n "$bare_line" ]
    [ "$apply_line" -lt "$bare_line" ]
    pin "If \`--siw\` is present, set \`siw_mode=true\`" "$interview_skill"
    pin "Also set \`siw_mode=true\` when every supplied file path is inside \`siw/\`." "$interview_skill"
    pin "If some but not all paths are in \`siw/\` and \`--siw\` is absent, ask (AskUserQuestion) whether to run SIW mode." "$interview_skill"
    pin "read \`references/siw-mode.md\` now and resolve SIW context" "$interview_skill"
    pin "SIW mode uses the evidence-confidence profile at a 90% target" "$interview_skill"
    pin "In SIW mode, \`--research\` runs Phase R as usual and \`--ideate\` runs Phase 0 only in Greenfield" "$interview_skill"
    pin "so divergent framing never reframes away from the target spec" "$interview_skill"
    pin "In SIW mode, present the working hypothesis before the first question as a 2–4 sentence \`UNVERIFIED:\` statement" "$interview_skill"
    pin "In SIW mode, skip the standalone steps below and follow **Synthesize SIW Artifacts** and **Optional Apply** in \`references/siw-mode.md\`." "$interview_skill"

    # SIW behavior preserved from the former kramme:siw:discovery skill
    pin "Use the **evidence-confidence** profile with a 90% target and the resolved Work Context profile" "$siw_mode"
    pin "high-stakes architecture, data-model shape, refactor sequencing, and migration approach" "$siw_mode"
    pin "Before synthesis, assemble \`INTERVIEW RESULT:\` with all of:" "$siw_mode"
    pin "Any unresolved \`SPEC_STRENGTHENING_PLAN.md\`: stop before a new refinement pass" "$siw_mode"
    pin "\`AUDIT_*.md\`, \`PRODUCT_AUDIT.md\`, \`SIW_*.md\`" "$siw_mode"
    pin "Never overwrite the brief." "$siw_mode"
    pin "PLAN: Written to siw/DISCOVERY_BRIEF.md." "$siw_mode"
    pin "PLAN: Written to siw/SPEC_STRENGTHENING_PLAN.md." "$siw_mode"
    pin "Artifact readiness: <requirements-only|planning-ready> — <reason>" "$siw_mode"
    pin "EnterPlanMode" "$siw_mode"
    pin "When \`trackbed:siw:init\` invoked this run for its discover handoff, skip the plan-mode offer and the next-command suggestion" "$siw_mode"
    pin "references/siw-synthesis-checklist.md" "$siw_mode"
    pin "references/siw-apply-protocol.md" "$siw_mode"
    pin "validated \`INTERVIEW RESULT:\` and its artifact impact map" "$apply_protocol"
    pin_absent "decisions from Step 4" "$apply_protocol"
  '

  [ "$status" -eq 0 ] || {
    echo "$output"
    false
  }

  run python3 \
    "$BATS_TEST_DIRNAME/test_helper/guidance_contracts.py" \
    discovery-result-schema \
    "$BATS_TEST_DIRNAME/../skills/discovery:interview/references/siw-mode.md"
  [ "$status" -eq 0 ] || {
    echo "$output"
    false
  }
}

@test "discovery interview keeps SIW --apply user-only and confirmed in-session" {
  run bash -c '
    set -e
    cd "'"$BATS_TEST_DIRNAME"'/.."

    interview_skill="skills/discovery:interview/SKILL.md"
    siw_mode="skills/discovery:interview/references/siw-mode.md"
    apply_protocol="skills/discovery:interview/references/siw-apply-protocol.md"
    handoff="skills/siw:init/references/greenfield-discovery-handoff.md"

    pin "Honor \`apply_changes=true\` only when the user'\''s own message typed \`--apply\` or explicitly asked in this session to apply the strengthening plan." "$interview_skill"
    pin "A model-initiated invocation, including a call from another skill such as \`trackbed:siw:init\`, must not add \`--apply\`" "$interview_skill"
    pin "If \`apply_changes=true\` but the run is not SIW Refinement (no SIW mode, or SIW context resolves to Greenfield), tell the user \`--apply\` only applies to SIW Refinement, ignore it, and continue." "$interview_skill"
    pin "\`--apply\` has no effect in Greenfield" "$siw_mode"
    pin "Proceed only on explicit approval in this session; otherwise stop and leave the plan in place." "$apply_protocol"
    pin "If \`trash\` is installed, run \`trash siw/SPEC_STRENGTHENING_PLAN.md\` without suppressing errors." "$apply_protocol"

    pin "Invoke \`trackbed:discovery:interview\` through the Skill tool with exactly \`--siw <topic>\`" "$handoff"
    pin "skips its plan-mode offer and next-command suggestion" "$handoff"
    pin "Never pass \`--apply\`." "$handoff"
    pin "If the runtime cannot invoke the skill, stop and tell the user to run \`/trackbed:discovery:interview --siw <topic>\` and then \`/trackbed:siw:init siw/DISCOVERY_BRIEF.md\`." "$handoff"
    pin "If the discovery run does not create \`siw/DISCOVERY_BRIEF.md\`, stop without creating SIW workflow files." "$handoff"
    pin_absent "kramme:siw:discovery" "$handoff"
  '

  [ "$status" -eq 0 ] || {
    echo "$output"
    false
  }
}
