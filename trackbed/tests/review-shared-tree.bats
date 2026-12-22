#!/usr/bin/env bats

load 'test_helper/common'
bats_require_minimum_version 1.5.0

setup() {
  REPO_DIR="$(cd "$BATS_TEST_DIRNAME/.." && pwd)"
  FINGERPRINT="$REPO_DIR/scripts/review-tree-fingerprint.sh"
  SKILL="$REPO_DIR/skills/pr:code-review/SKILL.md"
  DISCIPLINE="$REPO_DIR/skills/pr:code-review/references/review-discipline.md"
  TEAM_MODE="$REPO_DIR/skills/pr:code-review/references/team-mode.md"
  TEMPLATE="$REPO_DIR/skills/pr:code-review/references/output-template.md"
  PRODUCT_SKILL="$REPO_DIR/skills/pr:product-review/SKILL.md"
  SHARED_TREE="$REPO_DIR/shared/pr-review/references/shared-working-tree.md"
  PRODUCT_TEAM_MODE="$REPO_DIR/skills/pr:product-review/references/team-mode.md"
  PRODUCT_TEMPLATE="$REPO_DIR/skills/pr:product-review/assets/product-review-report-format.md"
  TMP_DIR="$(mktemp -d)"
  BASELINE="$TMP_DIR/baseline"
  WORK="$TMP_DIR/work"
  init_test_git_repo "$WORK"
  cd "$WORK"
}

teardown() {
  if [ -n "$TMP_DIR" ] && [ -d "$TMP_DIR" ]; then
    rm -rf "$TMP_DIR"
  fi
}

@test "fingerprint reports a clean tree with HEAD metadata" {
  run "$FINGERPRINT"

  [ "$status" -eq 0 ]
  [ "$output" = $'@head\t'"$(git rev-parse HEAD)" ]
}

@test "fingerprint compares a SHA-256 repository manifest" {
  local sha_repo="$TMP_DIR/sha256"
  init_empty_test_git_repo "$sha_repo" --object-format=sha256
  git -C "$sha_repo" commit --allow-empty -m "initial" > /dev/null
  cd "$sha_repo"
  "$FINGERPRINT" capture > "$BASELINE"

  run "$FINGERPRINT" compare "$BASELINE"

  [ "$status" -eq 0 ]
  [ -z "$output" ]
}

@test "fingerprint resolves its helper when CDPATH is set" {
  ln -s "$REPO_DIR/scripts" "$WORK/helpers"

  run env CDPATH=. helpers/review-tree-fingerprint.sh capture

  [ "$status" -eq 0 ]
  [ "${lines[0]}" = $'@head\t'"$(git rev-parse HEAD)" ]
}

@test "fingerprint is stable at one commit and changes across clean commits and branches" {
  local initial_branch initial_manifest advanced_manifest
  initial_branch="$(git branch --show-current)"
  initial_manifest="$("$FINGERPRINT")"

  [ "$("$FINGERPRINT")" = "$initial_manifest" ]

  git switch -c other-clean-branch > /dev/null
  git commit --allow-empty -m "advance clean branch" > /dev/null
  advanced_manifest="$("$FINGERPRINT")"

  [ "$advanced_manifest" = $'@head\t'"$(git rev-parse HEAD)" ]
  [ "$advanced_manifest" != "$initial_manifest" ]

  git switch "$initial_branch" > /dev/null
  [ "$("$FINGERPRINT")" = "$initial_manifest" ]
}

@test "fingerprint stays stable when TMPDIR is inside the worktree" {
  local first_manifest second_manifest

  first_manifest="$(TMPDIR="$WORK" "$FINGERPRINT")"
  second_manifest="$(TMPDIR="$WORK" "$FINGERPRINT")"

  [ "$first_manifest" = "$second_manifest" ]
  [ "$first_manifest" = $'@head\t'"$(git rev-parse HEAD)" ]
}

@test "fingerprint fails rather than spanning a moving HEAD" {
  local fake_bin real_git
  fake_bin="$TMP_DIR/bin"
  real_git="$(command -v git)"
  mkdir -p "$fake_bin"
  cat > "$fake_bin/git" << 'EOF'
#!/usr/bin/env bash
set -euo pipefail
if [ "${1-}" = "ls-files" ] && [ "${2-}" = "--others" ]; then
  "$REAL_GIT" commit --allow-empty -m "move head during capture" > /dev/null
fi
exec "$REAL_GIT" "$@"
EOF
  chmod +x "$fake_bin/git"

  run env REAL_GIT="$real_git" PATH="$fake_bin:$PATH" "$FINGERPRINT"

  [ "$status" -eq 1 ]
  [[ "$output" == *"HEAD changed during manifest capture"* ]] || false
  [[ "$output" != *$'@head\t'* ]] || false
}

@test "fingerprint fails without metadata when either path collection command fails" {
  local failing_command fake_bin real_git
  "$FINGERPRINT" capture > "$BASELINE"
  fake_bin="$TMP_DIR/bin"
  real_git="$(command -v git)"
  mkdir -p "$fake_bin"
  cat > "$fake_bin/git" << 'EOF'
#!/usr/bin/env bash
set -euo pipefail
if [ "${1-}" = "$FAIL_COMMAND" ]; then
  exit 23
fi
exec "$REAL_GIT" "$@"
EOF
  chmod +x "$fake_bin/git"

  for failing_command in diff ls-files; do
    run env FAIL_COMMAND="$failing_command" REAL_GIT="$real_git" PATH="$fake_bin:$PATH" "$FINGERPRINT"

    [ "$status" -eq 1 ]
    [[ "$output" == *"could not capture working-tree paths"* ]] || false
    [[ "$output" != *$'@head\t'* ]] || false

    run env FAIL_COMMAND="$failing_command" REAL_GIT="$real_git" PATH="$fake_bin:$PATH" "$FINGERPRINT" compare "$BASELINE"

    [ "$status" -eq 2 ]
    [ "$output" = "review-tree-fingerprint.sh: could not capture working-tree paths" ]
  done
}

@test "fingerprint detects a mutated tracked file" {
  local before
  before="$("$FINGERPRINT")"
  printf 'mutated by a reviewer\n' >> tracked.txt

  run "$FINGERPRINT"

  [ "$status" -eq 0 ]
  [ "$output" != "$before" ]
  [[ "$output" == *"tracked.txt"* ]] || false
}

@test "fingerprint detects a file created during the review" {
  printf 'new\n' > added.txt

  run "$FINGERPRINT"

  [ "$status" -eq 0 ]
  [[ "$output" == *"added.txt"* ]] || false
}

@test "fingerprint describes an untracked symlink without confusing metadata and paths" {
  ln -s tracked.txt linked.txt

  run "$FINGERPRINT"

  [ "$status" -eq 0 ]
  [[ "$output" == $'@head\t'"$(git rev-parse HEAD)"$'\n'* ]] || false
  [[ "$output" == *$'symlink:tracked.txt\tlinked.txt'* ]] || false
}

@test "fingerprint marks a deleted tracked file as absent" {
  rm tracked.txt

  run "$FINGERPRINT"

  [ "$status" -eq 0 ]
  [[ "$output" == *"absent"$'\t'"tracked.txt"* ]] || false
}

@test "fingerprint ignores build output and other ignored paths" {
  printf 'dist/\n' > .gitignore
  git add .gitignore
  git commit -m "ignore dist" > /dev/null
  mkdir dist
  printf 'bundle\n' > dist/app.js

  run "$FINGERPRINT"

  [ "$status" -eq 0 ]
  [ "$output" = $'@head\t'"$(git rev-parse HEAD)" ]
}

@test "fingerprint output is stable across invocation directories" {
  printf 'staged\n' > added.txt
  mkdir -p nested
  local from_root from_nested
  from_root="$("$FINGERPRINT")"
  from_nested="$(cd nested && "$FINGERPRINT")"

  [ "$from_root" = "$from_nested" ]
  [[ "$from_root" == *"added.txt"* ]] || false
}

@test "fingerprint rejects unknown arguments and non-repository directories" {
  run "$FINGERPRINT" --digest
  [ "$status" -eq 2 ]
  [[ "$output" == *"unknown argument"* ]] || false

  cd "$TMP_DIR"
  mkdir -p outside
  cd outside
  run "$FINGERPRINT"
  [ "$status" -eq 1 ]
  [[ "$output" == *"not inside a git working tree"* ]] || false
}

@test "explicit capture preserves the default manifest and comparison reports an unchanged tree" {
  "$FINGERPRINT" capture > "$BASELINE"
  [ "$(cat "$BASELINE")" = "$("$FINGERPRINT")" ]

  run "$FINGERPRINT" compare "$BASELINE"
  [ "$status" -eq 0 ]
  [ -z "$output" ]
}

@test "comparison reports changed, removed, and new path records" {
  printf 'first\n' >> tracked.txt
  printf 'old\n' > 'removed file.txt'
  "$FINGERPRINT" capture > "$BASELINE"
  printf 'second\n' >> tracked.txt
  rm 'removed file.txt'
  printf 'new\n' > 'new file.txt'

  run --separate-stderr "$FINGERPRINT" compare "$BASELINE"
  [ "$status" -eq 1 ]
  [ -z "$stderr" ]
  [[ "$output" == *$'\ttracked.txt'* ]] || false
  [[ "$output" == *$'\tremoved file.txt'* ]] || false
  [[ "$output" == *$'\tnew file.txt'* ]] || false
  [[ "$output" != *$'@head\t'* ]] || false
}

@test "comparison discards a stale HEAD before diffing paths" {
  "$FINGERPRINT" capture > "$BASELINE"
  git commit --allow-empty -m "advance HEAD" > /dev/null
  printf 'new\n' > changed.txt

  run --separate-stderr "$FINGERPRINT" compare "$BASELINE"
  [ "$status" -eq 3 ]
  [ -z "$output" ]
  [ "$stderr" = "review-tree-fingerprint.sh: HEAD changed since manifest capture" ]
}

@test "comparison refuses missing, misplaced, malformed, and duplicate HEAD records" {
  local before invalid
  before="$("$FINGERPRINT" capture)"
  for invalid in "" $'absent\tfile\n'"$before" $'@head\tbad' "$before"$'\n'"$before"; do
    printf '%s\n' "$invalid" > "$BASELINE"
    run "$FINGERPRINT" compare "$BASELINE"
    [ "$status" -eq 2 ]
    [ "$output" = "review-tree-fingerprint.sh: missing, duplicate, or malformed HEAD metadata" ]
  done
}

@test "comparison distinguishes an unavailable baseline or failed diff from changed records" {
  local fake_bin
  run "$FINGERPRINT" compare "$BASELINE"
  [ "$status" -eq 2 ]

  "$FINGERPRINT" capture > "$BASELINE"
  fake_bin="$TMP_DIR/bin"
  mkdir "$fake_bin"
  cat > "$fake_bin/diff" << 'EOF'
#!/usr/bin/env bash
exit 127
EOF
  chmod +x "$fake_bin/diff"
  run --separate-stderr env PATH="$fake_bin:$PATH" "$FINGERPRINT" compare "$BASELINE"
  [ "$status" -eq 2 ]
  [ -z "$output" ]
  [ "$stderr" = "review-tree-fingerprint.sh: diff failed (exit 127)" ]
}

@test "the shared reference keeps the reviewer and mutation rules together" {
  grep -qF "**Every spawned reviewer is read-only.**" "$SHARED_TREE"
  grep -qF 'Put scratch files in a fresh `mktemp -d` directory outside the repository' "$SHARED_TREE"
  grep -qF 'Keep screenshots, recordings, and traces in the browser tool' "$SHARED_TREE"
  grep -qF 'one `@head<TAB><commit>` record' "$SHARED_TREE"
  grep -qF '`"$TREE_FINGERPRINT" capture > "$TREE_MANIFEST_FILE"`' "$SHARED_TREE"
  grep -qF '`"$TREE_FINGERPRINT" compare "$TREE_MANIFEST_FILE"`' "$SHARED_TREE"
  grep -qF 'drop every finding that no longer reproduces' "$SHARED_TREE"
  grep -qF 'Name the paths in `## Coverage Status`' "$SHARED_TREE"
  grep -qF 'Leave the files as they are.' "$SHARED_TREE"
  grep -qF 'If the mutated paths cover most of the review scope, stop without writing `REPORT_NAME`' "$SHARED_TREE"
  grep -qF 'Discard the entire finding batch, stop without writing `REPORT_NAME`' "$SHARED_TREE"
}

@test "both review skills pass the shared rules and invoke capture and compare" {
  local skill
  for skill in "$SKILL" "$PRODUCT_SKILL"; do
    grep -qF 'Read `${CLAUDE_PLUGIN_ROOT}/shared/pr-review/references/shared-working-tree.md`' "$skill"
    grep -qiE 'pass the shared working-tree reference.*`Reviewer rules`.*to each reviewer' "$skill"
    grep -qF 'follow `Capture the baseline` in the shared working-tree reference' "$skill"
    grep -qF 'follow `Compare with the baseline` in the shared working-tree reference' "$skill"
  done
  grep -qF '`REPORT_NAME=REVIEW_OVERVIEW.md`' "$SKILL"
  grep -qF '`REPORT_NAME=PRODUCT_REVIEW_OVERVIEW.md`' "$PRODUCT_SKILL"
  ! grep -qF '## Shared working tree' "$DISCIPLINE" || false
  [ ! -e "$REPO_DIR/skills/pr:product-review/references/shared-working-tree.md" ]
}

@test "both Team Modes reuse the shared capture and integrity checks" {
  local mode
  for mode in "$TEAM_MODE" "$PRODUCT_TEAM_MODE"; do
    grep -qF '`Reviewer rules` to every teammate verbatim' "$mode"
    grep -qF 'follow `Capture the baseline` in the shared working-tree reference' "$mode"
    grep -qF '`Compare with the baseline` in the shared working-tree reference' "$mode"
    grep -qF "Use the same baseline for both checks" "$mode"
  done
}

@test "output template can report a mutated working tree" {
  grep -qF "Working tree mutated during review:" "$TEMPLATE"
  grep -qF "or the working tree changed during the review" "$TEMPLATE"
}

@test "product review report formats can report a mutated working tree" {
  grep -qF "Working tree mutated during audit:" "$PRODUCT_TEMPLATE"
  grep -qF "Working tree mutated during audit:" "$PRODUCT_TEAM_MODE"
}

@test "every reviewer agent launched by product review is read-only" {
  local agents=(
    ux-reviewer
    product-reviewer
    visual-reviewer
    a11y-auditor
    pr-relevance-validator
  )
  local agent path

  for agent in "${agents[@]}"; do
    path="$REPO_DIR/agents/$agent.md"
    test -f "$path"
    if ! grep -qEi "read-only agent|do not edit files|never edit files" "$path"; then
      printf 'missing read-only mandate: %s\n' "$path" >&2
      return 1
    fi
  done
}

@test "every reviewer agent launched by code review is read-only" {
  local agents=(
    code-reviewer
    cleanup-reviewer
    silent-failure-hunter
    deslop-reviewer
    pr-test-analyzer
    comment-analyzer
    type-design-analyzer
    architecture-strategist
    performance-oracle
    requirements-reviewer
    security-reviewer
    pr-relevance-validator
  )
  local agent path

  for agent in "${agents[@]}"; do
    path="$REPO_DIR/agents/$agent.md"
    test -f "$path"
    if ! grep -qEi "read-only agent|do not edit files|never edit files" "$path"; then
      printf 'missing read-only mandate: %s\n' "$path" >&2
      return 1
    fi
  done
}

@test "every agent except the design iterator withholds file-writing tools" {
  local path name frontmatter tools

  for path in "$REPO_DIR"/agents/*.md; do
    name="$(basename "$path" .md)"
    [ "$name" = "design-iterator" ] && continue
    frontmatter="$(awk 'NR == 1 { next } /^---$/ { exit } { print }' "$path")"
    if ! grep -qxF 'disallowedTools: Write, Edit, NotebookEdit' <<< "$frontmatter"; then
      printf 'agent can write files: %s\n' "$path" >&2
      return 1
    fi
    # An allowlist also keeps skill, MCP and subagent definitions out of the
    # reviewer's starting context, which a deny-list leaves in.
    tools='tools: Read, Grep, Glob, Bash'
    [ "$name" = "cold-reader" ] && tools='tools: Read, Grep, Glob'
    if ! grep -qxF "$tools" <<< "$frontmatter"; then
      printf 'agent lacks the tool allowlist "%s": %s\n' "$tools" "$path" >&2
      return 1
    fi
    if ! grep -qF '**Read-only agent' "$path"; then
      printf 'missing read-only mandate: %s\n' "$path" >&2
      return 1
    fi
  done
}

@test "comment analyzer judges value by what would make a comment change" {
  local agent="$REPO_DIR/agents/comment-analyzer.md"
  grep -qF 'Ask what would make the comment change' "$agent"
  grep -qF 'If only a change to the code beside it would change the comment and a careful read of that code already shows what the comment says, recommend removal, even when phrased as a reason.' "$agent"
  grep -qF "Docstrings that state a function's contract and the non-obvious insight that step 2 asks for are not removal candidates." "$agent"
  grep -qF 'Removal remains an advisory suggestion, never an instruction to edit.' "$agent"
  grep -qF 'Keep a comment when a fact outside the code would change it' "$agent"
  grep -qF "another system's behavior, a business rule, or a measured result" "$agent"
  grep -qF 'Keep a comment explaining a workaround for a problem elsewhere in the codebase while that problem exists.' "$agent"
  grep -qF 'Ask it to name the underlying problem so the comment and workaround can be removed together when the problem is fixed.' "$agent"
  grep -qF 'Complex algorithms have explanations only when a careful read of the code cannot recover the insight' "$agent"
}
