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
  assert_required_text "$skill/SKILL.md" "The \"no Linear ID\" condition is the only non-blocking \`MISSING REQUIREMENT:\` marker."
  assert_required_text "$skill/SKILL.md" "Treat every other \`MISSING REQUIREMENT:\` marker"
  assert_required_text "$skill/SKILL.md" "including future marker types not yet listed here"
  assert_required_text "$skill/SKILL.md" "almost ELI10"
  assert_required_text "$skill/assets/section-templates.md" "intelligent ten-year-old who does not know the codebase"
  assert_required_text "$skill/references/context-gathering.md" "env GH_PROMPT_DISABLED=1 gh repo view"
  assert_required_text "$skill/references/context-gathering.md" "GIT_TERMINAL_PROMPT=0 GCM_INTERACTIVE=Never"
  assert_required_text "$skill/references/context-gathering.md" "NONINTERACTIVE_GIT_SSH_COMMAND=\"\$(noninteractive_git_ssh_command)\" || exit 1"
  assert_required_text "$skill/references/context-gathering.md" "GIT_SSH_COMMAND=\"\$NONINTERACTIVE_GIT_SSH_COMMAND\""
  assert_required_text "$skill/references/context-gathering.md" "credential or timeout failures must return control without asking for terminal input"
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
  assert_required_text "$skill/SKILL.md" "regenerate when an item labeled **Regenerate** fails"
  assert_text_count "$checklist" "- [ ] **Regenerate:**" 5
  assert_absent_text "$skill/SKILL.md" "use proper heading hierarchy"
  assert_absent_text "$skill/SKILL.md" "using tables for structured data"
  assert_required_text "$direct" "gh pr view \"\$PR_NUMBER\" --json number,url,title,body > \"\$PR_BACKUP\""
  assert_required_text "$direct" "Generated PR payload files are missing or indirect"
  assert_required_text "$checklist" "mandatory title/body JSON backup"
  assert_required_text "$checklist" "same shell invocation as validation and cleanup"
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
  assert_required_text "$skill" "reject \`--check\` combined with \`--manual\` (check mode owns its own confirmation), \`--base-commit\`, \`--linear-issue\`, \`--no-capture\`, or \`--evidence-manifest\`, and reject \`--strict\` without \`--check\`"
  assert_required_text "$skill" "Every model-initiated invocation must include \`--no-update\`"
  assert_required_text "$skill" "A model caller that needs a drift report passes \`--check --no-update\`"
  assert_required_text "$skill" "Only a direct user invocation of \`--check\` may reach the confirmation prompt"
  assert_required_text "$skill" "read \`references/check-mode.md\` and follow it instead of Phases 1 through 4"
  for file in "$skill" "$check" "$update"; do
    assert_absent_text "$file" '--fix'
    assert_absent_text "$file" 'FIX_MODE'
  done

  assert_required_text "$check" "A model caller always passes \`--check --no-update\`, so for model callers check mode stops after the report."
  assert_required_text "$check" "never prompt, generate, or update"
  assert_required_text "$check" "Run \`/trackbed:pr:generate-description --check\` yourself"
  assert_required_text "$check" "Reuse only the accuracy-adjacent items of the generator"
  assert_required_text "$check" "the first sentence of item 1 (from the first paragraph alone, a newcomer can say what changes and for whom) and item 7"
  assert_required_text "$check" "Do not apply the style items (item 1"
  assert_required_text "$check" "do not run the Part 2 cold read in check mode"
  assert_required_text "$check" "(accuracy-adjacent clarity check, see Phase C3) | Suggestion | Strict only |"
  assert_required_text "$check" "| Not flagged | Never; the accuracy-adjacent clarity check above is the only clarity finding check mode reports |"
  assert_absent_text "$check" "items 1 through 8"
  assert_required_text "$check" "The diff is the source of truth; the description is the suspect."
  assert_required_text "$check" "**CONFUSION** — diff evidence that contradicts the existing PR body or the commit log."
  assert_required_text "$check" "**UNVERIFIED** — a claim in the existing PR body that the diff can neither confirm nor refute."
  assert_required_text "$skill" "A reviewer said the PR description is unclear or wrong"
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
  grep -qF "write the title and body to temporary files with the runtime's file writer" "$skills/pr:stack/SKILL.md"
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
    grep -qF "Read \`\${CLAUDE_PLUGIN_ROOT}/$rubric\` and \`references/readability-pass.md\`" "$skill/SKILL.md"
    grep -qF "\${CLAUDE_PLUGIN_ROOT}/$rubric" "skills/text:clarify/SKILL.md"
    for source_id in fofr-govuk-style-skill govuk-identify-user-needs govuk-clear-language govuk-a-to-z-style-guide; do
      grep -qF "id: $source_id" "$skill/references/sources.yaml"
    done

    test -f "$pass"
    test -f "$prompt"
    grep -qF "fork_turns=\"none\"" "$pass"
    grep -qF "Never simulate the cold read in your own context" "$pass"
    grep -qF "Cold read: skipped" "$pass"
    grep -qF "Keep-list audit" "$pass"
    grep -qF "{pr-title}" "$prompt"
    grep -qF "{pr-body}" "$prompt"
    grep -qF "STILL NEED TO KNOW" "$prompt"
    if grep -nF "git diff" "$prompt"; then exit 1; fi
    grep -qF "NEVER** delete the only statement of a keep-list item" "$practices"
    grep -qF "WRONG: Over-Trimmed Description" "$skill/references/anti-patterns.md"

    grep -qF "Keep the list to about eight bullets" "$templates"
    grep -qF "Most test plans need two to six scenarios" "$templates"
    grep -qF "or \`## Changes\` has more than about eight bullets, or the Test plan more than about six scenarios" "$checklist"
    grep -qF "A body past about 900 words is rarely read in full" "$practices"
    grep -qF "WRONG: Every Small Change Listed" "$skill/references/anti-patterns.md"
    grep -qF "## Example 4: Batch of Small Changes" "$examples"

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
    grep -qF "at most 3 changed files and at most 150 changed lines (insertions plus deletions)" "$pass"
    grep -qF "The draft has no \`## Breaking changes\` or \`## Rollout\` section." "$pass"
    grep -qF "no database migration, no feature-flag default change, and no change to a versioned artifact surface or durable public contract" "$pass"
    grep -qF "No blocking \`MISSING REQUIREMENT:\` marker was emitted." "$pass"
    grep -qF "If any condition fails, run Part 2." "$pass"
    grep -qF "Cold read: skipped (small diff: 2 files, 40 lines)" "$pass"
    grep -qF "Also skip when the host can'"'"'t launch an agent without the conversation history" "$pass"
    grep -qF "A non-interactive run is not a reason to skip: auto mode, \`--no-update\`, delegation from another skill, and headless sessions" "$pass"
    grep -qF "\`NON_INTERACTIVE=true\` is not a skip reason." "$skill/SKILL.md"
    grep -qF "Running non-interactively is not by itself a reason to skip." "$checklist"

    grep -qF "Every run, whether the cold read ran or was skipped, puts $contract" "$pass"
    grep -qF "Cold read: no changes" "$pass"
    grep -qF "at most three open questions" "$pass"
    grep -qF "record $contract for the run output" "$skill/SKILL.md"
    grep -qF "carries $contract" "$skill/SKILL.md"
    grep -qF "has $contract" "$checklist"

    grep -qF "check the draft against every section of \`references/verification-checklist.md\` except Output routing and Cold read" "$pass"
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
    if grep -qxF "## Readability pass" "$checklist"; then exit 1; fi
    if grep -qF "Removed repeated phrasing or duplicated facts" "$checklist"; then exit 1; fi

    grep -qF "**Regenerate:** The Summary says what changes in plain words, with concrete nouns" "$checklist"
    grep -qF "**Regenerate:** A migration, feature-flag default change, or breaking change in the diff appears" "$checklist"
    grep -qF "**Regenerate:** The GitHub UI Duplication Guard from Phase 3.1.5 was applied" "$checklist"
    grep -qF "\"Changes by Area\" section" "$checklist"
    grep -qF "**Regenerate:** No references to spec files" "$checklist"
    grep -qF "**Regenerate:** No AI-attribution badges" "$checklist"
    [ "$(grep -cF "Not applicable" "$checklist")" -eq 1 ]

    grep -qF "the Readability items in \`references/verification-checklist.md\`, using the fixed reader contract in Part 1 of \`references/readability-pass.md\`" "$skill/references/check-mode.md"
    grep -qF "Readability item 2 of \`references/verification-checklist.md\`" "$pass"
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

    grep -qF "**ALWAYS** name each new runtime dependency in \`## Review notes\`" "$practices"
    grep -qF "2. **New runtime dependencies**: each package, service, or other system the change needs at run time" "$templates"
    grep -qF "**ALWAYS** list each new runtime dependency the diff adds" "$gathering"
    grep -qF "Each new runtime dependency in the diff is named in \`## Review notes\`." "$checklist"
    grep -qF "| Undisclosed new endpoint, runtime dependency, feature flag, or removed code path | Important | Yes |" "$check"
    grep -qF "risks first, then new runtime dependencies, then scope boundaries" "$practices"

    grep -qF "**ALWAYS** ask whether reverting the PR would fully undo it." "$gathering"
    grep -qF "\`## Rollout\` says what a revert leaves behind" "$gathering"
    grep -qF "; or when a revert would not fully undo the change." "$templates"
    grep -qF "When a revert would not fully undo the change, say what it leaves behind" "$templates"
    grep -qF "When reverting the PR would not fully undo it, \`## Rollout\` says what a revert leaves behind." "$checklist"
    grep -qF "| The diff has a one-way effect a revert would not undo (see \`references/context-gathering.md\` §2.4 step 5)" "$check"
    grep -qF "the template section that holds rollout or risk content | Important | Yes |" "$check"
    grep -qF "separating runtime dependencies from ones used only to develop, build, or test" "$check"
    grep -qF "one-way effects a revert would not undo, as listed in \`references/context-gathering.md\` §2.4 step 5" "$check"
    grep -qF "or the change adds a runtime dependency. Order the bullets:" "$templates"
    grep -qF "**ALWAYS** say in \`## Rollout\` what a revert leaves behind when reverting the PR would not fully undo it" "$practices"

    grep -qF "3. **Deprecation period**: whether the old behavior keeps working for a while after the change ships, and until when" "$templates"
    grep -qF "There is no deprecation period:" "$templates"
    grep -qF "When the body has \`## Breaking changes\`, it says whether the old behavior keeps working through a deprecation period, and until when." "$checklist"
    grep -qF "\`## Rollout\` only when deploying takes more than a merge or a revert would not fully undo the change" "$checklist"
    grep -qF "There is no deprecation period:" "$skill/references/pr-examples.md"

    if grep -nF "blank screen" "$templates"; then exit 1; fi

    grep -qF "url: https://code.claude.com/docs/en/skills.md" "$sources"
    for source_id in github-about-templates-docs mattpocock-pr-skill addy-git-workflow-versioning egm-codex-integration; do
      grep -qF "id: $source_id" "$sources"
    done
    grep -qF "Release & Versioning section, added at upstream commit 1ffce563cf8a77c474f09b194ca93004a6f4a2b8" "$sources"
    grep -qF "elephant-goldfish-model/4ac6b173c15704339bcd654f22a16b4c30120385/docs/codex.md" "$sources"
  '

  [ "$status" -eq 0 ] || {
    echo "$output"
    false
  }
}

@test "generate-description cold read relies on the cold-reader agent to ignore loaded instruction files" {
  skill="$BATS_TEST_DIRNAME/../skills/pr:generate-description"
  grep -qF 'Codex may still load project and user-level instruction files such as `AGENTS.md`; the prompt tells the reader not to use the tools, and the cold-reader agent'"'"'s own rules tell it to ignore those files.' "$skill/references/readability-pass.md"
  grep -qF 'If your host loaded instruction files for you anyway, such as `AGENTS.md` or `CLAUDE.md` files from a project or from user settings, ignore them.' "$BATS_TEST_DIRNAME/../agents/cold-reader.md"
}

@test "generate-description base guidance uses canonical resolver contract" {
  run bash -c '
    set -euo pipefail
    cd "'"$BATS_TEST_DIRNAME"'/.."
    base_ref="skills/pr:generate-description/references/base-branch-resolution.md"

    grep -qF "Synced base/diff scope contract" "$base_ref"
    grep -qF "shared resolve-base.sh script" "$base_ref"
    grep -qF "BASE_REF" "$base_ref"
    grep -qF "BASE_BRANCH" "$base_ref"
    grep -qF "MERGE_BASE" "$base_ref"
    if grep -qF "git symbolic-ref refs/remotes/origin/HEAD" "$base_ref"; then exit 1; fi
    if grep -qF "gh pr view --json baseRefName" "$base_ref"; then exit 1; fi
  '

  [ "$status" -eq 0 ]
}

@test "generate-description PR template discovery reads default branch tree case-insensitively" {
  guide="$BATS_TEST_DIRNAME/../skills/pr:generate-description/references/context-gathering.md"
  tmp="$BATS_TEST_TMPDIR"
  awk '/^### 2\.1\.5 /{ section = 1 } section && /^   ```bash$/{ inside = 1; next } inside && /^   ```$/{ exit } inside { sub(/^   /, ""); print }' "$guide" > "$tmp/lookup.sh"
  grep -qF 'git ls-tree --full-tree "$DEFAULT_TEMPLATE_REF" docs/ .github/' "$tmp/lookup.sh"
  grep -qF '} | LC_ALL=C sort -u' "$tmp/lookup.sh"
  grep -qF '`pull_request_template.txt` files, in any letter case, in the repository root' "$guide"
  grep -qF 'files directly inside a `PULL_REQUEST_TEMPLATE/` directory, in any letter case' "$guide"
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
    if grep -rqE -- "--visual|--for-pr-create|--start-if-easy|demo-reel" "$create" "$generator"; then exit 1; fi

    grep -qF -- "[--attach <file[#alt]>]... [--no-capture]" "$create/SKILL.md"
    grep -qF -- "--attach <file[#alt]>\` -> append one image or video to \`ATTACH_SPECS\`" "$create/SKILL.md"
    grep -qF "\${CLAUDE_PLUGIN_ROOT}/scripts/pr-evidence.py" "$create/SKILL.md"
    grep -qF -- "pass \`--evidence-manifest {EVIDENCE_MANIFEST}\`" "$create/SKILL.md"
    grep -qF "before Step 5 can commit anything" "$attachments"
    grep -qF "Any rejection is a hard blocker before Step 5" "$attachments"
    grep -qF "an untracked file inside the repository, which Step 5 would otherwise commit" "$attachments"
    grep -qF "Never put a marker or a manifest path in \`{description}\`" "$attachments"
    grep -qF "the host is \`github.com\`" "$attachments"
    grep -qF "Any other failure, such as a network or authentication error, is not retried." "$creation"
    grep -qF "check that no local evidence path survived" "$creation"
    grep -qF "never rewrites an existing path" "$creation"
    grep -qF -- "auto --check-owner" "$capture"
    grep -qF "The diff touches no migration, schema, seed, or ORM configuration" "$capture"
    grep -qF "extract one frame per second" "$capture"

    grep -qF "ATTACH_ARGS+=(--attach \"\$ATTACHMENT_VALUE\")" "$creation"
    grep -qF "retrying once without attachments" "$creation"
    grep -qF "Never retry attachments after a Pull Request may exist" "$creation"
    grep -qF "matching metadata alone does not prove this invocation created it" "$creation"
    grep -qF "Evidence: {evidence-status}" "$creation"
    grep -qF "Add screenshots or videos if applicable" "$creation"

    grep -qF -- "[--no-capture]" "$generator/SKILL.md"
    grep -qF -- "[--evidence-manifest <path>]" "$generator/SKILL.md"
    grep -qF "\${CLAUDE_PLUGIN_ROOT}/scripts/pr-evidence.py" "$generator/SKILL.md"
    grep -qF "\${CLAUDE_PLUGIN_ROOT}/scripts/dev-server/detect-url.sh" "$generator/SKILL.md"
    grep -qF "Never switch branches, stash, reset, check out the base commit, or start the base version." "$capture"
    grep -qF "never run a command the branch adds or edits" "$capture"
    grep -qF "stop only the process this run started and its children" "$capture"
    grep -qF "Never plan to blur or crop a secret afterwards" "$capture"
    grep -qF "Look before you register." "$capture"
    grep -qF "| Before | After |" "$capture"
    grep -qF "keep local paths out of the body" "$capture"
    grep -qF "PR_EVIDENCE_MANIFEST: <absolute manifest path>" "$capture"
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
  assert_required_text "$capture" 'if an after image is staged and its matching before image is missing, go directly to **Before**'
  assert_required_text "$capture" "independently of local app availability"
  assert_required_text "$browse" 'write an `evidence.json` file in the same run directory'
  assert_required_text "$capture" 'read the sibling `evidence.json`'
  assert_required_text "$capture" 'entry whose `file` matches the screenshot basename'
  assert_required_text "$creation" 'with zero attachments: keep `{evidence-status}`'
}

@test "generate-description narrows tested-behavior claims to the Test plan or marks them UNVERIFIED" {
  run bash -c '
    set -euo pipefail
    cd "'"$BATS_TEST_DIRNAME"'/.."
    skill="skills/pr:generate-description"
    checklist="$skill/references/verification-checklist.md"

    grep -qF "No claim about tested or supported behavior" "$checklist"
    grep -qF "reaches past what the Test plan covers. Narrow the claim to what the Test plan covers." "$checklist"
    grep -qF "keep the claim, say in the body what the Test plan doesn'"'"'t cover, and emit \`UNVERIFIED:\` for the claim in the run output" "$checklist"
    grep -qF "or a claim about tested or supported behavior that you kept beyond what the Test plan covers" "$skill/SKILL.md"
    grep -qF "UNVERIFIED: the body says the hook works on Codex — the Test plan covers only Claude Code" "$skill/SKILL.md"
    grep -qF "id: egm-style-persona" "$skill/references/sources.yaml"
    grep -qF "elephant-goldfish-model/6efc127defc561e3a672b3d155b8216255a10e25/agents/style.md" "$skill/references/sources.yaml"
  '

  [ "$status" -eq 0 ] || {
    echo "$output"
    false
  }
}

@test "description risk line uses the committed layer and the default branch policy" {
  skill="$BATS_TEST_DIRNAME/../skills/pr:generate-description"
  script="$skill/scripts/risk-line.py"
  assert_required_text "$skill/assets/section-templates.md" "place it first as a standalone line under this heading, even when it is the only review note"
  assert_required_text "$skill/SKILL.md" 'the body contains exactly one plain line starting `Risk:`'
  assert_required_text "$skill/references/verification-checklist.md" 'only when it contains the deterministic `Risk:` line'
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
