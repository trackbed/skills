#!/usr/bin/env bats

load 'test_helper/common'

write_metadata_gh_stub() {
  write_file "$1" << 'PY'
#!/usr/bin/env python3
import json
import os
from pathlib import Path
import sys

args = sys.argv[1:]
with Path(os.environ["GH_CALL_LOG"]).open("a") as log:
    log.write(json.dumps(args) + "\n")
assert os.environ.get("GH_PROMPT_DISABLED") == "1"
failure = os.environ.get("TEST_FAILURE", "")
if args[:2] == ["pr", "view"]:
    assert args[2:4] == ["42", "--json"]
    assert args[4:] in [
        ["number,url,title,body"],
        ["number,url,title,body,baseRefName,headRefName,baseRefOid,headRefOid,state"],
    ]
    if failure == "backup":
        sys.exit(1)
    print(os.environ["PR_JSON_DRIFT" if failure == "snapshot" else "PR_JSON_BASE"])
elif args[:1] == ["api"]:
    body_field = args[args.index("-F") + 1]
    assert body_field.startswith("body=@")
    body = Path(body_field[len("body=@"):]).read_text()
    with Path(os.environ["EDIT_LOG"]).open("a") as log:
        log.write(json.dumps({"argv": args, "body": body}) + "\n")
    if failure == "update":
        sys.exit("simulated PATCH failure")
else:
    sys.exit("unexpected gh invocation: " + repr(args))
PY
  chmod +x "$1"
}

assert_metadata_patch() {
  python3 - "$1" "$2" "$3" "${4-example.test}" << 'PY'
import json
from pathlib import Path
import sys

requests = [json.loads(line) for line in Path(sys.argv[1]).read_text().splitlines()]
assert len(requests) == 1, requests
assert requests[0]["argv"] == [
    "api", "--method", "PATCH", "repos/{owner}/{repo}/pulls/42",
    "--hostname", sys.argv[4],
    "-f", "title=fix: update description", "-F", "body=@" + sys.argv[2], "--silent",
], requests[0]
assert requests[0]["body"] == Path(sys.argv[3]).read_text(), requests[0]
PY
}

@test "generate-description prose guidance is covered by contracts" {
  cd "$BATS_TEST_DIRNAME/.."
  skill="skills/pr:generate-description"
  direct="$skill/references/direct-update.md"
  checklist="$skill/references/verification-checklist.md"

  test -f "$skill/SKILL.md"
  test -f "$skill/references/context-gathering.md"
  test -f "$skill/references/best-practices.md"
  test -f "$skill/assets/section-templates.md"
  test -f "$skill/references/verification-checklist.md"
  test -f "$skill/references/anti-patterns.md"
  test ! -e "$skill/references/red-flags.md"
  test -f "$skill/references/direct-update.md"

  assert_absent_text "$skill/references/context-gathering.md" "find . .github docs -maxdepth 2"
  assert_required_text "$skill/references/sources.yaml" "github-pr-template-docs"
  assert_concepts "$skill/SKILL.md" "Phase 3: Description Generation" "no Linear ID" "only non-blocking" "every other" "blocking" "future marker types"
  assert_required_text "$skill/SKILL.md" "Treat every other \`MISSING REQUIREMENT:\` marker"
  assert_required_text "$skill/SKILL.md" "almost ELI10"
  assert_concepts "$skill/assets/section-templates.md" "^Summary" "ten-year-old" "does not know the codebase" "outcome"
  assert_required_text "$skill/references/context-gathering.md" "env GH_PROMPT_DISABLED=1 gh repo view"
  assert_required_text "$skill/references/context-gathering.md" "GIT_TERMINAL_PROMPT=0 GCM_INTERACTIVE=Never"
  assert_required_text "$skill/references/context-gathering.md" "NONINTERACTIVE_GIT_SSH_COMMAND=\"\$(noninteractive_git_ssh_command)\" || exit 1"
  assert_required_text "$skill/references/context-gathering.md" "GIT_SSH_COMMAND=\"\$NONINTERACTIVE_GIT_SSH_COMMAND\""
  assert_concepts "$skill/references/context-gathering.md" "GitHub PR Template Analysis" "bounded timeout" "credential" "without asking|never ask" "terminal input"
  assert_required_text "$skill/SKILL.md" "[--base-commit <oid>]"
  assert_required_text "$skill/SKILL.md" "BASE_COMMIT_OVERRIDE=<oid>"
  assert_required_text "$skill/references/base-branch-resolution.md" 'resolve_base "${BASE_BRANCH_OVERRIDE:-}" "${BASE_COMMIT_OVERRIDE:-}"'
  assert_absent_text "$skill/references/context-gathering.md" "DEFAULT_TEMPLATE_REF=\"\$BASE_REF\""
  assert_absent_text "$skill/assets/section-templates.md" "### Automated verification"
  assert_absent_text "$skill/assets/section-templates.md" "add PR-specific signal beyond CI"
  while IFS= read -r -d '' file; do
    assert_absent_text "$file" "red-flags.md"
  done < <(find "$skill" -type f -print0)
  assert_absent_text "$skill/SKILL.md" "Regeneration Triggers"
  assert_concepts "$skill/SKILL.md" "Readability Pass and Verification" "references/verification-checklist.md" "regenerate when" "Regenerate" "fails" "fix other failures in place|fix any other failure in place"
  assert_text_count "$checklist" "- [ ] **Regenerate:**" 5
  assert_absent_text "$skill/SKILL.md" "use proper heading hierarchy"
  assert_absent_text "$skill/SKILL.md" "using tables for structured data"
  assert_required_text "$direct" "gh pr view \"\$PR_NUMBER\" --json number,url,title,body > \"\$PR_BACKUP\""
  assert_required_text "$direct" "Generated PR payload files are missing or indirect"
  assert_required_text "$checklist" "mandatory title/body JSON backup"
  assert_concepts "$checklist" "Output routing" "DIRECT_UPDATE=true" "no blocking missing requirements" "same shell invocation" "validation" "cleanup"
  assert_required_text "$checklist" "self-contained local-exclude and symlink-rejection procedure"
  assert_absent_text "$checklist" "repo-root anchored backup, local git exclude update"
  assert_required_text "$skill/SKILL.md" "SAVE_NAMESPACE=\"\$REPO_ROOT/.trackbed\""
  assert_required_text "$skill/SKILL.md" "Could not update Git's local exclude file; the description was not saved."
  assert_absent_text "$skill/SKILL.md" "same idempotent check as step 1"
  assert_absent_text "$direct" "\$REPO_ROOT/.trackbed/pr-description"

  assert_required_contracts_registered \
    pr-generate-description-main-guidance \
    pr-generate-description-template-discovery \
    pr-generate-description-template-and-test-plan-rules \
    pr-generate-description-section-template-rules \
    pr-generate-description-output-cleanliness \
    pr-generate-description-antipattern-examples \
    pr-generate-description-cold-read-gate \
    pr-generate-description-direct-update-safety \
    pr-generate-description-save-and-checklist-contract \
    pr-generate-description-direct-update-checklist

}

@test "check mode is read-only for model callers and gates updates behind direct confirmation" {
  cd "$BATS_TEST_DIRNAME/.."
  skill="skills/pr:generate-description/SKILL.md"
  check="skills/pr:generate-description/references/check-mode.md"
  update="skills/pr:generate-description/references/direct-update.md"

  test -f "$check"
  test ! -e "skills/kramme:pr:verify-description"
  assert_required_text "$skill" "disable-model-invocation: false"
  assert_required_text "$skill" "argument-hint: \"[--manual] [--no-update] [--check [--strict]] [--no-capture] [--base <ref>] [--base-commit <oid>] [--linear-issue <ISSUE-ID>] [--evidence-manifest <path>] [--independent-review-line <line>]\""
  assert_required_text "$skill" "Check mode accepts only \`--base <ref>\`, \`--strict\`, and \`--no-update\`."
  assert_concepts "$skill" "Parse Arguments" "reject \`--check\` combined" "--manual" "--base-commit" "--linear-issue" "--evidence-manifest" "reject \`--strict\` without \`--check\`"
  assert_required_text "$skill" "Every model-initiated invocation must include \`--no-update\`"
  assert_concepts "$skill" "Sub-Skill Invocation Contract" "model caller" "--check --no-update" "then stops" "only a direct user invocation" "confirmation prompt"
  assert_concepts "$skill" "Check Mode" "CHECK_MODE=true" "references/check-mode.md" "instead of Phases 1 through 4|in place of Phases 1 through 4"
  for file in "$skill" "$check" "$update"; do
    assert_absent_text "$file" '--fix'
    assert_absent_text "$file" 'FIX_MODE'
  done

  assert_concepts "$check" "Check Mode" "report-only" "model caller" "always" "--check --no-update" "stops after the report"
  assert_concepts "$check" "Confirmed Update" "OUTPUT_ONLY=true" "never prompt|do not prompt" "generate" "update" "every model caller"
  assert_required_text "$check" "Run \`/trackbed:pr:generate-description --check\` yourself"
  assert_concepts "$check" "Drift Analysis" "--strict" "only the accuracy-adjacent items" "references/verification-checklist.md" "Part 1" "references/readability-pass.md" "first sentence of item 1" "item 7" "do not apply the style items|never apply the style items" "do not run the Part 2 cold read|never run the Part 2 cold read"
  assert_required_text "$check" "(accuracy-adjacent clarity check, see Phase C3) | Suggestion | Strict only |"
  assert_concepts "$check" "Rubric" "wording" "tone" "body length" "not flagged" "never" "accuracy-adjacent"
  assert_absent_text "$check" "items 1 through 8"
  assert_concepts "$check" "Check Mode" "diff is the source of truth" "description is the suspect" "update the body" "not the code|never the code"
  assert_concepts "$check" "Drift Analysis" "**CONFUSION**" "contradicts" "existing PR body" "commit log"
  assert_concepts "$check" "Drift Analysis" "**UNVERIFIED**" "claim" "neither confirm nor refute|not confirm or refute"
  assert_concepts "$skill" "When to Use This Skill" "PR description" "unclear or wrong|wrong or unclear" "drift report" "--check"
  assert_required_text "$check" "Update unavailable: the confirmed update requires the generated base to match the Pull Request target"
  assert_required_text "$check" "Update unavailable: the confirmed update is unavailable for a <PR_STATE> Pull Request"
  assert_absent_text "$check" "MISSING REQUIREMENT: the confirmed update"
  assert_absent_text "$check" "or \\\`/trackbed:pr:generate-description\\\` first"
  assert_required_text "$check" "Run \\\`/trackbed:pr:create\\\` first."
  assert_required_text "$check" "**VERDICT_TAG:** ACCURATE | MINOR_DRIFT | MATERIAL_DRIFT | INACCURATE"
  assert_required_text "$check" "\`## Review notes\`"
  assert_required_text "$check" "legacy \`Potential concerns\`"
  assert_required_text "$check" "if [ \"\$PR_MATCH_COUNT\" = 0 ]; then"
  assert_required_text "$check" "[[ ! \"\$CURRENT_BRANCH\" =~ ^[A-Za-z0-9][A-Za-z0-9._/-]*\$ ]]"
  assert_required_text "$check" "[[ ! \"\$BASE_REF\" =~ ^[A-Za-z0-9][A-Za-z0-9._/-]*\$ ]]"
  assert_required_text "$check" "PR_SNAPSHOT_FINGERPRINT="
  assert_required_text "$check" "git hash-object --stdin"
  assert_required_text "$check" "Step 3 for a check-mode confirmed update"

  assert_absent_text "$update" "\$REPO_ROOT/.trackbed/pr-description"

  assert_text_count "$check" "**Skip this phase if \`OUTPUT_ONLY=true\`.**" 1
  assert_text_count "$check" "the confirmed update requires the generated base to match the Pull Request target" 1
  assert_text_count "$check" "the confirmed update is unavailable for a <PR_STATE> Pull Request" 1
  assert_text_count "$check" "Found <N> finding(s). Generate a replacement title and body" 1
  assert_text_count "$check" "On \`n\` or no response, stop after the report." 1
  assert_text_count "$check" "**Stop without editing the PR** if generation emits any blocking" 1
  assert_text_count "$check" "exactly as \`--no-update --base {base-branch} --base-commit {base-commit}\` would" 1
  assert_text_count "$check" "run its \`Step 3 for a check-mode confirmed update\` block" 1
  assert_text_count "$check" "Could not inspect a Pull Request for the current branch" 1
  assert_text_count "$update" "### Step 3 for a check-mode confirmed update" 1
  assert_text_count "$update" "UPDATE_DIR=\$(mktemp -d" 1
  assert_text_count "$update" "Generated PR payload storage is missing or indirect" 1
  assert_text_count "$update" "LATEST_PR_SNAPSHOT_FINGERPRINT\" != \"\$PR_SNAPSHOT_FINGERPRINT" 1
  assert_text_order "$check" '**Skip this phase if `OUTPUT_ONLY=true`.**' 'the confirmed update requires the generated base to match the Pull Request target'
  assert_text_order "$check" 'the confirmed update requires the generated base to match the Pull Request target' 'Found <N> finding(s). Generate a replacement title and body'
  assert_text_order "$check" 'the confirmed update is unavailable for a <PR_STATE> Pull Request' 'Found <N> finding(s). Generate a replacement title and body'
  assert_text_order "$check" 'Found <N> finding(s). Generate a replacement title and body' 'exactly as `--no-update --base {base-branch} --base-commit {base-commit}` would'
  assert_text_order "$check" 'Found <N> finding(s). Generate a replacement title and body' 'On `n` or no response, stop after the report.'
  assert_text_order "$check" 'On `n` or no response, stop after the report.' 'exactly as `--no-update --base {base-branch} --base-commit {base-commit}` would'
  assert_text_order "$check" 'exactly as `--no-update --base {base-branch} --base-commit {base-commit}` would' '**Stop without editing the PR** if generation emits any blocking'
  assert_text_order "$check" '**Stop without editing the PR** if generation emits any blocking' 'run its `Step 3 for a check-mode confirmed update` block'
  assert_text_order "$check" 'exactly as `--no-update --base {base-branch} --base-commit {base-commit}` would' 'run its `Step 3 for a check-mode confirmed update` block'
  assert_text_order "$check" 'MISSING REQUIREMENT: no PR found for the current branch.' 'Could not inspect a Pull Request for the current branch'
  assert_text_order "$update" 'UPDATE_DIR=$(mktemp -d' '### Step 3 for a check-mode confirmed update'
  assert_text_order "$update" '### Step 3 for a check-mode confirmed update' 'Generated PR payload storage is missing or indirect'
  assert_text_order "$update" 'Generated PR payload storage is missing or indirect' 'trap cleanup_pr_payload EXIT' 1 1 '### Step 3 for a check-mode confirmed update'
  assert_text_order "$update" 'trap cleanup_pr_payload EXIT' 'if ! env GH_PROMPT_DISABLED=1 gh pr view' 1 1 '### Step 3 for a check-mode confirmed update'
  assert_text_order "$update" 'if ! env GH_PROMPT_DISABLED=1 gh pr view' 'LATEST_PR_SNAPSHOT_FINGERPRINT" != "$PR_SNAPSHOT_FINGERPRINT' 1 1 '### Step 3 for a check-mode confirmed update'
  assert_text_order "$update" 'LATEST_PR_SNAPSHOT_FINGERPRINT" != "$PR_SNAPSHOT_FINGERPRINT' 'gh api --method PATCH' 1 1 '### Step 3 for a check-mode confirmed update'

  assert_required_contracts_registered \
    pr-generate-description-subskill-contract \
    pr-generate-description-check-mode-update \
    pr-generate-description-check-mode-snapshot

}

@test "metadata update guidance uses REST across generation and stack workflows" {
  local skills="${BATS_TEST_DIRNAME}/../skills"
  local relative
  for relative in \
    pr:generate-description/references/direct-update.md \
    pr:generate-description/SKILL.md \
    pr:generate-description/references/verification-checklist.md \
    pr:stack/SKILL.md \
    pr:stack/references/cli-agent-rules.md \
    code:breakdown-findings/references/split-strategies.md; do
    if grep -nF 'gh pr edit' "$skills/$relative"; then
      false
    fi
  done
  for relative in \
    pr:generate-description/references/direct-update.md \
    pr:stack/SKILL.md \
    pr:stack/references/cli-agent-rules.md \
    code:breakdown-findings/references/split-strategies.md; do
    grep -qF 'gh api --method PATCH' "$skills/$relative"
    grep -qF -- '--hostname' "$skills/$relative"
  done
  grep -qF 'capture its number as `{pr-number}`' "$skills/pr:generate-description/SKILL.md"
  assert_concepts "$skills/pr:stack/SKILL.md" "Submit: push" "title and body" "temporary files" "file writer" "gh api --method PATCH"
  grep -qF -- '-F body=@<body-file> --silent' "$skills/pr:stack/SKILL.md"
}

@test "generation-mode update uses a pinned REST target and fails closed before publication" {
  local update="${BATS_TEST_DIRNAME}/../skills/pr:generate-description/references/direct-update.md"
  local block="$BATS_TEST_TMPDIR/generated-update.sh"
  local fake_bin="$BATS_TEST_TMPDIR/bin"
  local update_dir="$BATS_TEST_TMPDIR/update"
  local title_file="$update_dir/new-title.txt"
  local body_file="$update_dir/new-body.md"
  local backup_file="$update_dir/pr-metadata.backup.json"
  local edit_log="$BATS_TEST_TMPDIR/edits.log"
  local gh_call_log="$BATS_TEST_TMPDIR/gh-calls.log"
  local expected_body="$BATS_TEST_TMPDIR/expected-body.md"
  local pr_json='{"number":42,"url":"https://example.test/pr/42","title":"old","body":""}'

  awk '
		/^3\. \*\*Back up every field/ { in_step = 1; next }
		in_step && $0 == "   ```bash" { capture = 1; next }
		capture && $0 == "   ```" { exit }
		capture { sub(/^   /, ""); print }
	' "$update" > "$block"
  [ -s "$block" ]

  mkdir -p "$update_dir"
  write_metadata_gh_stub "$fake_bin/gh"
  export PR_JSON_BASE="$pr_json"
  export EDIT_LOG="$edit_log"
  export GH_CALL_LOG="$gh_call_log"
  python3 - "$block" "$update_dir" "$title_file" "$body_file" "$backup_file" << 'PY'
from pathlib import Path
import sys

block = Path(sys.argv[1])
values = {
    "{update-dir}": sys.argv[2],
    "{pr-title-file}": sys.argv[3],
    "{pr-body-file}": sys.argv[4],
    "{pr-backup}": sys.argv[5],
    "{pr-number}": "${TEST_PR_NUMBER-42}",
}
text = block.read_text()
for placeholder, value in values.items():
    text = text.replace(placeholder, value)
block.write_text(text)
PY

  run_publication() {
    local failure="$1"
    printf '%s' 'fix: update description' > "$title_file"
    cp "$expected_body" "$body_file"
    rm -f "$backup_file"
    : > "$edit_log"
    : > "$gh_call_log"
    case "$failure" in
      missing-title) rm -f "$title_file" ;;
      missing-body) rm -f "$body_file" ;;
    esac
    run env PATH="$fake_bin:$PATH" GH_HOST=wrong-host.test TEST_FAILURE="$failure" TEST_PR_NUMBER="${2-42}" bash "$block"
  }

  write_file "$expected_body" << 'EOF'
# Updated body

Keep `code`, $(printf BODY_MUST_STAY_LITERAL), "quotes", and café.

EOF
  run_publication ""
  [ "$status" -eq 0 ] || {
    echo "$output"
    false
  }
  [ -z "$output" ]
  assert_metadata_patch "$edit_log" "$body_file" "$expected_body"
  [ "$(wc -l < "$gh_call_log")" -eq 2 ]
  [ "$(cat "$backup_file")" = "$pr_json" ]
  [ ! -e "$title_file" ]
  [ ! -e "$body_file" ]

  local failure
  for failure in backup missing-title missing-body; do
    run_publication "$failure"
    [ "$status" -ne 0 ] || {
      echo "unexpected success for $failure"
      false
    }
    [[ "$output" == *"no update was made"* ]] || false
    [ ! -s "$edit_log" ]
    [ ! -e "$backup_file" ]
    if [ "$failure" = backup ]; then
      [ ! -e "$title_file" ]
      [ ! -e "$body_file" ]
    else
      [ ! -s "$gh_call_log" ]
    fi
  done

  local number
  for number in '' invalid -1 0 01 042; do
    run_publication "" "$number"
    [ "$status" -ne 0 ] || {
      echo "unexpected success for PR number '$number'"
      false
    }
    [[ "$output" == *"no update was made"* ]] || false
    [ ! -s "$gh_call_log" ]
    [ ! -e "$title_file" ]
    [ ! -e "$body_file" ]
  done

  run_publication update
  [ "$status" -ne 0 ]
  assert_metadata_patch "$edit_log" "$body_file" "$expected_body"
  [ "$(cat "$backup_file")" = "$pr_json" ]
  [ ! -e "$title_file" ]
  [ ! -e "$body_file" ]

  local host
  for host in github.com github.enterprise.test; do
    export PR_JSON_BASE="${pr_json/example.test/$host}"
    run_publication ""
    [ "$status" -eq 0 ] || {
      echo "$output"
      false
    }
    assert_metadata_patch "$edit_log" "$body_file" "$expected_body" "$host"
  done

  local url
  for url in '' 'http://github.enterprise.test/pr/42' 'https:///pr/42'; do
    export PR_JSON_BASE
    PR_JSON_BASE=$(printf '%s' "$pr_json" | jq --arg url "$url" '.url = $url')
    run_publication ""
    [ "$status" -ne 0 ] || {
      echo "unexpected success for URL '$url'"
      false
    }
    [[ "$output" == *"Could not determine the backed-up PR hostname"* ]] || false
    [ ! -s "$edit_log" ]
    [ -s "$backup_file" ]
    [ ! -e "$title_file" ]
    [ ! -e "$body_file" ]
  done
}

@test "check-mode confirmed update publication fails closed for every captured drift" {
  local update="${BATS_TEST_DIRNAME}/../skills/pr:generate-description/references/direct-update.md"
  local block="$BATS_TEST_TMPDIR/confirmed-update.sh"
  local fake_bin="$BATS_TEST_TMPDIR/bin"
  local plugin_root="$BATS_TEST_TMPDIR/plugin"
  local update_dir="$BATS_TEST_TMPDIR/update"
  local title_file="$update_dir/new-title.txt"
  local body_file="$update_dir/new-body.md"
  local backup_file="$update_dir/pr-metadata.backup.json"
  local edit_log="$BATS_TEST_TMPDIR/edits.log"
  local gh_call_log="$BATS_TEST_TMPDIR/gh-calls.log"
  local expected_body="$BATS_TEST_TMPDIR/expected-body.md"
  local current_head="aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
  local base_commit="bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb"
  local base_ref="refs/remotes/origin/main"
  local pr_json snapshot_fingerprint worktree_fingerprint

  awk '
		$0 == "### Step 3 for a check-mode confirmed update" { in_step = 1; next }
		in_step && $0 == "```bash" { capture = 1; next }
		capture && $0 == "```" { exit }
		capture { print }
	' "$update" > "$block"
  [ -s "$block" ]

  mkdir -p "$fake_bin" "$plugin_root/scripts" "$update_dir"
  export REAL_GIT
  REAL_GIT=$(command -v git)
  export TEST_HEAD="$current_head"
  export TEST_BASE_COMMIT="$base_commit"
  export TEST_BASE_REF="$base_ref"
  export TEST_BRANCH="feature"
  export EDIT_LOG="$edit_log"
  export GH_CALL_LOG="$gh_call_log"
  export WORKTREE_MANIFEST="tree-stable"
  pr_json='{"number":42,"url":"https://example.test/pr/42","title":"old","body":"old body","baseRefName":"main","headRefName":"feature","baseRefOid":"bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb","headRefOid":"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa","state":"OPEN"}'
  export PR_JSON_BASE="$pr_json"
  export PR_JSON_DRIFT='{"number":42,"url":"https://example.test/pr/42","title":"changed","body":"old body","baseRefName":"main","headRefName":"feature","baseRefOid":"bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb","headRefOid":"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa","state":"OPEN"}'
  snapshot_fingerprint=$(printf '%s' "$pr_json" | "$REAL_GIT" hash-object --stdin)
  worktree_fingerprint=$(printf '%s' "$WORKTREE_MANIFEST" | "$REAL_GIT" hash-object --stdin)

  write_file "$fake_bin/git" << 'EOF'
#!/usr/bin/env bash
set -eu
case "$1" in
hash-object)
  exec "$REAL_GIT" "$@"
  ;;
rev-parse)
  if [ "${2:-}" = "--verify" ] && [ "${3:-}" = "HEAD" ]; then
    if [ "${TEST_FAILURE:-}" = "head" ]; then
      printf '%s\n' 'cccccccccccccccccccccccccccccccccccccccc'
    else
      printf '%s\n' "$TEST_HEAD"
    fi
  elif [ "${2:-}" = "$TEST_BASE_REF^{commit}" ]; then
    if [ "${TEST_FAILURE:-}" = "base" ]; then
      printf '%s\n' 'dddddddddddddddddddddddddddddddddddddddd'
    else
      printf '%s\n' "$TEST_BASE_COMMIT"
    fi
  else
    printf 'unexpected git rev-parse invocation: %s\n' "$*" >&2
    exit 2
  fi
  ;;
branch)
  [ "${2:-}" = "--show-current" ] || exit 2
  printf '%s\n' "$TEST_BRANCH"
  ;;
*)
  printf 'unexpected git invocation: %s\n' "$*" >&2
  exit 2
  ;;
esac
EOF

  write_metadata_gh_stub "$fake_bin/gh"

  write_file "$plugin_root/scripts/review-tree-fingerprint.sh" << 'EOF'
#!/usr/bin/env bash
set -eu
if [ "${TEST_FAILURE:-}" = "worktree" ]; then
  printf '%s\n' 'tree-drift'
else
  printf '%s\n' "$WORKTREE_MANIFEST"
fi
EOF
  chmod +x "$fake_bin/git" "$fake_bin/gh" "$plugin_root/scripts/review-tree-fingerprint.sh"

  python3 - "$block" \
    "$update_dir" "$title_file" "$body_file" "$backup_file" \
    "$current_head" "$base_ref" "$base_commit" \
    "$snapshot_fingerprint" "$worktree_fingerprint" << 'PY'
from pathlib import Path
import sys

block = Path(sys.argv[1])
values = {
    "{update-dir}": sys.argv[2],
    "{pr-title-file}": sys.argv[3],
    "{pr-body-file}": sys.argv[4],
    "{pr-backup}": sys.argv[5],
    "{pr-number}": "${TEST_PR_NUMBER-42}",
    "{pr-state}": "OPEN",
    "{current-branch}": "feature",
    "{current-head}": sys.argv[6],
    "{base-ref}": sys.argv[7],
    "{base-commit}": sys.argv[8],
    "{pr-snapshot-fingerprint}": "${TEST_PR_SNAPSHOT_FINGERPRINT-" + sys.argv[9] + "}",
    "{worktree-fingerprint}": sys.argv[10],
}
text = block.read_text()
for placeholder, value in values.items():
    text = text.replace(placeholder, value)
block.write_text(text)
PY

  run_publication() {
    local failure="$1"
    printf '%s' 'fix: update description' > "$title_file"
    cp "$expected_body" "$body_file"
    rm -f "$backup_file"
    : > "$edit_log"
    : > "$gh_call_log"
    case "$failure" in
      missing-title) rm -f "$title_file" ;;
      missing-body) rm -f "$body_file" ;;
    esac
    run env \
      PATH="$fake_bin:$PATH" \
      GH_HOST=wrong-host.test \
      CLAUDE_PLUGIN_ROOT="$plugin_root" \
      TEST_FAILURE="$failure" \
      TEST_PR_NUMBER="${2-42}" \
      TEST_PR_SNAPSHOT_FINGERPRINT="$(printf '%s' "$PR_JSON_BASE" | "$REAL_GIT" hash-object --stdin)" \
      bash "$block"
  }

  write_file "$expected_body" << 'EOF'
# Updated body

Keep `code`, $(printf BODY_MUST_STAY_LITERAL), "quotes", and café.

EOF
  run_publication ""
  [ "$status" -eq 0 ] || {
    echo "$output"
    false
  }
  [ -z "$output" ]
  assert_metadata_patch "$edit_log" "$body_file" "$expected_body"
  [ "$(wc -l < "$gh_call_log")" -eq 2 ]
  [ "$(cat "$backup_file")" = "$pr_json" ]
  [ ! -e "$title_file" ]
  [ ! -e "$body_file" ]

  local failure
  for failure in backup snapshot head base worktree missing-title missing-body; do
    run_publication "$failure"
    [ "$status" -ne 0 ] || {
      echo "unexpected success for $failure"
      false
    }
    [ ! -s "$edit_log" ]
    if [ "$failure" = backup ]; then
      [ ! -e "$backup_file" ]
      [ ! -e "$title_file" ]
      [ ! -e "$body_file" ]
    fi
  done

  local number
  for number in '' invalid -1 0 01 042; do
    run_publication "" "$number"
    [ "$status" -ne 0 ] || {
      echo "unexpected success for PR number '$number'"
      false
    }
    [[ "$output" == *"no update was made"* ]] || false
    [ ! -s "$gh_call_log" ]
    [ ! -e "$title_file" ]
    [ ! -e "$body_file" ]
  done

  run_publication update
  [ "$status" -ne 0 ]
  assert_metadata_patch "$edit_log" "$body_file" "$expected_body"
  [ "$(cat "$backup_file")" = "$pr_json" ]
  [ ! -e "$title_file" ]
  [ ! -e "$body_file" ]

  local host
  for host in github.com github.enterprise.test; do
    export PR_JSON_BASE="${pr_json/example.test/$host}"
    run_publication ""
    [ "$status" -eq 0 ] || {
      echo "$output"
      false
    }
    assert_metadata_patch "$edit_log" "$body_file" "$expected_body" "$host"
  done

  local url
  for url in '' 'http://github.enterprise.test/pr/42' 'https:///pr/42'; do
    export PR_JSON_BASE
    PR_JSON_BASE=$(printf '%s' "$pr_json" | jq --arg url "$url" '.url = $url')
    run_publication ""
    [ "$status" -ne 0 ] || {
      echo "unexpected success for URL '$url'"
      false
    }
    [[ "$output" == *"Could not determine the backed-up PR hostname"* ]] || false
    [ ! -s "$edit_log" ]
    [ -s "$backup_file" ]
    [ ! -e "$title_file" ]
    [ ! -e "$body_file" ]
  done
}

@test "generate-description sizes sections to the change and runs a readability pass" {
  run bash -c '
    set -euo pipefail
    cd "'"$BATS_TEST_DIRNAME"'/.."
    skill="skills/pr:generate-description"
    templates="$skill/assets/section-templates.md"
    examples="$skill/references/pr-examples.md"
    checklist="$skill/references/verification-checklist.md"
    practices="$skill/references/best-practices.md"
    pass="$skill/references/readability-pass.md"
    prompt="$skill/references/cold-read-prompt.md"
    rubric="shared/writing/references/plain-language-rubric.md"

    if grep -nE "Things I didn.t touch|### Changes made|### Potential concerns|## Technical Details|Reviewer landmarks|Area Notes" "$templates" "$examples" "$checklist" "$practices"; then exit 1; fi
    if grep -nxE "(None|Not applicable|N/A)\.?" "$templates" "$examples"; then exit 1; fi
    if grep -nF "is a valid value" "$checklist"; then exit 1; fi

    previous=0
    for heading in "## Summary" "## Changes" "## Breaking changes" "## How it works" "## Rollout" "## Review notes" "## Test plan" "## Screenshots / Videos"; do
      line=$(grep -nxF "$heading" "$templates" | head -n 1 | cut -d: -f1)
      [ -n "$line" ]
      [ "$line" -gt "$previous" ]
      previous=$line
    done

    if grep -rnF "<!-- Consider including: -->" "$skill"; then exit 1; fi
    if grep -rnF --exclude=anti-patterns.md "<!-- Add screenshots or videos here" "$skill"; then exit 1; fi

    test -f "$rubric"
    test ! -e "skills/text:clarify/references/plain-language-rubric.md"
    pin "Read \`\${CLAUDE_PLUGIN_ROOT}/$rubric\` and \`references/readability-pass.md\`" "$skill/SKILL.md"
    pin "\${CLAUDE_PLUGIN_ROOT}/$rubric" "skills/text:clarify/SKILL.md"
    for source_id in fofr-govuk-style-skill govuk-identify-user-needs govuk-clear-language govuk-a-to-z-style-guide; do
      pin "id: $source_id" "$skill/references/sources.yaml"
    done

    test -f "$pass"
    test -f "$prompt"
    pin "fork_turns=\"none\"" "$pass"
    assert_concepts "$pass" "When to Skip the Cold Read" "Cold read: skipped" "never simulate|do not simulate" "own context"
    pin "Cold read: skipped" "$pass"
    pin "Keep-list audit" "$pass"
    pin "{pr-title}" "$prompt"
    pin "{pr-body}" "$prompt"
    pin "STILL NEED TO KNOW" "$prompt"
    if grep -nF "git diff" "$prompt"; then exit 1; fi
    assert_concepts "$practices" "What to Cut" "NEVER** delete|do not delete|never delete" "only statement" "keep-list item"
    pin "WRONG: Over-Trimmed Description" "$skill/references/anti-patterns.md"

    assert_concepts "$templates" "^Changes" "about eight bullets" "one bullet per theme"
    assert_concepts "$templates" "^Test plan" "two to six scenarios" "riskiest" "leaves out"
    assert_concepts "$checklist" "^Readability" "sized to the change" "eight bullets" "six scenarios" "by theme" "combine"
    assert_concepts "$practices" "^Length" "900 words" "rarely read in full" "by theme" "NEVER** pad|never pad|do not pad"
    pin "WRONG: Every Small Change Listed" "$skill/references/anti-patterns.md"
    pin "## Example 4: Batch of Small Changes" "$examples"

    pass_line=$(grep -nF "### Phase 3.5: Readability Pass" "$skill/SKILL.md" | cut -d: -f1)
    rubric_line=$(grep -nF "\${CLAUDE_PLUGIN_ROOT}/$rubric" "$skill/SKILL.md" | cut -d: -f1)
    gate_line=$(grep -nF "Decide with \`When to Skip the Cold Read\`" "$skill/SKILL.md" | cut -d: -f1)
    checklist_line=$(grep -nF "Run the consolidated checklist in \`references/verification-checklist.md\`." "$skill/SKILL.md" | cut -d: -f1)
    output_line=$(grep -nF "### Phase 4: Output Formatting" "$skill/SKILL.md" | cut -d: -f1)
    update_line=$(grep -nF "Read \`references/direct-update.md\` and follow it." "$skill/SKILL.md" | cut -d: -f1)
    [ "$pass_line" -lt "$rubric_line" ]
    [ "$rubric_line" -lt "$gate_line" ]
    [ "$gate_line" -lt "$checklist_line" ]
    [ "$checklist_line" -lt "$output_line" ]
    [ "$output_line" -lt "$update_line" ]
    if grep -nF "### Phase 5" "$skill/SKILL.md"; then exit 1; fi

    if grep -nF "comprehensive description" "skills/pr:create/SKILL.md"; then exit 1; fi
  '

  [ "$status" -eq 0 ] || {
    echo "$output"
    false
  }
}

@test "generate-description gates the cold read and merges its checks into one checklist" {
  run bash -c '
    set -euo pipefail
    cd "'"$BATS_TEST_DIRNAME"'/.."
    skill="skills/pr:generate-description"
    checklist="$skill/references/verification-checklist.md"
    pass="$skill/references/readability-pass.md"
    contract="exactly one line starting \`Cold read:\`"

    [ "$(grep -cxF "## When to Skip the Cold Read" "$pass")" -eq 1 ]
    skip_line=$(grep -nxF "## When to Skip the Cold Read" "$pass" | cut -d: -f1)
    part1_line=$(grep -nxF "## Part 1: Edit for the Reader" "$pass" | cut -d: -f1)
    part2_line=$(grep -nxF "## Part 2: Cold Read" "$pass" | cut -d: -f1)
    [ "$part1_line" -lt "$skip_line" ]
    [ "$skip_line" -lt "$part2_line" ]
    assert_concepts "$pass" "When to Skip the Cold Read" "at most 3 changed files|no more than 3 changed files" "at most 150 changed lines|no more than 150 changed lines" "insertions plus deletions"
    assert_concepts "$pass" "When to Skip the Cold Read" "no \`## Breaking changes\`|neither \`## Breaking changes\`" "## Rollout"
    assert_concepts "$pass" "When to Skip the Cold Read" "no database migration|neither a database migration" "feature-flag default" "versioned artifact" "public contract"
    pin "No blocking \`MISSING REQUIREMENT:\` marker was emitted." "$pass"
    pin "If any condition fails, run Part 2." "$pass"
    pin "Cold read: skipped (small diff: 2 files, 40 lines)" "$pass"
    assert_concepts "$pass" "When to Skip the Cold Read" "also skip" "launch an agent" "without the conversation history" "Cold read: skipped"
    assert_concepts "$pass" "When to Skip the Cold Read" "only for a small" "non-interactive run is not a reason|non-interactive run is never a reason" "auto mode" "--no-update" "headless" "still run the cold read"
    pin "\`NON_INTERACTIVE=true\` is not a skip reason." "$skill/SKILL.md"
    assert_concepts "$checklist" "^Cold read" "fresh agent" "non-interactively is not|non-interactively is never" "reason to skip"

    pin "Every run, whether the cold read ran or was skipped, puts $contract" "$pass"
    pin "Cold read: no changes" "$pass"
    assert_concepts "$pass" "Result Line" "at most three|no more than three" "open question" "most important first"
    pin "record $contract for the run output" "$skill/SKILL.md"
    pin "carries $contract" "$skill/SKILL.md"
    pin "has $contract" "$checklist"

    assert_concepts "$pass" "Edit for the Reader" "every section" "references/verification-checklist.md" "except Output routing and Cold read|except Cold read and Output routing" "Regenerate"
    if grep -nE "^[1-9]\\. \\*\\*" "$pass"; then exit 1; fi
    [ "$(grep -cE "^[1-9]\\. \\*\\*" "$checklist")" -eq 9 ]
    previous=0
    for item in "1. **Plain opening.**" "2. **Said once.**" "3. **Every heading earns its place.**" "4. **One job per line.**" "5. **Terms.**" "6. **Facts, not self-report.**" "7. **Claims can be tested.**" "8. **Sized to the change.**" "9. **Keep-list audit.**"; do
      line=$(grep -nF -- "$item" "$checklist" | cut -d: -f1)
      [ -n "$line" ]
      [ "$line" -gt "$previous" ]
      previous=$line
    done

    previous=0
    for heading in "## Title" "## Summary and sections" "## Readability" "## How it works and Test Plan" "## Boundary, tone, and operational hygiene" "## Output routing" "## Cold read"; do
      line=$(grep -nxF "$heading" "$checklist" | cut -d: -f1)
      [ -n "$line" ]
      [ "$line" -gt "$previous" ]
      previous=$line
    done
    pin_absent -x "## Readability pass" "$checklist" || exit 1
    pin_absent "Removed repeated phrasing or duplicated facts" "$checklist" || exit 1

    assert_concepts "$checklist" "Summary and sections" "**Regenerate:**" "Summary" "plain words" "concrete nouns" "then why"
    assert_concepts "$checklist" "Summary and sections" "**Regenerate:**" "migration" "feature-flag default" "breaking change" "## Rollout"
    pin "**Regenerate:** The GitHub UI Duplication Guard from Phase 3.1.5 was applied" "$checklist"
    pin "\"Changes by Area\" section" "$checklist"
    pin "**Regenerate:** No references to spec files" "$checklist"
    pin "**Regenerate:** No AI-attribution badges" "$checklist"
    [ "$(grep -cF "Not applicable" "$checklist")" -eq 1 ]

    assert_concepts "$skill/references/check-mode.md" "Drift Analysis" "--strict" "references/verification-checklist.md" "reader contract" "Part 1" "references/readability-pass.md"
    pin "Readability item 2 of \`references/verification-checklist.md\`" "$pass"
  '

  [ "$status" -eq 0 ] || {
    echo "$output"
    false
  }
}

@test "generate-description covers runtime dependencies, revert leftovers, and deprecation periods" {
  run bash -c '
    set -euo pipefail
    cd "'"$BATS_TEST_DIRNAME"'/.."
    skill="skills/pr:generate-description"
    templates="$skill/assets/section-templates.md"
    practices="$skill/references/best-practices.md"
    gathering="$skill/references/context-gathering.md"
    checklist="$skill/references/verification-checklist.md"
    check="$skill/references/check-mode.md"
    sources="$skill/references/sources.yaml"

    assert_concepts "$practices" "Changes and Review Notes" "ALWAYS** name|always name" "each new runtime dependency|every new runtime dependency" "## Review notes" "leave out" "develop"
    assert_concepts "$templates" "^Review notes" "new runtime dependencies" "at run time" "what it is for" "leave out" "develop"
    assert_concepts "$gathering" "Code Structure Analysis" "ALWAYS** list|always list" "new runtime dependency" "production dependency manifest" "not runtime dependencies|never runtime dependencies"
    assert_concepts "$checklist" "Summary and sections" "new runtime dependency" "named in \`## Review notes\`|listed in \`## Review notes\`"
    assert_concepts "$check" "Rubric" "undisclosed" "endpoint" "runtime dependency" "feature flag" "removed code path" "Important"
    assert_concepts "$practices" "Changes and Review Notes" "risks first" "then new runtime dependencies" "then scope boundaries" "where to start"

    assert_concepts "$gathering" "Code Structure Analysis" "ALWAYS** ask|always ask" "reverting the PR" "fully undo" "one-way effect"
    assert_concepts "$gathering" "Code Structure Analysis" "one-way effect" "## Rollout" "revert leaves behind" "has none, add nothing"
    assert_concepts "$templates" "^Rollout" "include when" "more than a merge" "revert would not fully undo"
    assert_concepts "$templates" "^Rollout" "revert would not fully undo" "say what it leaves behind" "cleans it up"
    assert_concepts "$checklist" "Summary and sections" "reverting the PR would not fully undo" "## Rollout" "revert leaves behind"
    assert_concepts "$check" "Rubric" "one-way effect" "revert would not undo" "does not say" "leaves behind" "rollout or risk content" "Important"
    assert_concepts "$check" "Diff and Commit Gathering" "runtime dependencies" "only to develop, build, or test|only for development" "one-way effect" "references/context-gathering.md"
    assert_concepts "$templates" "^Review notes" "include these bullets when" "non-obvious" "adds a runtime dependency" "order"
    assert_concepts "$practices" "Changes and Review Notes" "ALWAYS** say|always say" "## Rollout" "revert leaves behind" "not fully undo"

    assert_concepts "$templates" "^Breaking changes" "deprecation period" "old behavior keeps working" "until when" "not set yet" "instead of inventing|never invent"
    pin "There is no deprecation period:" "$templates"
    assert_concepts "$checklist" "Summary and sections" "## Breaking changes" "old behavior keeps working" "deprecation period" "until when"
    assert_concepts "$checklist" "Summary and sections" "default section" "only when" "\`## Rollout\` only when" "revert would not fully undo"
    pin "There is no deprecation period:" "$skill/references/pr-examples.md"

    if grep -nF "blank screen" "$templates"; then exit 1; fi

    pin "url: https://code.claude.com/docs/en/skills.md" "$sources"
    for source_id in github-about-templates-docs mattpocock-pr-skill addy-git-workflow-versioning egm-codex-integration; do
      pin "id: $source_id" "$sources"
    done
    pin "Release & Versioning section, added at upstream commit 1ffce563cf8a77c474f09b194ca93004a6f4a2b8" "$sources"
    pin "elephant-goldfish-model/4ac6b173c15704339bcd654f22a16b4c30120385/docs/codex.md" "$sources"
  '

  [ "$status" -eq 0 ] || {
    echo "$output"
    false
  }
}

@test "generate-description cold read relies on the cold-reader agent to ignore loaded instruction files" {
  skill="$BATS_TEST_DIRNAME/../skills/pr:generate-description"
  assert_concepts "$skill/references/readability-pass.md" "Part 2: Cold Read" "Codex may still load" "AGENTS.md" "not to use the tools|never to use the tools" "trackbed:cold-reader" "ignore those files"
  assert_concepts "$BATS_TEST_DIRNAME/../agents/cold-reader.md" "How to Read" "instruction files" "AGENTS.md" "CLAUDE.md" "ignore them|disregard them" "not what the material says"
}

@test "generate-description base guidance uses canonical resolver contract" {
  run bash -c '
    set -euo pipefail
    cd "'"$BATS_TEST_DIRNAME"'/.."
    base_ref="skills/pr:generate-description/references/base-branch-resolution.md"

    pin "Synced base/diff scope contract" "$base_ref"
    pin "shared resolve-base.sh script" "$base_ref"
    pin "BASE_REF" "$base_ref"
    pin "BASE_BRANCH" "$base_ref"
    pin "MERGE_BASE" "$base_ref"
    pin_absent "git symbolic-ref refs/remotes/origin/HEAD" "$base_ref" || exit 1
    pin_absent "gh pr view --json baseRefName" "$base_ref" || exit 1
  '

  [ "$status" -eq 0 ]
}

@test "generate-description PR template discovery reads default branch tree case-insensitively" {
  guide="$BATS_TEST_DIRNAME/../skills/pr:generate-description/references/context-gathering.md"
  tmp="$BATS_TEST_TMPDIR"
  awk '/^### 2\.1\.5 /{ section = 1 } section && /^   ```bash$/{ inside = 1; next } inside && /^   ```$/{ exit } inside { sub(/^   /, ""); print }' "$guide" > "$tmp/lookup.sh"
  grep -qF 'git ls-tree --full-tree "$DEFAULT_TEMPLATE_REF" docs/ .github/' "$tmp/lookup.sh"
  grep -qF '} | LC_ALL=C sort -u' "$tmp/lookup.sh"
  assert_concepts "$guide" "GitHub PR Template Analysis" "default templates" "pull_request_template.txt" "any letter case" "repository root" "docs/" ".github/"
  assert_concepts "$guide" "GitHub PR Template Analysis" "selectable templates" "PULL_REQUEST_TEMPLATE/" "any letter case" "explicit selection"
  if grep -nE "for (path|cdpath|fpath|manpath) in" "$guide"; then false; fi

  mkdir -p "$tmp/bin"
  printf '#!/bin/sh\nprintf "%%s\\n" "$TEST_DEFAULT_BRANCH"\n' > "$tmp/bin/gh"
  cat > "$tmp/bin/git" << 'EOF'
#!/bin/sh
if [ "$1" = fetch ]; then
  printf '%s\n' "$GIT_SSH_COMMAND" > "$TEST_SSH_LOG"
  exit 128
else
  exec "$TEST_REAL_GIT" "$@"
fi
EOF
  chmod +x "$tmp/bin/gh" "$tmp/bin/git"
  export TEST_REAL_GIT TEST_SSH_LOG="$tmp/ssh-command"
  TEST_REAL_GIT=$(command -v git)
  unset GIT_SSH_COMMAND
  discover_templates() {
    PATH="$tmp/bin:$PATH" TEST_DEFAULT_BRANCH="$1" bash "$tmp/lookup.sh"
  }

  init_empty_test_git_repo "$tmp/repo" -b main
  cd "$tmp/repo"
  git config user.name Test
  git config --local core.sshCommand 'ssh -i "repo key"'
  git commit --allow-empty -q -m init
  git branch release
  git update-ref refs/remotes/origin/main main
  git update-ref refs/remotes/origin/release release
  [ -z "$(discover_templates main)" ]
  [ "$(cat "$TEST_SSH_LOG")" = 'ssh -i "repo key" -oBatchMode=yes' ]

  mkdir -p .github
  printf 'Default\n' > .github/PULL_REQUEST_TEMPLATE.md
  git add .
  git commit -q -m "uppercase default template"
  git update-ref refs/remotes/origin/main main
  [ "$(discover_templates main)" = ".github/PULL_REQUEST_TEMPLATE.md" ]

  mkdir -p .github/PULL_REQUEST_TEMPLATE docs/Pull_Request_Template/nested src PULL_REQUEST_TEMPLATE
  printf 'Root\n' > Pull_Request_Template.TXT
  printf 'Root dir\n' > PULL_REQUEST_TEMPLATE/Bug.md
  printf 'Docs default\n' > docs/Pull_Request_Template.txt
  printf 'Release\n' > .github/PULL_REQUEST_TEMPLATE/release.md
  printf 'Docs\n' > docs/Pull_Request_Template/Feature.MD
  printf 'Nested\n' > docs/Pull_Request_Template/nested/deep.md
  printf 'Html\n' > docs/Pull_Request_Template/notes.html
  printf 'Elsewhere\n' > src/pull_request_template.md
  printf 'Near miss\n' > docs/old_pull_request_template.md
  printf 'Backup\n' > .github/PULL_REQUEST_TEMPLATE/feature.md.bak
  git add .
  git commit -q -m templates
  git update-ref refs/remotes/origin/main main
  git switch -q -c feature
  printf 'Unmerged\n' > docs/pull_request_template.md
  git add docs/pull_request_template.md
  git commit -q -m "unmerged template"
  mkdir -p src/deeper

  [ -z "$(discover_templates release)" ]
  expected=".github/PULL_REQUEST_TEMPLATE.md
.github/PULL_REQUEST_TEMPLATE/release.md
PULL_REQUEST_TEMPLATE/Bug.md
Pull_Request_Template.TXT
docs/Pull_Request_Template.txt
docs/Pull_Request_Template/Feature.MD"
  run discover_templates main
  [ "$status" -eq 0 ]
  [ "$output" = "$expected" ] || {
    echo "$output"
    false
  }
  cd src/deeper
  run discover_templates main
  [ "$status" -eq 0 ]
  [ "$output" = "$expected" ] || {
    echo "$output"
    false
  }
}

@test "PR creation attaches supplied and captured screenshot evidence" {
  run bash -c '
    set -e
    cd "'"$BATS_TEST_DIRNAME"'/.."
    create="skills/pr:create"
    generator="skills/pr:generate-description"
    attachments="$create/references/evidence-attachments.md"
    creation="$create/references/confirmation-and-creation.md"
    capture="$generator/references/visual-evidence.md"

    test ! -e "skills/kramme:visual:demo-reel"
    pin_absent -r -E -- "--visual|--for-pr-create|--start-if-easy|demo-reel" "$create" "$generator" || exit 1

    pin -- "[--attach <file[#alt]>]... [--no-capture]" "$create/SKILL.md"
    pin -- "--attach <file[#alt]>\` -> append one image or video to \`ATTACH_SPECS\`" "$create/SKILL.md"
    pin "\${CLAUDE_PLUGIN_ROOT}/scripts/pr-evidence.py" "$create/SKILL.md"
    pin -- "pass \`--evidence-manifest {EVIDENCE_MANIFEST}\`" "$create/SKILL.md"
    pin "before Step 5 can commit anything" "$attachments"
    assert_concepts "$attachments" "Stage Supplied Evidence" "reject" "untracked file inside the repository" "Step 5 would otherwise commit" "any rejection|every rejection" "hard blocker before Step 5" "stop"
    assert_concepts "$attachments" "Evidence Collection" "never put|do not put" "manifest path" "{description}"
    pin "the host is \`github.com\`" "$attachments"
    assert_concepts "$creation" "8.4 Create PR" "retries once|retried once" "evidence-free body" "any other failure|every other failure" "not retried|never retried" "never retry attachments|do not retry attachments" "may exist"
    assert_concepts "$creation" "8.4 Create PR" "no local evidence path" "survive" "gh" "only the references it recognizes"
    assert_concepts "$creation" "Handle PR Creation Failure" "image references cannot work|image references do not work" "new upload URL" "never rewrites|does not rewrite" "strip"
    pin -- "auto --check-owner" "$capture"
    assert_concepts "$capture" "Find the Screen to Capture" "no migration|neither migration" "schema" "seed" "ORM configuration"
    assert_concepts "$capture" "^5. Capture" "one frame per second" "check every frame|check each frame"

    pin "ATTACH_ARGS+=(--attach \"\$ATTACHMENT_VALUE\")" "$creation"
    pin "retrying once without attachments" "$creation"
    assert_concepts "$creation" "8.4 Create PR" "non-zero" "only when" "standalone line" "metadata alone does not prove|metadata alone never proves"
    pin "Evidence: {evidence-status}" "$creation"
    pin "Add screenshots or videos if applicable" "$creation"

    pin -- "[--no-capture]" "$generator/SKILL.md"
    pin -- "[--evidence-manifest <path>]" "$generator/SKILL.md"
    pin "\${CLAUDE_PLUGIN_ROOT}/scripts/pr-evidence.py" "$generator/SKILL.md"
    pin "\${CLAUDE_PLUGIN_ROOT}/scripts/dev-server/detect-url.sh" "$generator/SKILL.md"
    assert_concepts "$capture" "^5. Capture" "never switch branches|do not switch branches" "stash" "reset" "base commit" "base version"
    assert_concepts "$capture" "Find the Screen to Capture" "unchanged at the pinned base commit" "never run a command|do not run a command" "branch adds or edits"
    assert_concepts "$capture" "Find the Screen to Capture" "stop only the process this run started|only stop the process this run started" "never stop a process by port" "already running"
    assert_concepts "$capture" "Check Safety Before Capturing" "skip the capture" "credentials" "never plan to blur|do not plan to blur" "discard the capture"
    pin "Look before you register." "$capture"
    pin "| Before | After |" "$capture"
    assert_concepts "$capture" "Write the Screenshots" "without \`EVIDENCE_MANIFEST\`" "local paths out of the body" "list the staged files"
    pin "PR_EVIDENCE_MANIFEST: <absolute manifest path>" "$capture"
  '

  [ "$status" -eq 0 ] || {
    echo "$output"
    false
  }
}

@test "PR creation reuses workspace evidence and reports why attachments are unavailable" {
  local capture="$BATS_TEST_DIRNAME/../skills/pr:generate-description/references/visual-evidence.md"
  local creation="$BATS_TEST_DIRNAME/../skills/pr:create/references/confirmation-and-creation.md"
  local browse="$BATS_TEST_DIRNAME/../skills/browse/SKILL.md"
  assert_required_text "$capture" "discover --repo-root"
  assert_required_text "$capture" "--source reuse"
  assert_concepts "$capture" "Reuse Existing Evidence" "after image is staged" "before image is missing" "directly to **Before**"
  assert_concepts "$capture" "^5. Capture" "before URL" "independently of local app availability|even when no local app is available"
  assert_concepts "$browse" "Present Results" ".context/browse/" "evidence.json" "same run directory" "omit sensitive values|leave out sensitive values"
  assert_required_text "$capture" 'read the sibling `evidence.json`'
  assert_concepts "$capture" "Reuse Existing Evidence" "evidence.json" "as data" "whose \`file\` matches" "basename" "before staging"
  assert_required_text "$creation" 'with zero attachments: keep `{evidence-status}`'
}

@test "generate-description narrows tested-behavior claims to the Test plan or marks them UNVERIFIED" {
  run bash -c '
    set -euo pipefail
    cd "'"$BATS_TEST_DIRNAME"'/.."
    skill="skills/pr:generate-description"
    checklist="$skill/references/verification-checklist.md"

    assert_concepts "$checklist" "^Readability" "no claim" "tested or supported behavior" "past what the Test plan covers|beyond what the Test plan covers" "narrow the claim" "keep the claim" "UNVERIFIED:"
    assert_concepts "$skill/SKILL.md" "Output markers" "**UNVERIFIED**" "tested or supported behavior" "beyond what the Test plan covers|past what the Test plan covers"
    pin "UNVERIFIED: the body says the hook works on Codex — the Test plan covers only Claude Code" "$skill/SKILL.md"
    pin "id: egm-style-persona" "$skill/references/sources.yaml"
    pin "elephant-goldfish-model/6efc127defc561e3a672b3d155b8216255a10e25/agents/style.md" "$skill/references/sources.yaml"
  '

  [ "$status" -eq 0 ] || {
    echo "$output"
    false
  }
}

@test "description risk line uses the committed layer and the default branch policy" {
  skill="$BATS_TEST_DIRNAME/../skills/pr:generate-description"
  script="$skill/scripts/risk-line.py"
  assert_concepts "$skill/assets/section-templates.md" "^Review notes" "risk helper" "place it first" "standalone line" "only review note"
  assert_concepts "$skill/SKILL.md" "Readability Pass and Verification" "exactly one" "starting \`Risk:\`" "byte-for-byte" "leave the line out" "never blocks|does not block"
  assert_concepts "$skill/references/verification-checklist.md" "Summary and sections" "default section" "\`## Review notes\` only when" "\`Risk:\` line"
  init_empty_test_git_repo "$BATS_TEST_TMPDIR/repo" -b main
  cd "$BATS_TEST_TMPDIR/repo"
  mkdir -p .github
  printf '%s\n' '{"version":1,"medium_risk_paths":["notes.md"]}' > .github/pr-risk.json
  git add .github/pr-risk.json
  git commit -qm "Define default risk policy"
  git update-ref refs/remotes/origin/main HEAD
  git switch -qc parent
  printf '%s\n' '{"version":1}' > .github/pr-risk.json
  git commit -qam "Change policy on parent"
  layer_base="$(git rev-parse HEAD)"
  git switch -qc layer
  printf 'Review this change\n' > notes.md
  git add notes.md
  git commit -qm "Add layer notes"
  layer_head="$(git rev-parse HEAD)"

  run python3 "$script" --merge-base "$layer_base" --head "$layer_head"
  [ "$status" -eq 0 ]
  [ "$output" = "Risk: medium (signals: policy:medium-path)" ]

  run python3 "$script" --merge-base "$layer_base" --head "$layer_base"
  [ "$status" -eq 0 ]
  [ "$output" = "Risk: low (no signals)" ]

  body="$BATS_TEST_TMPDIR/body.md"
  for line in 'Risk: low (no signals)' 'Risk: medium (signals: path:dependencies)'; do
    printf '## Review notes\n\n%s\n' "$line" > "$body"
    run python3 "$script" --merge-base "$layer_base" --head "$layer_head" --check-body "$body"
    [ "$status" -eq 0 ]
    [ "$output" = "Risk: medium (signals: policy:medium-path)" ]
  done

  for line in 'Risk: medium (signals: policy:medium-path)' 'Legacy review notes'; do
    printf '%s\n' "$line" > "$body"
    run python3 "$script" --merge-base "$layer_base" --head "$layer_head" --check-body "$body"
    [ "$status" -eq 0 ]
    [ -z "$output" ]
  done

  printf '%s\n' 'Risk: medium (signals: policy:medium-path)' 'Risk: medium (signals: policy:medium-path)' > "$body"
  run python3 "$script" --merge-base "$layer_base" --head "$layer_head" --check-body "$body"
  [ "$status" -eq 0 ]
  [ "$output" = "Risk: medium (signals: policy:medium-path)" ]

  git update-ref refs/remotes/origin/stable "$layer_base"
  git symbolic-ref refs/remotes/origin/HEAD refs/remotes/origin/stable
  run python3 "$script" --merge-base "$layer_base" --head "$layer_head"
  [ "$status" -eq 0 ]
  [ "$output" = "Risk: low (no signals)" ]

  git symbolic-ref refs/remotes/origin/HEAD refs/remotes/origin/unfetched
  run python3 "$script" --merge-base "$layer_base" --head "$layer_head"
  [ "$status" -eq 1 ]
  [[ "$output" == "Risk assessment unavailable:"* ]] || false

  git symbolic-ref --delete refs/remotes/origin/HEAD
  git update-ref -d refs/remotes/origin/main
  run python3 "$script" --merge-base "$layer_base" --head "$layer_head"
  [ "$status" -eq 1 ]
  [[ "$output" == "Risk assessment unavailable: no origin/HEAD, origin/main, or origin/master"* ]] || false
}
