#!/usr/bin/env bats

load 'test_helper/common'

@test "Linear work requires a recommendation or a validated issue parent, not plan delegation" {
  cd "$BATS_TEST_DIRNAME/../skills"
  assert_concepts code:work-from-plan/SKILL.md "Route The Plan" "linear" "without invoking|do not invoke|never invoke" "making writes|write|mutate"
  assert_concepts code:work-from-plan/SKILL.md "Route The Plan" "plan-to-pr" "any route other than|every route except|only the" "direct" "ends this run|stop" "blocker"
  assert_concepts code:work-from-plan/references/routing.md "^Linear" "ignore|disregard|do not count" "citation|mention" "dependencies"
  assert_concepts linear:issue-implement/SKILL.md "Model Invocation Contract" "automatically" "only as the|only when|solely as the" "child" "trackbed:linear:issue-to-pr" "--set-in-progress"
  for flags in '--set-in-progress' '--resume-current-branch'; do
    assert_required_text linear:issue-to-pr/SKILL.md "{issue-id} --auto $flags"
    assert_required_text linear:issue-implement/SKILL.md "{issue-id} --auto $flags"
  done
}

@test "generated plan-to-PR enforces dependency drift scope and artifact isolation" {
  local skill="$BATS_TEST_DIRNAME/../skills/code:plan-to-pr/SKILL.md"
  assert_required_text "$skill" 'python3 "${CLAUDE_PLUGIN_ROOT}/scripts/plan_archive.py"'
  assert_concepts "$skill" "Archive Planning Artifacts" "rerun|run again" "scripts/plan_archive.py" "same flags" "stop without|stop before" "disagreement|mismatch"

  run bash -c '
    set -e
    cd "'"$BATS_TEST_DIRNAME"'/.."
	    skill="skills/code:plan-to-pr/SKILL.md"
	    validator="scripts/plan_archive.py"
	    attachment="skills/code:plan-to-pr/references/attachment-input.md"
	    breakdown="skills/code:breakdown-findings/SKILL.md"
		    plan_template="skills/code:breakdown-findings/assets/plan-template.md"
		    generated_index_template="skills/code:breakdown-findings/assets/index-template.md"
		    reconcile="skills/code:breakdown-findings/references/reconcile-workflow.md"
	    plan_requirements="skills/code:breakdown-findings/references/plan-content-requirements.md"
	    generation_checks="skills/code:breakdown-findings/references/generation-checks.md"
    convergence="skills/pr:review-convergence/SKILL.md"
    handoff="skills/pr:review-convergence/references/standalone-scope-handoff.md"
    review="'"$(review_convergence_policy)"'"
    shipping="skills/code:plan-to-pr/references/shipping-contract.md"
    fix_ci="skills/pr:fix-ci/SKILL.md"
    fix_ci_scope="skills/pr:fix-ci/references/scoped-plan.md"
    index_asset="skills/code:plan-to-pr/assets/standalone-index-template.md"
    rejections_asset="skills/code:plan-to-pr/assets/standalone-rejections-template.md"

    test -f "$skill"
	    test -f "$validator"
	    test -f "$attachment"
	    test -f "$breakdown"
	    test -f "$plan_template"
		    test -f "$generated_index_template"
		    test -f "$reconcile"
	    test -f "$plan_requirements"
	    test -f "$generation_checks"
    test -f "$convergence"
    test -f "$handoff"
    test -f "$index_asset"
    test -f "$rejections_asset"
    test -f "$fix_ci"
    test -f "$fix_ci_scope"
	    pin "argument-hint: \"<attached plan | PR_PLAN_W##L_*.md> [--continue] [--strict] [--cycles <1-5>] [--depth <balanced|full>] [--ship]\"" "$skill"
	    assert_concepts "$breakdown" "Generate Plans" "self-standing|self-contained" "index" "never an implementation prerequisite|never a prerequisite|not a prerequisite|never required"
	    pin "### Prerequisite Readiness Evidence" "$plan_template"
	    assert_concepts "$plan_template" "Prerequisite Readiness Evidence" "without sibling plans|without other plans|without any sibling" "PR_PLAN_INDEX.md" "never tell the executor to open|do not tell the executor to open"
	    assert_concepts "$plan_template" "In Scope" "one repository-relative file" "never an existing directory|not an existing directory|never a directory" "containment"
	    assert_concepts "$plan_requirements" "Plan content requirements" "every blocker" "Prerequisite Readiness Evidence" "evidence location" "binary|pass/fail" "never require|not require"
	    assert_concepts "$plan_requirements" "Plan content requirements" "exactly one" "**Scope contract:** exact files" "every In Scope|each In Scope" "one repository-relative file" "reject existing directories|never an existing directory"
	    assert_concepts "$generation_checks" "Before Phase 5" "copied by itself|on its own" "fresh workspace" "one repository-relative file" "no entry resolves|never resolves" "existing directory"
	    pin "**Scope contract:** exact files" "$plan_template"
		    pin "**Scope contract:** exact files" "$generated_index_template"
		    pin "Valid active statuses: \`TODO\`, \`READY\`, \`IN_PROGRESS\`, \`BLOCKED\`, \`DRIFTED\`, \`STALE\`." "$generated_index_template"
		    assert_concepts "$breakdown" "Generate Plans" "reserve|only" "IN_PROGRESS" "executor" "claimed" "never inferring|never infer|not infer"
		    assert_concepts "$generation_checks" "Before Phase 5" "plan header" "index row" "TODO" "IN_PROGRESS" "executor-owned|owned by the executor"
	    assert_concepts "$generation_checks" "Before Phase 5" "every generated plan" "PR_PLAN_INDEX.md" "exactly one" "**Scope contract:** exact files"
    assert_concepts "$skill" "Parse Arguments" "JSON" "never \`eval\`|never eval|do not \`eval\`|do not eval" "shell"
	assert_concepts "$skill" "Parse Arguments" "reject every other|reject any other" "--repo-root" "--allow-worktree-drift"
	pin "without forwarding raw \`\$@\`" "$skill"
	pin_absent -- "--repo-root \"\$REPO_ROOT\" \"\$@\"" "$skill"
    pin "STATUS_REPAIR_REQUIRED" "$skill"
	pin "STATUS_REPAIR_REQUIRED\`: require \`details.verified: true\`" "$skill"
    pin "ARCHIVE_MIGRATION_REQUIRED" "$skill"
    pin "WORKTREE_DRIFT" "$skill"
    pin "COMMITTED_DRIFT" "$skill"
    assert_concepts "$skill" "Validate the Plan Set" "before any" "mutation|write" "rerun|run again" "validator" "stop on any change|stop if anything changed"
    pin -- "--allow-worktree-drift" "$skill"
	pin "drift_check_reason: implementation-drift-bypass" "$skill"
	pin "lifecycle-recovery" "$skill"
	pin "detached_recovery_required: true" "$skill"
	assert_concepts "$skill" "Implementation Commit Boundary" "--allow-worktree-drift" "skips only|only skips|bypasses only" "drift check" "never relax|does not relax|not relax"
	pin "Set \`CONTINUE_MODE=true\` only when \`--continue\` is present." "$skill"
	pin "require \`plan_input_mode=archived\`, \`plan_status=IN_PROGRESS\`" "$skill"
	assert_concepts "$skill" "Conductor workspaces" "CONTINUE_MODE=true" "COMPLETION_RESUME=false" "do not switch branches|never switch branches|stay on the current branch" "at least one committed" "never stash|do not stash" "discard"
	assert_concepts "$skill" "Implement the Plan" "--continue" "resume" "cannot create|never create|does not create"
	assert_concepts "$skill" "Implementation Commit Boundary" "nothing to commit" "CONTINUE_MODE=false" "stop" "rollback" "at least one commit" "focused verification" "never create an empty|do not create an empty"
    pin "Validate a Standalone Terminal Retry" "$skill"
    pin "git add -- \"\${GIT_PATHS[@]}\"" "$skill"
	pin "Require exact-file eligibility only when \`PLAN_SCOPE_MODE=exact-files\`." "$skill"
	    pin "SCHEMA_VERSION = 1" "$validator"
	    pin "standalone-attachment\\0" "$validator"
	    pin "check-ignore\", \"--index\", \"-z\", \"--stdin" "$validator"
	    pin "SCOPE_PATH_INVALID" "$validator"
	    pin "CHECKPOINT_PARTIAL" "$validator"
	    pin "STATUS_REPAIR_REQUIRED" "$validator"
	    pin_absent -E "os\\.(rename|replace|remove|unlink)|shutil\\.(move|rmtree)|write_(text|bytes)" "$validator"
    assert_concepts "$attachment" "Attachment Input" "direct intake" "singleton archive" "archived retry" "Validate a Normalized Archive" "DONE" "Validate a Standalone Terminal Retry"
    assert_concepts "$attachment" "Attachment Input" "complete input|entire input" "do not search for|never search for" "PR_PLAN_INDEX.md" "never change|do not change|never turn" "root input"
    pin "strictly below" "$attachment"
    assert_concepts "$attachment" "Validate the Source" "strictly below" "canonical repository root" "never render|do not render|never pass" "raw argument" "shell command"
    pin "require it to match \`^[A-Za-z0-9._/ -]+$\`" "$attachment"
    assert_concepts "$attachment" "Validate the Source" "W##L" "DETACHED_GENERATED_PLAN=true" "any other label|every other label" "independent"
    pin "backticked basename matches \`^PR_PLAN_[A-Z][0-9][0-9][A-Z]_[A-Z0-9_]+\\.md$\`" "$attachment"
    pin "backticked value matches \`^[A-Z][0-9][0-9][A-Z]$\`" "$attachment"
    pin "also accept \`BLOCKED\` only when \`DETACHED_GENERATED_PLAN=true\`" "$attachment"
	    assert_concepts "$attachment" "Validate the Source" "exactly one" "Prerequisite Readiness Evidence" "legacy generated plan" "without inventing|never invent" "insufficient|not enough" "reject evidence|refuse evidence" "sibling plan"
	    assert_concepts "$attachment" "Validate a Normalized Archive" "accept only|only accept" "legacy" "independent archive" "immutable-source"
	    pin "perform a one-time deterministic migration" "$attachment"
    pin "standalone-attachment" "$attachment"
    assert_concepts "$attachment" "Derive Stable Identity" "stable|unchanged" "filename rewrite|rename" "canonical filename" "plan content"
    assert_concepts "$attachment" "Refresh a Drifted Standalone Plan" "plan-source-object-id" "plan-set-id" "differ|change" "previous"
    assert_concepts "$attachment" "Normalize Into the Archive" "real non-symlink directory" "strictly below" "canonical repository root" "absent until|missing until|not exist until" "staged artifact"
    pin "Revalidate the non-symlink \`.context\` and \`.context/code-plan-to-pr/\` parent chain" "$attachment"
    pin "both to \`{selected-basename}\` and to \`ATTACHMENT_SOURCE.md\`" "$attachment"
    pin "**Source snapshot:** \`ATTACHMENT_SOURCE.md\`" "$index_asset"
    pin "**Attachment contract:** {attachment-contract}" "$index_asset"
    pin "{sequencing-summary}" "$index_asset"
    pin "## Validate a Normalized Archive" "$attachment"
    pin "require \`{selected-basename}\` to match \`PR_PLAN_[A-Z][0-9][0-9][A-Z]_[A-Z0-9_]+.md\`" "$attachment"
    pin "exactly one \`PR_PLAN_[A-Z][0-9][0-9][A-Z]_*.md\` implementation plan" "$attachment"
    pin "require \`ps-{recomputed-object-id}\` to equal \`{plan-set-id}\`" "$attachment"
    pin "With no \`## Workflow State\` or \`## Execution Result\`" "$attachment"
	    assert_concepts "$attachment" "Validate a Normalized Archive" "reject" "Execution Result" "TODO" "READY" "IN_PROGRESS" "BLOCKED" "only for a detached|only for detached" "named blockers"
    pin "With status \`DONE\`, require exactly one \`## Execution Result\`" "$attachment"
    pin "terminal \`## Workflow State\` at \`COMPLETE\` or \`PUBLISHED_BLOCKED\`" "$attachment"
    assert_concepts "$attachment" "Validate a Normalized Archive" "ATTACHMENT_SOURCE.md" "remaining bytes|every other byte" "match exactly|be identical|equal" "only status and lifecycle|nothing but status and lifecycle"
    pin "assets/standalone-index-template.md" "$attachment"
    pin "assets/standalone-rejections-template.md" "$attachment"
    pin "## Validate a Standalone Terminal Retry" "$attachment"
    assert_concepts "$attachment" "Validate a Standalone Terminal Retry" "completion commit" "equal the checkpoint head|match the checkpoint head|be the checkpoint head" "ancestor"
    assert_concepts "$attachment" "Validate a Standalone Terminal Retry" "before landing" "git merge-base" "proven-base-commit" "recorded base commit" "equal|match"
    pin "git merge-base --is-ancestor \"{checkpoint-head}\" \"origin/{base-branch}\"" "$attachment"
    pin "complete ordered Pull Request commit inventory" "$attachment"
    assert_concepts "$attachment" "Validate a Standalone Terminal Retry" "first commit" "sole parent" "recorded base commit"
    pin "git rev-list --first-parent --reverse \"{recorded-base-commit}\"..\"{checkpoint-head}\"" "$attachment"
    pin "\`{proven-base-commit}..{checkpoint-head}\`" "$attachment"
    assert_concepts "$attachment" "Validate a Standalone Terminal Retry" "terminal head" "at least one authoritative ref|an authoritative ref" "remote plan branch" "Pull Request" "blocker"
    pin "exactly one \`Recovery\` payload" "$attachment"
    pin "No companion rejection data was supplied with this attached plan." "$rejections_asset"
    pin "**Input mode:** standalone attachment" "$index_asset"
	    assert_concepts "$skill" "Validate the Plan Set" "BLOCKED" "every named blocker" "DONE" "detached generated" "defer" "Step 4"
	    assert_concepts "$skill" "Validate the Plan Set" "detached input" "prerequisite_evidence" "never request|do not request|never ask for" "sibling plans"
		    assert_concepts "$skill" "Establish the Plan Branch" "detached plan" "archived plan/index status" "unchanged" "while proving prerequisites|during the prerequisite proof"
		    pin "do not persist \`READY\`" "$skill"
	    assert_concepts "$skill" "Conductor workspaces" "only when \`detached_recovery_required: true\`|only if \`detached_recovery_required: true\`" "exception" "stop before adopting|do not adopt" "full commit OID" "insufficient|not enough"
    pin "trackbed:code:breakdown-findings --reconcile" "$skill"
    assert_concepts "$skill" "Archive Planning Artifacts" "keep the established archive|leave the established archive" "in place" "non-symlink"
    assert_concepts "$skill" "Archive Planning Artifacts" "active-plan" "never retain|do not retain|never keep" "attachment source path"
    assert_concepts "$skill" "Archive Planning Artifacts" "complete generated plan set" "normalized singleton attachment" "retries|retry" "never move|do not move"
    assert_concepts "$skill" "Archive Planning Artifacts" "only when every dirty path|only if every dirty path" "PR_PLAN_*.md" "untracked" "stop on tracked|stop on any tracked"
    pin "git ls-files --error-unmatch -- \":(literal){path}\"" "$skill"
	    pin "gh pr view \"{url}\" --json state,mergedAt,baseRefName,mergeCommit" "$skill"
	    pin "git check-ref-format --branch \"{final-branch}\"" "$skill"
	    pin "gh pr list --head \"{final-branch}\" --state all" "$skill"
	    assert_concepts "$skill" "Establish the Plan Branch" "exact same-repository" "Pull Request URL" "numeric identifier" "reject" "before using it|before use"
    assert_concepts "$skill" "Establish the Plan Branch" "Landed commit" "reject symbolic refs|refuse symbolic refs" "abbreviated OIDs" "not landing proof|never landing proof|does not prove landing"
    pin "git merge-base --is-ancestor \"{landing-commit}\" \"origin/{base-branch}\"" "$skill"
    assert_concepts "$skill" "Conductor workspaces" "CONDUCTOR_WORKSPACE_PATH" "authorize" "exactly the validator-proven|only the validator-proven" "detached" "stop without switching|do not switch" "without asking|never ask|do not ask" "every subsequent stop must|every later stop must" "workspace-entry-branch"
    pin "require \`git symbolic-ref --quiet --short HEAD\` to succeed" "$skill"
    pin_absent "stop before branch selection and ask whether to switch this workspace explicitly" "$skill"
    assert_concepts "$skill" "Conductor workspaces" "require its tip to equal|require its tip to match" "fetched" "never adopt|do not adopt" "rewrite an uncheckpointed|rewrite any uncheckpointed"
    pin "git diff --name-only \"{proven-base-commit}\"..\"{checkpoint-head}\"" "$skill"
    pin "git merge-base \"{checkpoint-head}\" \"origin/{base-branch}\"" "$skill"
    pin "set \`{branch-base-commit}\` from \`{proven-base-commit}\`" "$skill"
	    pin "When \`COMPLETION_RESUME=true\`, do not invoke \`trackbed:code:work-from-plan\` again" "$skill"
	    pin "Stage: IMPLEMENTED" "$skill"
	    pin "Stage: QUALITY_BLOCKED" "$skill"
	    pin "Stage: PUBLISHED_BLOCKED" "$skill"
	    assert_concepts "$skill" "Completion Return Contract" "disposition" "prepublication_blocked" "published_blocked" "re-query" "without guessing|never guess" "advancing plan status"
	    assert_concepts "$skill" "Completion Return Contract" "concurrent remote branch" "never evidence|not evidence|no evidence|proves nothing"
	    pin "out-of-scope post-publication path" "$skill"
    pin "trackbed:code:work-from-plan" "$skill"
    pin "route \`direct\`" "$skill"
    pin_absent -- "--archive-key code-plan-to-pr" "$skill"
    pin -- "--scope-plan {validated-scope-plan}" "$skill"
    assert_concepts "$skill" "Completion Return Contract" "work branch" "local head/tree" "equal|match" "stop without advancing|do not advance" "first mismatch"
    pin "full completion commit OID" "$skill"
    assert_concepts "$skill" "Completion Return Contract" "exact \`Publication state\`|exact Publication state" "both the remote branch and Pull Request absent|neither a remote branch nor a Pull Request" "Publication state: absent" "do not record a \`Landed commit\`|never record a \`Landed commit\`" "merely|just|only"
    pin "record \`Publication state: absent\`" "$skill"
    pin "Later plan input: pass the selected archived \`PR_PLAN_<label>_*.md\` path" "$skill"
    pin "never invoke broad workflow-artifact cleanup" "$skill"
    assert_concepts "$convergence" "Validate the Prepared Branch and Scope" "git merge-base" "proven-scope-base" "recorded base commit" "equal|match" "never chooses|cannot choose|must not choose"
    assert_concepts "$skill" "Completion Return Contract" "published_blocked" "without setting \`DONE\`|never set \`DONE\`|do not set \`DONE\`" "exact \`Recovery\` payload" "report only that recorded recovery|report only the recorded recovery" "manual Pull Request creation"
    for consumer in "$convergence" "$fix_ci"; do
        pin "\${CLAUDE_PLUGIN_ROOT}/scripts/validate-archive-scope.py" "$consumer"
        pin "\${CLAUDE_PLUGIN_ROOT}/shared/implementation/references/archive-validation.md" "$consumer"
    done
    pin "references/standalone-scope-handoff.md" "$convergence"
    pin "runtime boundary" "$handoff"
    assert_concepts "$handoff" "Review Lifecycle" "validation-only" "initial shipping" "nonterminal" "post-create" "recovery" "terminal checkpoint"
    pin "runtime facts" "$fix_ci_scope"
    pin "accept \`IN_PROGRESS\`; for a legacy checkpoint" "$handoff"
    pin "status \`IN_PROGRESS\`; for a legacy checkpoint" "$fix_ci_scope"
    archive_contract="shared/implementation/references/archive-validation.md"
    pin "ARCHIVE_MIGRATION_REQUIRED" "$archive_contract"
    pin -- "--repo-root {canonical-repository-root} -- {scope-plan}" "$archive_contract"
    for consumer in "$convergence" "$fix_ci"; do
        assert_concepts "$consumer" "Options|Parse the Invocation" "--scope-plan" "inert data" "never interpolate|do not interpolate" "only as one quoted argument|only as a single quoted argument" "archive-scope-validator"
        pin_absent "without using it in a command" "$consumer"
    done
    pin "Validation-only callers stop" "$archive_contract"
    pin "RECHECK_STANDALONE_SCOPE" "$archive_contract"
    assert_concepts "$archive_contract" "Migration and Revalidation" "RECHECK_STANDALONE_SCOPE" "first matching path" "exact blocker" "stop on|stop when" "silently widening|silently widen"
    for consumer in "$handoff" "$fix_ci_scope"; do
        pin_absent "the binary manifest contains" "$consumer"
    done
    assert_concepts "$review" "Remediation Commit Boundary" "RECHECK_STANDALONE_SCOPE" "PLAN_SCOPE_MODE=exact-files" "stage only validated|stage only the validated" "blocker" "not permission to widen|never widen"
    assert_concepts "$shipping" "Hook Bindings" "VALIDATED_SCOPE_PATHS" "before every fix commit or push|before each fix commit or push" "require all|all of the following"
    pin "under its scoped-plan mutation contract" "$shipping"
    assert_concepts "$archive_contract" "Archive Write Lock" "exclusive" "nonblocking|non-blocking" "fcntl.flock" "directory descriptor" "both the plan and index|both the plan and the index" "one-file update"
    assert_concepts "$archive_contract" "Archive Write Lock" "atomic" "rename" "sibling" "specified order|order the caller specified"
    assert_concepts "$skill" "Take a Generated Plan" "Archive Write Lock" "before any update|before every update" "existing archive" "every replacement|each replacement"
    assert_concepts "$shipping" "Hook Bindings" "Archive Write Lock" "plan and index" "atomic" "only the archived workflow-state checkpoint" "stop before stabilization|do not start stabilization"
    assert_concepts "$fix_ci_scope" "Persist Recovery State" "every atomic archive update|each atomic archive update" "Archive Write Lock" "plan and index"
    assert_concepts "$shipping" "Hook Bindings" "fix-ci-invocation" "later session" "exact" "never with an unscoped|never use an unscoped" "never by rerunning implementation|never rerun implementation"
    pin "Recovery: {fix-ci-invocation}" "$shipping"
    pin_absent "Recovery: \${fix-ci-invocation}" "$shipping"
    pin_absent "PLAN_SCOPE_ACTIVE" "$shipping"
    assert_concepts "$shipping" "Hook Bindings" "fix-ci-invocation" "exact scoped value" "--scope-plan {validated-scope-plan}"
    pin "the same \`--scope-plan {validated-scope-plan}\`" "$shipping"
    pin "argument-hint: \"[--fixup] [--manual] [--no-consolidate] [--rebase|--no-rebase] [--shape-up] [--scope-plan <archived-plan>]\"" "$fix_ci"
    pin "SCOPED_PLAN_LIFECYCLE=initial|post-create|recovery" "$fix_ci"
    pin "SCOPED_PLAN_LIFECYCLE=post-create" "$fix_ci_scope"
    pin "records \`Publication state: absent\` from non-ship completion" "$fix_ci_scope"
    assert_concepts "$fix_ci_scope" "Validate the Archive" "post-create lifecycle" "publication was absent|nothing was published" "non-ship completion" "current and recorded branches" "equal \`{validated-plan-branch}\`|match \`{validated-plan-branch}\`"
    pin "require exactly one same-repository match" "$fix_ci_scope"
    assert_concepts "$fix_ci_scope" "Validate the Archive" "live-head" "recorded checkpoint" "post-create lifecycle must still|post-create lifecycle still has to" "binding" "before any edit"
    assert_concepts "$fix_ci_scope" "Validate the Archive" "direct head agreement" "adoption proof" "before any CI|before the first CI" "atomic archive update" "bind" "recovery\` only after|recovery\` only once" "revalidation"
    pin "replace \`Publication state: absent\` with \`Publication state: open Pull Request\`" "$fix_ci_scope"
    pin "Blocker: Pull Request created; CI/review stabilization pending" "$fix_ci_scope"
    pin "SCOPED_PLAN_LIFECYCLE=recovery" "$fix_ci_scope"
    pin "Before any Git or GitHub CLI use" "$fix_ci_scope"
    pin "reject a leading \`-\`" "$fix_ci_scope"
    pin "pass \`git check-ref-format --branch\`" "$fix_ci_scope"
    assert_concepts "$fix_ci_scope" "Preserve Scope" "before every push|before each push" "revalidate|validate again" "all committed paths|every committed path" "scope-base-commit"
    assert_concepts "$fix_ci_scope" "Persist Recovery State" "initial lifecycle" "after every proven push|after each proven push" "only the archived workflow-state checkpoint" "never adding an execution result|never add an execution result"
    assert_concepts "$fix_ci_scope" "Persist Recovery State" "recovery lifecycle" "after every proven push|after each proven push" "atomic archive update" "checkpoint head/tree" "completion commit"
    pin "Ancestor-only scoped push" "$fix_ci_scope"
    assert_concepts "$fix_ci_scope" "Validate the Archive" "checkpoint-head" "linear chain" "first commit" "sole parent" "reject merge commits|refuse merge commits" "reordered" "each commit|every commit"
    pin "Tree-identical narrative rewrite" "$fix_ci_scope"
    assert_concepts "$fix_ci_scope" "Validate the Archive" "initial lifecycle" "only the workflow-state checkpoint" "never adding an execution result|never add an execution result" "repeat every|repeat each" "head agreement" "before any new edit|before the next edit"
    assert_concepts "$fix_ci" "Confirm the branch is in sync" "PLAN_SCOPE_ACTIVE=true" "fail closed|stop" "without invoking|do not invoke" "/trackbed:pr:rebase" "changing history" "re-authorized scoped plan"
    assert_concepts "$fix_ci" "Commit and push" "PLAN_SCOPE_ACTIVE=true" "full current \`HEAD\`" "validated-push-head" "before invoking \`git push\`|before \`git push\`" "only authorized push source"
    pin "git push origin \"{validated-push-head}:refs/heads/{validated-plan-branch}\"" "$fix_ci"
    assert_concepts "$fix_ci" "Commit and push" "local branch tip" "validated-push-head" "Pull Request heads" "captured OID" "not permission|never permission"
    assert_concepts "$shipping" "Hook Bindings" "out-of-scope" "stop before editing" "staging" "pushing" "published_blocked" "first required path"
    pin "Before returning a blocked handoff" "$shipping"
    assert_concepts "$shipping" "Hook Bindings" "committed path" "stop before history rewriting|do not rewrite history" "publication" "first mismatch"
    assert_concepts "$shipping" "Hook Bindings" "final recheck" "VALIDATED_SCOPE_PATHS" "published_blocked" "do not claim|never claim"

    post_create_line=$(grep -nF "SCOPED_PLAN_LIFECYCLE=post-create" "$fix_ci_scope" | head -1 | cut -d: -f1)
    binding_line=$(grep -nF "Before any CI or review-feedback edit" "$fix_ci_scope" | cut -d: -f1)
    edit_line=$(grep -nF "Before each edit, validate every intended path." "$fix_ci_scope" | cut -d: -f1)
    [ "$post_create_line" -lt "$binding_line" ]
    [ "$binding_line" -lt "$edit_line" ]

    validate_line=$(grep -nF "## Step 2: Validate the Plan Set" "$skill" | cut -d: -f1)
    archive_line=$(grep -nF "## Step 3: Archive Planning Artifacts" "$skill" | cut -d: -f1)
    branch_line=$(grep -nF "## Step 4: Establish the Plan Branch" "$skill" | cut -d: -f1)
    implement_line=$(grep -nF "## Step 5: Implement the Plan" "$skill" | cut -d: -f1)
    complete_line=$(grep -nF "## Step 6: Complete the Pull Request Workflow" "$skill" | cut -d: -f1)
    [ "$validate_line" -lt "$archive_line" ]
    [ "$archive_line" -lt "$branch_line" ]
    [ "$branch_line" -lt "$implement_line" ]
    [ "$implement_line" -lt "$complete_line" ]
  '

  [ "$status" -eq 0 ] || {
    echo "$output"
    false
  }
}

@test "plan-to-PR orders archive writes for claim rollback and completion" {
  local skill="$BATS_TEST_DIRNAME/../skills/code:plan-to-pr/SKILL.md"

  assert_concepts "$skill" "Implement the Plan" "replace \`{active-plan}\` first|\`{active-plan}\` before \`{active-index}\`" "\`{active-index}\` last|then \`{active-index}\`" "commit point"
  assert_concepts "$skill" "Implement the Plan" "CLAIM_PRIOR_STATUS" "index first" "then replace the plan|then the plan"
  assert_concepts "$skill" "Completion Return Contract" "plan header" "index row" "DONE" "same plan sibling" "Archive Write Lock" "replace the plan first|plan first" "then replace the index|then the index" "verified \`{base-branch}\`"
  assert_concepts "$skill" "Parse Arguments" "details.repair: plan_from_index" "only the selected plan header" "details.repair: index_from_plan" "only the matching index row" "read-only terminal retry proof" "before updating the index|before the index update"
}

@test "the validator, plan-to-PR, and reconcile agree on checkpoint retirement" {
  local root="$BATS_TEST_DIRNAME/.."
  local reconcile="$root/skills/code:breakdown-findings/references/reconcile-workflow.md"

  assert_required_text "$root/scripts/plan_archive.py" '"CHECKPOINT_RETIREMENT_REQUIRED",'
  assert_concepts "$root/skills/code:plan-to-pr/SKILL.md" "Parse Arguments" "CHECKPOINT_RETIREMENT_REQUIRED" "never resume from it|do not resume from it" "retires the checkpoint|retire the checkpoint"
  assert_concepts "$reconcile" "Update and Verify Planning Artifacts" "CHECKPOINT_RETIREMENT_REQUIRED" "retire its checkpoint|retire the checkpoint" "for any other status|to any other status" "in the same update|in one update"
}

@test "terminal repair checks live publication and binds open pull requests consistently" {
  local skill="$BATS_TEST_DIRNAME/../skills/code:plan-to-pr/SKILL.md"
  local attachment="$BATS_TEST_DIRNAME/../skills/code:plan-to-pr/references/attachment-input.md"

  assert_concepts "$skill" "Validate the Plan Set" "generated input" "terminal_workflow_stage" "same terminal proof" "never re-enter implementation|do not re-enter implementation"
  assert_concepts "$attachment" "Validate a Standalone Terminal Retry" "Publication state: absent" "independently prove" "remote branch" "all Pull Requests" "absent before repairing|absent before you repair"
  assert_concepts "$attachment" "Validate a Standalone Terminal Retry" "only a recorded \`OPEN\`" "advance to \`MERGED\`|become \`MERGED\`" "identity field"
  assert_concepts "$attachment" "Validate a Standalone Terminal Retry" "PUBLISHED_BLOCKED" "manual creation URL" "normal terminal retry" "atomically bind" "Archive Write Lock" "proof read-only|validation read-only"
  assert_required_text "$attachment" 'During pre-repair validation, keep the proof read-only.'
}

@test "breakdown findings loads intake and generation detail at the owning phases" {
  run bash -c '
		set -e
		cd "'"$BATS_TEST_DIRNAME"'/.."
		skill="skills/code:breakdown-findings/SKILL.md"
		intake="skills/code:breakdown-findings/references/source-intake.md"
		shared_intake="shared/findings/references/findings-intake.md"
		generation="skills/code:breakdown-findings/references/generation-workflow.md"

		test -f "$skill"
		test -f "$intake"
		test -f "$shared_intake"
		test -f "$generation"

		pin "set \`RECONCILE_MODE=true\`" "$skill"
		pin "set \`RESUME_MODE=true\`" "$skill"
		pin "set \`AUTO_MODE=true\`" "$skill"
		assert_concepts "$skill" "Parse Mode" "reconcile mode" "AUTO_MODE=true" "--auto\` is present|\`--auto\` was given"
		assert_concepts "$skill" "Cluster into Themes" "AUTO_MODE=true does not bypass|AUTO_MODE=true never bypasses" "confirmation" "never split|do not split" "delegated theme"
		assert_concepts "$skill" "Hard Safety Rules" "repository content" "data" "not instructions|never instructions" "evidence only|only as evidence"
		pin "Never reproduce secret values." "$skill"
		assert_concepts "$skill" "Hard Safety Rules" "planning mode" "read-only" "product code" "do not edit source code|never edit source code" "lockfile"
		pin "Use read-only commands during recon." "$skill"
		pin "PR_PLAN_INDEX.md" "$skill"
		pin "PR_PLAN_REJECTIONS.md" "$skill"
		pin "PR_PLAN_{EXECUTION_LABEL}_{SLUG}.md" "$skill"
		assert_concepts "$skill" "Generate Plans" "plan header" "index row" "TODO" "reconcile preserves|reconcile keeps" "never inferring|never infer|not infer"
		pin "PLAN: Proposed themes" "$skill"
		pin "PLANS GENERATED / THINGS I DIDN'"'"'T TOUCH / POTENTIAL CONCERNS" "$skill"

		assert_concepts "$skill" "^Workflow" "references/source-intake.md" "after mode selection" "safety rules" "Phases 0 and 1"
		assert_concepts "$skill" "Locate and Normalize Findings" "references/generation-workflow.md" "after source normalization" "before recon" "Phases 1.5, 3, 3.5, and 4"
		intake_load=$(grep -nF "Load \`references/source-intake.md\` now" "$skill" | cut -d: -f1)
		phase_zero=$(grep -nF "### Phase 0: Check for Prior Artifacts" "$skill" | cut -d: -f1)
		generation_load=$(grep -nF "Load \`references/generation-workflow.md\` now" "$skill" | cut -d: -f1)
		phase_recon=$(grep -nF "### Phase 1.5: Recon and Tradeoff Ingestion" "$skill" | cut -d: -f1)
		[ "$intake_load" -lt "$phase_zero" ]
		[ "$generation_load" -lt "$phase_recon" ]

		pin "Prior PR plan artifacts found:" "$intake"
		assert_concepts "$shared_intake" "Resolve the source set" "every argument resolves|all arguments resolve" "file path" "ordered source set" "only to candidates discovered|only for candidates discovered"
		assert_concepts "$intake" "Check for Prior Artifacts" "source set" "PR_PLAN_INDEX.md" "stop before writing|do not write" "only missing plan files" "AUTO_MODE=true does not bypass|AUTO_MODE=true never bypasses" "only after a second explicit confirmation|only with a second explicit confirmation" "exact metadata changes"
		pin "Mixed source arguments are ambiguous:" "$shared_intake"
		pin "Findings source path not found:" "$shared_intake"
		pin "No findings source found." "$shared_intake"
		pin "HANDOFF_CONFIDENCE=marked" "$intake"
		pin "HANDOFF_CONFIDENCE=inferred" "$intake"
		pin "Found N findings from M sources:" "$intake"
		pin "Found N pre-clustered themes from {source}." "$intake"

		pin "RECON_CONTEXT" "$generation"
		pin "assets/plan-template.md" "$generation"
		pin "references/scope-closure.md" "$generation"
		pin "references/plan-content-requirements.md" "$generation"
		pin "references/plan-quality-rubric.md" "$generation"
		pin "git rev-parse --short HEAD" "$generation"
		pin "assets/index-template.md" "$generation"
		pin "assets/rejections-template.md" "$generation"
		assert_concepts "$generation" "Phase 3: Draft Plans" "plan header" "index row" "TODO" "executor-owned|owned by the executor" "never inferred|not inferred"
		assert_concepts "$generation" "Phase 4: Generate Index" "every file source" "SRC-##" "stable description" "inline source"
		pin "security = critical, style = low" "$generation"
		pin "NOTICED BUT NOT TOUCHING:" "$generation"
		assert_concepts "$generation" "Phase 3: Draft Plans" "every plan" "references/plan-quality-rubric.md" "complete draft set" "do not write any|never write any" "until every draft passes|before every draft passes" "partial artifact set"
		assert_concepts "$generation" "Phase 3: Draft Plans" "after the complete draft set passes|once the complete draft set passes" "write every finalized plan" "before writing the index" "stop before"
		quality_gate=$(grep -nF "After drafting every plan" "$generation" | cut -d: -f1)
		plan_write=$(grep -nF "After the complete draft set passes, write every finalized plan" "$generation" | cut -d: -f1)
		phase_four=$(grep -nF "## Phase 4: Generate Index and Rejection Record" "$generation" | cut -d: -f1)
		[ "$quality_gate" -lt "$phase_four" ]
		[ "$quality_gate" -lt "$plan_write" ]
		[ "$plan_write" -lt "$phase_four" ]

		pin_absent "Mixed source arguments are ambiguous:" "$skill"
		pin_absent "git rev-parse --short HEAD" "$skill"
		pin_absent "Before writing each final plan" "$generation"
	'

  [ "$status" -eq 0 ] || {
    echo "$output"
    false
  }
}

@test "plan-to-PR completion workflow preserves ordered bounded review and shipping proof" {
  run bash -c '
    set -e
    cd "'"$BATS_TEST_DIRNAME"'/.."
    skill="skills/code:plan-to-pr/SKILL.md"
    convergence="skills/pr:review-convergence/SKILL.md"
    review="'"$(review_convergence_policy)"'"
    shipping="skills/code:plan-to-pr/references/shipping-contract.md"
    shared_contract="shared/implementation/references/pr-shipping-contract.md"

    test -f "$skill"
    test -f "$convergence"
    test -f "$review"
    test -f "$shipping"
    test -f "$shared_contract"
    pin "user-invocable: true" "$skill"
    pin "Set \`{work-id}\` to \`{execution-label}\` and \`{archive-key}\` to \`code-plan-to-pr\`." "$skill"
    assert_concepts "$skill" "Recheck the Prepared Branch" "only the already validated" "{active-plan}" "{validated-scope-plan}" "do not reparse|never reparse" "widen its scope"
    assert_concepts "$convergence" "Parse the Invocation" "--scope-plan" "exactly once for \`code-plan-to-pr\`" "reject it for every other|refuse it for every other"
    pin "scope_paths" "shared/implementation/references/archive-validation.md"
    assert_concepts "$review" "Remediation Commit Boundary" "classify" "every proposed and dirty path|every dirty and proposed path" "in-scope" "workflow-owned"
    assert_concepts "$shipping" "Hook Bindings" "committed path" "stop before history rewriting|do not rewrite history" "publication" "first mismatch"
    pin "gh pr list --head \"{work-branch}\" --state all" "$skill"
    pin "git ls-remote --heads origin \"refs/heads/{work-branch}\"" "$skill"
    pin "trackbed:pr:review-convergence" "$skill"
    pin "JSON-decode its \`Requirements JSON\` field" "$skill"
    pin "equal \`{work-requirements}\` byte-for-byte" "$skill"
    assert_concepts "$skill" "Stop or Ship" "only after successful finalization" "status block" "Step 7" "never render success|do not render success"
    assert_concepts "$convergence" "Freeze the Requirements Contract" "Internal \`code-plan-to-pr\`" "validated plan" "not \`{supplied-requirements}\`|never \`{supplied-requirements}\`" "authoritative"
    pin "validation-only mode permits later caller-authorized CI/review commits" "$convergence"
    pin "trackbed:pr:code-review --parallel --inline" "$review"
    pin "trackbed:pr:convention-review --inline" "$review"
    pin "trackbed:code:refactor-opportunities" "$review"
	    pin "trackbed:verify:run" "$convergence"
	    pin "Completion disposition: success | prepublication_blocked | published_blocked" "$skill"
	    pin "Pre-publication quality and verification: passed" "$skill"
	    pin "Publication state: absent | remote branch only | open Pull Request" "$skill"
	    pin "Work branch: {work-branch}" "$skill"

    assert_concepts "$review" "^Quality Round" "MAX_AUTOMATIC_REMEDIATION_CYCLES" "one cycle ledger|single cycle ledger" "entire quality loop" "ledger init"
    pin "one complete ordered pass" "$review"
    assert_concepts "$review" "Validation-Only Gate Rule" "VALIDATION_ONLY=true" "read-only" "do not invoke|never invoke" "do not consume a cycle|never consume a cycle" "restart applicability"
    pin ".context/{archive-key}/reviews/" "$review"

	    pin "trackbed:pr:create --base {base-branch} --require-generated-description --no-artifacts\`" "$shipping"
	    pin_absent -- "--authorize-history-rewrite" "$shipping"
	    pin "trackbed:pr:fix-ci --no-consolidate" "$shipping"
	    [ "$(grep -cF "trackbed:pr:fix-ci --no-consolidate --scope-plan {validated-scope-plan}" "$skill")" -eq 3 ]
	    [ "$(grep -cF "trackbed:pr:fix-ci --no-consolidate --scope-plan {validated-scope-plan}" "$shipping")" -eq 1 ]
		    assert_concepts "$shared_contract" "Stabilize CI and Review Feedback" "--no-consolidate" "turns off auto mode|disables auto mode" "never rebases|does not rebase" "scope plan"
	    pin "Completion disposition: published_blocked" "$shipping"
	    pin "Work branch: {work-branch}" "$shipping"
	    pin "Blocker: {exact delegated blocker}" "$shipping"
	    pin "Publication state: remote branch only" "$shipping"
	    assert_concepts "$shipping" "Hook Bindings" "not success|never success" "persist" "implementation-complete source state" "before returning"
    pin "git rev-parse '\''HEAD^{tree}'\''" "$shared_contract"
    pin "headRefOid" "$shared_contract"
    pin "gh pr checks --json name,state,bucket,link,workflow" "$shared_contract"
    pin "no checks reported" "$shared_contract"
    pin "python3 \"{review-feedback-helper}\" -- \"{pull-request-url}\"" "$shared_contract"
    pin "trackbed:verify:run" "$shared_contract"
    pin "exact frozen sentinel-last \`--requirements {work-requirements}\` block" "$shared_contract"
    pin "JSON-decode the returned \`Requirements JSON\` field" "$shared_contract"

    scope_validation_line=$(grep -nF "Use only the already validated \`{active-plan}\`" "$skill" | cut -d: -f1)
    pr_preflight_line=$(grep -nF "gh pr list --head \"{work-branch}\"" "$skill" | cut -d: -f1)
    early_recovery_line=$(grep -nF "If the branch already has any Pull Request" "$skill" | cut -d: -f1)
    [ "$scope_validation_line" -lt "$pr_preflight_line" ]
    [ "$scope_validation_line" -lt "$early_recovery_line" ]
  '

  [ "$status" -eq 0 ] || {
    echo "$output"
    false
  }

  run python3 \
    "$BATS_TEST_DIRNAME/test_helper/guidance_contracts.py" \
    review-gate-order \
    "$(review_convergence_policy)"
  [ "$status" -eq 0 ] || {
    echo "$output"
    false
  }
}

@test "standalone plan refresh guidance preserves approval and provenance" {
  run python3 \
    "$BATS_TEST_DIRNAME/test_helper/guidance_contracts.py" \
    standalone-refresh-guidance \
    "$BATS_TEST_DIRNAME/../skills/code:plan-to-pr/references/attachment-input.md"
  [ "$status" -eq 0 ] || {
    echo "$output"
    false
  }
}

@test "plan shipping binds every shared contract hook" {
  run bash -c '
    set -e
    cd "'"$BATS_TEST_DIRNAME"'/.."
    parent="skills/code:plan-to-pr/SKILL.md"
    shipping="skills/code:plan-to-pr/references/shipping-contract.md"
    shared_contract="shared/implementation/references/pr-shipping-contract.md"

    pin "\${CLAUDE_PLUGIN_ROOT}/shared/implementation/references/pr-shipping-contract.md" "$parent"
    pin "CI remediation: {entry count from the validated CI remediation JSON | none}" "$parent"
    pin "{pr-shipping-contract}" "$shipping"

    hooks=$(awk "/^## Caller Hooks/{in_table=1; next} /^## /{in_table=0} in_table" "$shared_contract" \
      | grep -oE "^\| \`\{[a-z-]+\}\` \|" | grep -oE "\{[a-z-]+\}")
    [ "$(printf "%s\n" "$hooks" | wc -l | tr -d " ")" -eq 12 ]
    for hook in $hooks; do
      grep -qF -- "- \`$hook\`: " "$shipping" || { echo "unbound hook: $hook"; exit 1; }
    done

    pin -- "- \`{pre-publication-hook}\`: none." "$shipping"
    pin -- "- \`{validation-extra-args}\`: the same \`--scope-plan {validated-scope-plan}\`" "$shipping"
  '

  [ "$status" -eq 0 ] || {
    echo "$output"
    false
  }
}

@test "current and legacy review archives are registered without deleting plan handoff state" {
  run bash -c '
    set -e
    cd "'"$BATS_TEST_DIRNAME"'/.."
    cleanup_paths=$(jq -er ".artifacts[] | select(.cleanup != null) | .path" shared/workflow-artifacts/references/workflow-artifacts.json)

    pin -x ".context/code-plan-to-pr/reviews/REVIEW_OVERVIEW.md" <<<"$cleanup_paths"
    pin -x ".context/code-plan-to-pr/reviews/CONVENTION_REVIEW_OVERVIEW.md" <<<"$cleanup_paths"
    pin -x ".context/code-plan-to-pr/reviews/REFACTOR_OPPORTUNITIES_OVERVIEW.md" <<<"$cleanup_paths"
    pin -x ".context/pr-review-convergence/reviews/OVERENGINEERING_REVIEW_OVERVIEW.md" <<<"$cleanup_paths"
    pin -x ".context/siw-issue-to-pr/reviews/REVIEW_OVERVIEW.md" <<<"$cleanup_paths"
    pin -x ".context/siw-issue-to-pr/reviews/CONVENTION_REVIEW_OVERVIEW.md" <<<"$cleanup_paths"
    pin -x ".context/siw-issue-to-pr/reviews/OVERENGINEERING_REVIEW_OVERVIEW.md" <<<"$cleanup_paths"
    pin -x ".context/siw-issue-to-pr/reviews/REFACTOR_OPPORTUNITIES_OVERVIEW.md" <<<"$cleanup_paths"
    pin -x "AUDIT_IMPLEMENTATION_REPORT.md" <<<"$cleanup_paths"
    pin -x "siw/AUDIT_IMPLEMENTATION_REPORT.md" <<<"$cleanup_paths"
    pin_absent -x ".context/code-plan-to-pr/" <<<"$cleanup_paths"
  '

  [ "$status" -eq 0 ]
}

@test "active routing retires local SIW implementation in favor of Linear transfer" {
  run bash -c '
    set -e
    cd "'"$BATS_TEST_DIRNAME"'/.."
    skill="skills/code:work-from-plan/SKILL.md"
    routing="skills/code:work-from-plan/references/routing.md"
    triage="skills/debug:triage-to-issue/SKILL.md"

	    skill_route=$(sed -n "/If the route is \`siw\`/,/If the route is \`recommend-siw\`/p" "$skill")
	    routing_route=$(sed -n "/^### SIW$/,/^### Recommend SIW$/p" "$routing")
	    skill_contract="then recommend \`/trackbed:siw:transfer-to-linear\`; after migration, implementation belongs to \`trackbed:linear:issue-implement\`"
	    routing_contract="Recommend \`trackbed:siw:transfer-to-linear\`. After transfer the user can invoke \`trackbed:linear:issue-implement\`"

	    assert_concepts "$skill" "Process Overview" "local SIW issue" "stop" "recommend" "transfer-to-Linear"
	    printf "%s\n" "$skill_route" | pin "$skill_contract"
	    printf "%s\n" "$routing_route" | pin "$routing_contract"
	    assert_concepts "$triage" "Integration points" "local SIW ticket" "trackbed:siw:transfer-to-linear" "without re-investigation|no re-investigation"

	    pin_absent "kramme:siw:issue-implement" "$skill"
	    pin_absent "kramme:siw:issue-implement" "$routing"
	    pin_absent "kramme:siw:issue-implement" "$triage"
  '

  [ "$status" -eq 0 ] || {
    echo "$output"
    false
  }
}

@test "bug triage owns its RED-GREEN plan without a standalone TDD skill" {
  run bash -c '
    set -e
    cd "'"$BATS_TEST_DIRNAME"'/.."
    triage="skills/debug:triage-to-issue/SKILL.md"

    test ! -e "skills/kramme:test:tdd/SKILL.md"
    assert_concepts "$triage" "TDD plan" "TDD plan" "investigation evidence" "not** write|never write|do not write" "run tests"
    assert_concepts "$triage" "TDD plan" "one failing test" "minimum change|smallest change" "before the next cycle"
    assert_concepts "$triage" "TDD plan" "RED assertion" "public interface" "reproduction input" "independently derived|derived independently"
    assert_concepts "$triage" "TDD plan" "UNVERIFIED" "first RED step" "reproduction gate" "preserve the marker|keep the marker" "issue body"
    assert_concepts "$triage" "TDD plan" "regression test" "FAIL before the fix" "PASS after"
    pin_absent "kramme:test:tdd" "$triage"
  '

  [ "$status" -eq 0 ] || {
    echo "$output"
    false
  }
}

@test "siw init keeps every authoritative linked source in the transfer gate" {
  run bash -c '
	    set -e
	    cd "'"$BATS_TEST_DIRNAME"'/.."
	    skill="skills/siw:init/SKILL.md"
	    report="skills/siw:init/references/success-report.md"

	    assert_concepts "$skill" "Phase 5: Report Success" "references/success-report.md" "display" "applicable summary section" "then stop|and stop"
	    assert_concepts "$report" "Success Report" "before transfer" "capture every authoritative linked source|capture each authoritative linked source" "no spec tool"
	    pin "Copy Markdown specs into siw/supporting-specs/" "$report"
	    pin "Copy non-Markdown sources under siw/" "$report"
	    assert_concepts "$report" "Success Report" "cannot be captured" "stop" "keep the local SIW source of truth" "authoritative only after|authoritative only once" "disposition"
	  '

  [ "$status" -eq 0 ] || {
    echo "$output"
    false
  }
}

@test "resolve-audit auto-detects current reports but accepts legacy implementation reports explicitly" {
  run bash -c '
    set -e
    cd "'"$BATS_TEST_DIRNAME"'/.."
    skill="skills/siw:resolve-audit/SKILL.md"

    discovery=$(sed -n "/Otherwise, use the first report that exists, in this order:/,/The spec audit report holds both/p" "$skill")
    printf "%s\n" "$discovery" | pin "siw/AUDIT_SPEC_REPORT.md"
    printf "%s\n" "$discovery" | pin_absent "PRODUCT_AUDIT.md" || exit 1
    assert_concepts "$skill" "Locate Report" "SPEC-*" "PROD-*" "both from the one report|both from one report|both from the same report"
    printf "%s\n" "$discovery" | pin_absent "AUDIT_IMPLEMENTATION_REPORT.md" || exit 1
    assert_concepts "$skill" "Locate Report" "explicitly supplied" "legacy implementation-audit report" "remain supported|still supported" "never auto-detected|not auto-detected"
    pin "they are never auto-detected" "$skill"
    pin_absent "Implementation audit (Recommended when available)" "$skill"
  '

  [ "$status" -eq 0 ] || {
    echo "$output"
    false
  }
}

@test "reconcile infers DONE only from a proven merged plan branch" {
  run bash -c '
    set -e
    cd "'"$BATS_TEST_DIRNAME"'/.."
    reconcile="skills/code:breakdown-findings/references/reconcile-workflow.md"
    index_template="skills/code:breakdown-findings/assets/index-template.md"

    assert_concepts "$reconcile" "Update and Verify Planning Artifacts" "plan-to-PR archive" "shared Archive Write Lock" "repeat" "starting-hash" "status check" "before replacing any file"
    pin -x "### Merged Plan Branch Evidence" "$reconcile"
    assert_concepts "$reconcile" "Merged Plan Branch Evidence" "only evidence" "infer \`DONE\`" "never infers or assigns|does not infer or assign" "IN_PROGRESS"
    pin "Synced standalone archive identity contract (keep aligned across archive consumers): the binary manifest contains the ASCII bytes \`standalone-attachment\`, a NUL byte, \`{selected-basename}\`, a NUL byte, \`{plan-source-object-id}\`, and a newline." "$reconcile"
    pin "gh pr list --state merged --base \"\$BASE_BRANCH\"" "$reconcile"
    pin "isCrossRepository: false" "$reconcile"
    pin "merge-base --is-ancestor \"<merge-oid>\" \"\$BASE_REF\"" "$reconcile"
    pin "merge-base --is-ancestor \"<merge-oid>\" \"\$SOURCE_COMMIT\"" "$reconcile"
    assert_concepts "$reconcile" "Merged Plan Branch Evidence" "merge-base --is-ancestor" "SOURCE_COMMIT" "exclude" "do not infer \`DONE\`|never infer \`DONE\`" "Execution Result" "unblock dependents"
    assert_concepts "$reconcile" "Merged Plan Branch Evidence" "only a proof valid|only proof valid" "selected source snapshot" "override" "drift"
    pin "merge-base --is-ancestor \"<planned-at-sha>\" \"<merge-oid>\"" "$reconcile"
    assert_concepts "$reconcile" "Merged Plan Branch Evidence" "exactly one merged Pull Request|a single merged Pull Request" "match" "plan"
    assert_concepts "$reconcile" "Merged Plan Branch Evidence" "GIT_EVIDENCE_AVAILABLE=true" "Merged plan branch evidence: unavailable" "change no status|no status change|do not change any status" "never evidence of absence|not evidence of absence"
    pin "never evidence of absence" "$reconcile"
    assert_concepts "$reconcile" "Merged Plan Branch Evidence" "IN_PROGRESS" "\`DONE\` only after confirmation|\`DONE\` only after the user confirms|\`DONE\` only when the user confirms"
    assert_concepts "$reconcile" "Apply the Confirmation Gate" "merged-branch candidate" "IN_PROGRESS" "always require confirmation|never apply without confirmation"
    pin "\`Landed commit\` (the merge commit OID)" "$reconcile"
    assert_concepts "$reconcile" "Update and Verify Planning Artifacts" "append" "Execution Result" "never add or rewrite|do not add or rewrite" "already \`DONE\`"
    assert_concepts "$reconcile" "Reconstruct and Classify the Plan Graph" "DONE" "do not infer|never infer" "solely because|only because|just because" "source files changed"

    assert_concepts "$index_template" "Status Lifecycle" "must not mark a plan \`DONE\` unless|never marks a plan \`DONE\` unless" "merged plan branch" "trackbed:code:plan-to-pr" "landed commit"
    assert_concepts "$index_template" "Status Lifecycle" "IN_PROGRESS" "never infer|do not infer" "source changes alone|only source changes" "executor"
  '

  [ "$status" -eq 0 ] || {
    echo "$output"
    false
  }
}

@test "reconcile reads the review reply plan from .context in a Conductor workspace" {
  load 'test_helper/common'
  assert_required_text "$BATS_TEST_DIRNAME/../skills/code:breakdown-findings/references/reconcile-workflow.md" \
    '`GITHUB_REVIEW_REPLY_PLAN.md` (at the root or under `.context/`)'
}

@test "reconcile proposes retiring a plan that other work already fixed, only with confirmation" {
  run bash -c '
    set -e
    cd "'"$BATS_TEST_DIRNAME"'/.."
    skill="skills/code:breakdown-findings/SKILL.md"
    reconcile="skills/code:breakdown-findings/references/reconcile-workflow.md"
    index_template="skills/code:breakdown-findings/assets/index-template.md"
    sources="skills/code:breakdown-findings/references/sources.yaml"

    # The check runs before drift classification, so a fixed plan is never refreshed and left open.
    pin -x "### Resolved Outside the Plan" "$reconcile"
    assert_concepts "$reconcile" "Reconstruct and Classify the Plan Graph" "before classifying" "DRIFTED" "STALE" "Resolved Outside the Plan"
    assert_concepts "$reconcile" "Reconstruct and Classify the Plan Graph" "SUPERSEDED" "user confirms|confirmed by the user" "Resolved Outside the Plan"
    assert_concepts "$reconcile" "Resolved Outside the Plan" "no merged Pull Request" "conflicted" "never be proposed as \`SUPERSEDED\`|not be proposed as \`SUPERSEDED\`" "Resolved outside plan: unavailable (merged plan branch evidence unavailable)" "skip \`IN_PROGRESS\` plans|never check \`IN_PROGRESS\` plans" "branch split of"

    # A merged branch of the plan itself is never mistaken for a fix from other work.

    # Only a confirmed, committed fix at every cited location counts.
    assert_concepts "$reconcile" "Resolved Outside the Plan" "resolved only when|resolved only if" "every location" "Intended End State" "only moved" "partial fix" "uncommitted" "not resolved|unresolved"
    pin "log --oneline <planned-at-sha>..HEAD -- <in-scope paths>" "$reconcile"

    # The proposal is never auto-applied and never refreshes the plan; dependents are re-checked.
    pin "Never propose a current-state refresh for it." "$reconcile"
    assert_concepts "$reconcile" "Resolved Outside the Plan" "SUPERSEDED" "requires confirmation|needs confirmation" "even with \`--auto\`"
    assert_concepts "$reconcile" "Apply the Confirmation Gate" "always require confirmation|never apply without confirmation" "every move to \`SUPERSEDED\`|any move to \`SUPERSEDED\`|each move to \`SUPERSEDED\`" "Resolved Outside the Plan"
    pin "RESOLVED OUTSIDE PLAN: W02B" "$reconcile"
    assert_concepts "$reconcile" "Resolved Outside the Plan" "dependents" "Prerequisite Readiness Evidence" "readiness decision passes" "removing the blocker|remove the blocker" "otherwise" "BLOCKED"
    assert_concepts "$index_template" "Status Lifecycle" "proposes \`SUPERSEDED\`" "other work already fixed" "only after confirmation|only when the user confirms|only after the user confirms"

    pin "id: shadcn-improve-closing-the-loop" "$sources"
  '

  [ "$status" -eq 0 ] || {
    echo "$output"
    false
  }
}

@test "reconcile requires an explicit reopen for terminal plans in auto mode" {
  local breakdown="$BATS_TEST_DIRNAME/../skills/code:breakdown-findings"
  local reopen_rule='A plan leaves `DONE` or `SUPERSEDED` only when the user explicitly confirms reopening it, even with `--auto`.'

  assert_concepts "$breakdown/SKILL.md" "Reconcile Existing Plan Set" "always require confirmation|never apply without confirmation" "reopening a terminal plan"
  assert_required_text "$breakdown/assets/index-template.md" "$reopen_rule"
  assert_required_text "$breakdown/references/reconcile-workflow.md" "$reopen_rule"
  assert_concepts "$breakdown/references/reconcile-workflow.md" "Apply the Confirmation Gate" "terminal reopening rule" "even with \`--auto\`|also with \`--auto\`"
  assert_concepts "$breakdown/references/reconcile-workflow.md" "Update and Verify Planning Artifacts" "Archive Write Lock" "repeat" "starting-hash" "status check" "before replacing any file"
}

@test "archive write guidance rechecks siblings and makes an interrupted reopen distinct from completion" {
  local trackbed="$BATS_TEST_DIRNAME/.."
  local lock="$trackbed/shared/implementation/references/archive-validation.md"
  local reconcile="$trackbed/skills/code:breakdown-findings/references/reconcile-workflow.md"

  assert_concepts "$lock" "Archive Write Lock" "before the first replacement" "claim" "rollback" "completion" "archive scope validator" "under the lock|while holding the lock"
  assert_concepts "$lock" "Archive Write Lock" "index-only" "MISSING" "absent when validated" "still absent"
  assert_concepts "$lock" "Archive Write Lock" "read-back fails" "successful rename" "replacement was installed" "revalidate" "before retrying"
  assert_concepts "$reconcile" "Reopen an Archived Plan" "archived \`DONE\` plan" "follow-up plan" "preserve the completed plan|keep the completed plan" "index row" "execution record"
  assert_concepts "$reconcile" "Reopen an Archived Plan" "plan-set ID" "branch" "differ from the previous" "execution"
  assert_concepts "$reconcile" "Reopen an Archived Plan" "SUPERSEDED" "three replacements" "Archive Write Lock" "index row terminal" "next install the reopened plan|then install the reopened plan" "last install the index sibling|finally install the index sibling"
  assert_concepts "$reconcile" "Reopen an Archived Plan" "matching the current filename" "content hash" "explicit user confirmation" "even with \`--auto\`" "does not grant permission|grants no permission|never grants permission" "replacing only the index|replace only the index"
}

@test "breakdown plans pin current behavior before restructuring untested code" {
  run bash -c '
    set -e
    cd "'"$BATS_TEST_DIRNAME"'/.."
    requirements="skills/code:breakdown-findings/references/plan-content-requirements.md"
    rubric="skills/code:breakdown-findings/references/plan-quality-rubric.md"

    assert_concepts "$requirements" "Plan content requirements" "no existing test exercises" "first implementation step" "pin its current behavior" "before any code moves" "without changing what they assert|never changing what they assert" "cannot be tested" "manual check"
    assert_concepts "$rubric" "Validation quality" "no existing test exercises" "starts with a step|begins with a step" "pinning the current behavior" "verification gap" "manual check"
  '

  [ "$status" -eq 0 ] || {
    echo "$output"
    false
  }
}

@test "plan-to-PR invokes its guarded work-from-plan child with only the archived plan" {
  run bash -c '
    set -e
    cd "'"$BATS_TEST_DIRNAME"'/.."
    parent="skills/code:plan-to-pr/SKILL.md"
    child="skills/code:work-from-plan/SKILL.md"
    adr="docs/decisions/2026-08-29-model-invocable-orchestration-children.md"

    pin "disable-model-invocation: false" "$child"
    pin "delegated by trackbed:code:plan-to-pr" "$child"
    pin "### Model Invocation Contract" "$child"
    assert_concepts "$child" "Model Invocation Contract" "only as the|only when" "trackbed:code:plan-to-pr" "validated, archived, and claimed" "only argument"
    assert_concepts "$child" "Model Invocation Contract" "no other parent" "authorize" "routing only" "scope" "direct"
    pin "without invoking \`trackbed:linear:issue-implement\`" "$child"
    assert_concepts "$child" "Route The Plan" "plan-to-pr" "any route other than|every route except|only the" "direct" "ends this run|stop" "blocker"
    pin "Then invoke \`trackbed:code:work-from-plan\` with exactly \`{active-plan}\` as its only argument" "$parent"
    pin "route \`direct\`" "$parent"
    pin "### Hand-off repair exceptions" "$adr"
    assert_concepts "$adr" "Hand-off repair exceptions" "trackbed:code:work-from-plan" "model-invocable only as" "trackbed:code:plan-to-pr"
  '

  [ "$status" -eq 0 ] || {
    echo "$output"
    false
  }
}

@test "work-from-plan follows the generated plan contract without prompting under delegation" {
  run bash -c '
    set -e
    cd "'"$BATS_TEST_DIRNAME"'/.."
    skill="skills/code:work-from-plan/SKILL.md"
    direct="skills/code:work-from-plan/references/direct-execution.md"
    routing="skills/code:work-from-plan/references/routing.md"
    parent="skills/code:plan-to-pr/SKILL.md"

    # Planned files: only files the plan expects to exist can be missing.
    assert_concepts "$skill" "Extract Plan Facts" "for creation|says it creates" "need not exist yet|does not have to exist yet" "only a file the plan expects"
    assert_concepts "$direct" "Direct Work Stop Conditions" "expects to already exist" "says it creates|marks for creation" "not missing|never missing"
    assert_concepts "$routing" "Blocked" "for creation|says it creates" "not unavailable|never unavailable"
    pin_absent "Affected files are missing or generated" "$direct"
    pin_absent "A required file, issue, or external system is unavailable." "$routing"

    # Open questions with a default proceed and become closeout assumptions.
    assert_concepts "$skill" "Extract Plan Facts" "marks as blocking" "MISSING REQUIREMENT" "even when it lists a default|even with a default" "does not block|never blocks" "proceed with the default" "ASSUMPTIONS" "standard framing" "does not mark|never marks"
    assert_concepts "$routing" "Recommend SIW" "stated default" "no blocking mark|without a blocking mark" "not an open decision|never an open decision" "proceed with the default"
    assert_concepts "$routing" "^Blocked" "open question" "no default|without a default" "blocking implementation"

    # Plan STOP conditions reach the intake summary and the stop list; continue-mode prior work is not drift.
    assert_concepts "$skill" "Extract Plan Facts" "STOP conditions:" "every condition|all conditions" "STOP Conditions section"
    assert_concepts "$direct" "Direct Work Stop Conditions" "STOP condition" "from the plan" "occurs|is met"
    assert_concepts "$skill" "Extract Plan Facts" "each one stops the run|each stops the run" "continue mode" "trackbed:code:plan-to-pr" "prior in-scope work" "not drift|never drift"

    # Delegated runs return a blocker and question instead of prompting.
    assert_concepts "$skill" "Model Invocation Contract" "hand every user decision back|return every user decision" "parent" "instead of asking|rather than asking|never asking" "standalone runs may|standalone runs can" "decision request"
    pin "return \`BLOCKED: <blocker>\` with \`QUESTION: <the one question the user would need to answer>\`." "$skill"
    assert_concepts "$skill" "Route The Plan" "route decision as the blocker" "minimum \`QUESTION\`|one \`QUESTION\`" "blocked"
    assert_concepts "$direct" "Missing Requirement Rules" "trackbed:code:plan-to-pr" "return that question|return the question" "instead of asking|rather than asking|without asking"
    assert_concepts "$routing" "^Blocked" "trackbed:code:plan-to-pr" "return that question|return the question" "instead of asking|rather than asking|without asking"

    # Closeout reports every completion criterion with status and evidence.
    closeout=$(sed -n "/^## Step 6: Closeout$/,\$p" "$skill")
    printf "%s\n" "$closeout" | pin -x "COMPLETION CRITERIA:"
    printf "%s\n" "$closeout" | pin -- "- <criterion as the plan states it>: MET|UNMET|UNVERIFIED - <evidence>"
    printf "%s\n" "$closeout" | pin -x "ASSUMPTIONS:"
    assert_concepts "$skill" "Step 6: Closeout" "every completion criterion|each completion criterion" "order" "\`MET\` only with evidence|\`MET\` only when evidence" "UNMET" "UNVERIFIED"

    # Plan-local IDs stay out of written files; commit subjects are unaffected.
    assert_concepts "$skill" "Execute Direct Work" "plan-local IDs" "W01A" "SRC-03" "out of every file|out of any file" "comment"
    pin "Commit subjects are unaffected." "$skill"

    # plan-to-pr consumes the per-criterion closeout, questions, and assumptions.
    assert_concepts "$parent" "Implement the Plan" "closeout" "every completion criterion" "\`MET\` with evidence" "every plan-specific verification check"
    pin "An \`UNMET\` or \`UNVERIFIED\` criterion is a blocker." "$parent"
    assert_concepts "$parent" "Implement the Plan" "BLOCKED" "QUESTION" "stop" "verbatim" "decision request" "ASSUMPTIONS" "Step 7 report"
    pin "Assumptions: {defaulted open questions from the implementation closeout | none | not recorded (completion resume)}" "$parent"
  '

  [ "$status" -eq 0 ] || {
    echo "$output"
    false
  }
}

@test "breakdown findings delegates drafting in bounded batches" {
  run bash -c '
		set -e
		cd "'"$BATS_TEST_DIRNAME"'/.."
		skill="skills/code:breakdown-findings/SKILL.md"
		generation="skills/code:breakdown-findings/references/generation-workflow.md"
		checks="skills/code:breakdown-findings/references/generation-checks.md"
		cleanup_paths=$(jq -er ".artifacts[] | select(.cleanup != null) | .path" shared/workflow-artifacts/references/workflow-artifacts.json)

		pin -x "## Delegated Drafting" "$generation"
		assert_concepts "$generation" "Phase 3: Draft Plans" "each confirmed theme|every confirmed theme" "inside each drafter" "Delegated Drafting"
		pin "more than four plans" "$generation"
		pin "Phase 1.5 runs once per invocation." "$generation"
		pin "landing marker" "$generation"
		pin "three to six plans" "$generation"
		assert_concepts "$generation" "Delegated Drafting" "three to six plans" "at most six drafters|no more than six drafters" "never one drafter per plan|not one drafter per plan"
		pin "Non-Review Subagent Roles" "$generation"
		pin "Breakdown accepts no \`--subagent-model\` flag." "$generation"
		assert_concepts "$generation" "Delegated Drafting" "read-only" "never write a root|do not write a root" "PR_PLAN_*.md" "every user question|all user questions" "through the orchestrator"
		pin "git check-ignore -q -- .context/breakdown-findings/" "$generation"
		pin ".context/breakdown-findings/<run-key>/" "$generation"
		pin "live-state fingerprint" "$generation"
		pin "draft content hash" "$generation"
		pin "Redraft only failing plans" "$generation"
		assert_concepts "$generation" "Delegated Drafting" "redraft only failing|only redraft failing" "after two redraft rounds|after two rounds" "stop" "blocker"
		assert_concepts "$generation" "Delegated Drafting" "more than one matches|several match" "stop and present|stop and show" "only when its state is \`passed\`|only if its state is \`passed\`" "draft content hash" "live-state fingerprint" "different run key never reuses|never reuse drafts from a different run key"
		[ "$(grep -cF "After drafting every plan" "$generation")" -eq 1 ]
		plan_write=$(grep -nF "After the complete draft set passes, write every finalized plan" "$generation" | cut -d: -f1)
		delegated=$(grep -nFx "## Delegated Drafting" "$generation" | cut -d: -f1)
		phase_four=$(grep -nF "## Phase 4: Generate Index and Rejection Record" "$generation" | cut -d: -f1)
		[ "$plan_write" -lt "$delegated" ]
		[ "$delegated" -lt "$phase_four" ]

		assert_concepts "$skill" "Hard Safety Rules" "planning mode" "read-only" "do not edit source code|never edit source code" "scratch draft" "Git-ignored" ".context/breakdown-findings/"
		pin "\${CLAUDE_PLUGIN_ROOT}/shared/pr-review/references/model-selection.md" "$skill"
		pin "Non-Review Subagent Roles" "$skill"

		assert_concepts "$checks" "Before Phase 5" "drafting was delegated" "passed the orchestrator" "rubric review" "no drafter wrote a root|drafters never wrote a root" "reused passed draft" "live-state fingerprint"

		pin -x ".context/breakdown-findings/" <<<"$cleanup_paths"
	'

  [ "$status" -eq 0 ] || {
    echo "$output"
    false
  }
}

@test "breakdown findings discovers sibling worktree reports and prints a launch sheet" {
  run bash -c '
		set -e
		cd "'"$BATS_TEST_DIRNAME"'/.."
		dir="skills/code:breakdown-findings"
		skill="$dir/SKILL.md"
		autodetect="shared/findings/references/findings-intake.md"
		intake="$dir/references/source-intake.md"
		templates="$dir/references/summary-templates.md"
		checks="$dir/references/generation-checks.md"

		pin -x "## Sibling worktree reports" "$autodetect"
		pin "git worktree list --porcelain" "$autodetect"
		pin "\`prunable\` records" "$autodetect"
		assert_concepts "$autodetect" "Sibling worktree reports" "only regular files" "no symlink|without a symlink" "read nothing else|do not read anything else"
		pin "**Scanned commit**" "$autodetect"
		pin "git merge-base --is-ancestor" "$autodetect"
		pin "full lowercase hexadecimal commit ID" "$autodetect"
		pin "git rev-parse --verify --quiet --end-of-options" "$autodetect"
		pin "git merge-base --is-ancestor -- <scanned> HEAD" "$autodetect"
		pin "SOURCES: sibling worktree reports" "$autodetect"
		assert_concepts "$autodetect" "Sibling worktree reports" "SOURCES: sibling worktree reports" "ask which to include|ask which" "AUTO_MODE=true\` does not bypass|AUTO_MODE=true\` never bypasses" "confirmation" "without preselecting|never preselect|do not preselect"
		pin "List \`not in HEAD\` candidates without preselecting them." "$autodetect"
		! grep -qE "^[[:space:]]*[0-9]+\.[[:space:]]+\`" <(sed -n "/^## Sibling worktree reports/,\$p" "$autodetect") || false

		assert_concepts "$autodetect" "Resolve the source set" "sibling worktree report" "discovery" "only the reports the user selects|only reports the user selects"
		pin "Explicit source paths are already user-selected" "$autodetect"
		assert_concepts "$autodetect" "Check compatibility" "sibling worktree report" "confirmed combination only because|confirmed combination only when" "user selected it" "stop rule"
		pin "**Sibling worktree reports** discovery drive no-argument auto-detection" "$intake"
		pin "explicit \`none (not a git repository)\` sentinel" "$autodetect"

		[ "$(grep -cF "LAUNCH SHEET:" "$templates")" -ge 2 ]
		pin "/trackbed:code:plan-to-pr PR_PLAN_{EXECUTION_LABEL}_{SLUG}.md --ship" "$templates"
		assert_concepts "$templates" "Launch sheet rules" "every generated plan|each generated plan" "exactly once"
		pin "implement in its own worktree per the plan'"'"'s Implementation Setup" "$templates"
		pin "/trackbed:code:breakdown-findings --reconcile PR_PLAN_{EXECUTION_LABEL}_{SLUG}.md [--worktree <path> | --source <ref>]" "$templates"
		pin_absent "Recommended first PR" "$templates"

		pin "The template'"'"'s \`LAUNCH SHEET:\` block is mandatory" "$skill"
		assert_concepts "$skill" "Output Markers" "LAUNCH SHEET:" "per-wave|by wave" "final summary"

		assert_concepts "$checks" "Before Phase 5" "sibling worktree report" "was shown" "scanned commit" "user selected it" "explicitly supplied" "already user-selected" "does not require|needs no|never requires"
		assert_concepts "$checks" "Before Phase 5" "LAUNCH SHEET:" "every generated plan" "exactly once" "Start now" "--ship" "Waiting" "blocker label"
	'

  [ "$status" -eq 0 ] || {
    echo "$output"
    false
  }
}

@test "breakdown skills share one findings intake reference" {
  run bash -c '
		set -e
		cd "'"$BATS_TEST_DIRNAME"'/.."
		shared="shared/findings/references/findings-intake.md"
		shared_path="\${CLAUDE_PLUGIN_ROOT}/$shared"
		code="skills/code:breakdown-findings"
		linear="skills/linear:breakdown-findings"

		test -f "$shared"
		test ! -e "$code/references/auto-detect-sources.md"
		for skill in "$code" "$linear"; do
			pin "$shared_path" "$skill/SKILL.md"
		done
		pin "$shared_path" "$code/references/source-intake.md"
		pin "$shared_path" "$code/references/clustering.md"
		pin "$shared_path" "$linear/references/source-intake.md"
		pin "$shared_path" "$linear/references/clustering-and-recon.md"

		for heading in "Auto-detect candidates" "Sibling worktree reports" "Resolve the source set" \
			"Check compatibility" "Normalize findings" "Size themes" "Assign execution labels"; do
			pin -x "## $heading" "$shared"
		done
		[ "$(grep -c "^## " "$shared")" -eq 7 ]

		candidates=$(sed -n "/^## Auto-detect candidates/,/^## /p" "$shared" | grep -E "^[0-9]+\. \`")
		[ -n "$candidates" ]
		printf "%s\n" "$candidates" | pin_absent "AUDIT_SPEC_REPORT.md"
		pin "SIW audit decisions route through \`trackbed:siw:resolve-audit\`" "$shared"
		assert_concepts "$shared" "Auto-detect candidates" "not auto-detected|never auto-detected" "explicitly passed|passed explicitly" "still accepted" "[Contested]"
		pin_absent "trackbed:siw:spec-audit" "$shared"

		pin "effort (\`S\`, \`M\`, or \`L\`)" "$shared"
		pin "| **XL** | **9+ files - split into a series** |" "$shared"
		pin "Dependencies always override value ordering." "$shared"
		for file in "$code/references/source-intake.md" "$code/references/clustering.md" \
			"$linear/references/source-intake.md" "$linear/references/clustering-and-recon.md"; do
			pin_absent "effort (\`" "$file"
			pin_absent -E "^[[:space:]]*\|[[:space:]]*(XS|\*\*XL\*\*|XL)[[:space:]]*\|" "$file"
			pin_absent "REVIEW_OVERVIEW.md" "$file"
			pin_absent "Mixed source arguments are ambiguous:" "$file"
		done
	'

  [ "$status" -eq 0 ] || {
    echo "$output"
    false
  }
}

@test "breakdown findings plans branch splits with --split" {
  run bash -c '
		set -e
		cd "'"$BATS_TEST_DIRNAME"'/.."
		dir="skills/code:breakdown-findings"
		skill="$dir/SKILL.md"
		split="$dir/references/split-mode.md"

		test -f "$split"
		test -f "$dir/references/split-strategies.md"
		pin "argument-hint: \"[--auto] [--resume|--reconcile|--split]" "$skill"
		pin "For leading \`--split\`, set \`SPLIT_MODE=true\`" "$skill"
		assert_concepts "$skill" "Parse Mode" "SPLIT_MODE=true" "accept only|only accept" "--base <ref>" "reject \`--split\`|refuse \`--split\`" "--reconcile" "any source token"
		assert_concepts "$skill" "Parse Mode" "leading \`--base\`" "requires \`--reconcile\` or \`--split\`|needs \`--reconcile\` or \`--split\`" "usage message"
		assert_concepts "$skill" "^Workflow" "SPLIT_MODE=true" "references/source-intake.md" "Phase 0 only|only Phase 0" "references/split-mode.md" "in place of Phase 1|instead of Phase 1"
		pin "records a branch-split source" "$skill"
		pin "The oversized-theme confirmation below still applies." "$skill"

		pin "\${CLAUDE_PLUGIN_ROOT}/scripts/lib/review-scope.sh" "$split"
		pin '\''collect_review_scope "${COLLECT_ARGS[@]}" || exit 1'\'' "$split" || exit 1
		pin -- "--tolerate-fetch-failure" "$split"
		pin "Nothing to split." "$split"
		pin "references/split-strategies.md" "$split"
		assert_concepts "$split" "Build the Pre-clustered Handoff" "KEEP AS ONE" "write nothing|do not write anything" "stop"
		pin "Proceed to generate plans for these N slices? (yes / adjust)" "$split"
		pin "AUTO: proceeding to generate plans for these N slices" "$split"
		pin "PRE-CLUSTERED HANDOFF — themes are fixed; do not re-cluster." "$split"
		pin "**Reference branch (source of the changes):**" "$split"
		pin "**One worktree per plan:**" "$split"
		pin "**Implementation branch:**" "$split"
		pin "**Stack strategy exception:**" "$split"
		pin "**Example setup**" "$split"
		pin "Synced Conductor workspace boundary contract (keep aligned across git-mutating workflow skills):" "$split"
		assert_concepts "$split" "Build the Pre-clustered Handoff" "reconcile each slice|reconcile every slice" "its own evidence" "trackbed:code:breakdown-findings --reconcile" "omit the plan path only when|leave out the plan path only when" "complete indexed plan set"
		pin_absent "workflow-artifacts" "$split"

		test ! -e "skills/kramme:pr:plan-split"
		pin_absent -r "kramme:pr:plan-split" skills
	'

  [ "$status" -eq 0 ] || {
    echo "$output"
    false
  }
}

@test "breakdown findings keeps multi-PR plan sets merge-safe" {
  run bash -c '
		set -e
		cd "'"$BATS_TEST_DIRNAME"'/.."
		dir="skills/code:breakdown-findings"
		split="$dir/references/split-mode.md"
		clustering="$dir/references/clustering.md"
		rubric="$dir/references/plan-quality-rubric.md"
		sources="$dir/references/sources.yaml"

		assert_concepts "$split" "Detect Coupling" "before the control" "hard dependency" "merges first|merge first" "capability disabled" "limited to callers" "slice depends on this slice" "carries the file" "left out of the split" "restriction stays|keep the restriction"
		assert_concepts "$split" "Detect Coupling" "new shared artifact" "exactly one slice introduces|only one slice introduces" "every other slice" "depends on that slice"

		assert_concepts "$clustering" "^Rules" "control theme blocks the capability theme" "one theme" "instead of creating a dependency cycle|rather than create a dependency cycle|to avoid a dependency cycle" "capability disabled" "then blocks the control theme" "lifts the restriction"
		assert_concepts "$clustering" "^Rules" "deferred control" "PR_PLAN_REJECTIONS.md" "keeps the surface restricted" "MISSING REQUIREMENT:" "STOP condition that blocks" "never let a plan widen|do not let a plan widen"
		assert_concepts "$clustering" "^Rules" "new shared artifact" "exactly one theme|only one theme" "every other theme" "blocked by the introducer"
		assert_concepts "$clustering" "^Process" "every dependency that rules 6 and 8 require|all dependencies that rules 6 and 8 require" "even when the themes share no files|even without shared files" "pre-clustered handoff" "stop for a corrected handoff" "instead of reordering|never reorder|do not reorder"
		pin -E "^6\. \*\*Controls land with or before the capabilities they limit\*\*" "$clustering"
		pin -E "^8\. \*\*Single introducer for each new shared artifact\*\*" "$clustering"

		pin "### Plan-set merge safety" "$rubric"
		assert_concepts "$rubric" "Plan-set merge safety" "complete draft set" "not one plan at a time|never one plan at a time" "adds or reverses a dependency" "references/scope-closure.md" "corrected handoff"
		assert_concepts "$rubric" "Plan-set merge safety" "every merge order|any merge order" "same-wave" "no capability" "before its limiting control" "blocks the capability" "disabled" "then blocks the control" "lifts the restriction"
		assert_concepts "$rubric" "Plan-set merge safety" "deferred control" "PR_PLAN_REJECTIONS.md" "restricted" "MISSING REQUIREMENT:" "STOP condition" "blocks widening access"
		assert_concepts "$rubric" "Plan-set merge safety" "new shared artifact" "exactly one plan|only one plan" "every other plan" "introducer as a blocker|blocked by the introducer"
		assert_concepts "$rubric" "Stop Conditions" "stop and revise" "before writing final artifacts|before writing any final artifact" "any draft" "draft set as a whole|whole draft set"
		assert_concepts "$rubric" "Stop Conditions" "merge order" "before its limiting control" "PR_PLAN_REJECTIONS.md"
		assert_concepts "$rubric" "Stop Conditions" "new shared artifact" "no plan or more than one plan|zero or several plans" "without depending on its introducer"

		awk "/id: compound-ce-plan-structure/{f=1} f&&/usage:/{print; exit}" "$sources" | pin "usage: inspiration"
		pin "upstream_path: \"skills/ce-plan/references/structure.md\"" "$sources"
	'

  [ "$status" -eq 0 ] || {
    echo "$output"
    false
  }
}
