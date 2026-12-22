#!/usr/bin/env bats
#
# scripts/report-dir.sh decides where default reports go: the Conductor workspace's
# Git-ignored .context/ directory, or the project root everywhere else.

load 'test_helper/common'

setup() {
  HELPER="$BATS_TEST_DIRNAME/../scripts/report-dir.sh"
  REPO="$BATS_TEST_TMPDIR/repo"
  mkdir -p "$REPO/src"
  init_empty_test_git_repo "$REPO"
  REPO="$(cd "$REPO" && pwd -P)"
  printf '.context/\n' > "$REPO/.gitignore"
  unset CONDUCTOR_WORKSPACE_PATH
}

@test "Conductor workspace with an ignored .context returns .context and keeps reports out of git status" {
  cd "$REPO/src"
  CONDUCTOR_WORKSPACE_PATH="$REPO" run "$HELPER" < /dev/null
  [ "$status" -eq 0 ]
  [ "$output" = "$REPO/.context" ]
  [ -d "$REPO/.context" ]

  printf '# Review\n' > "$output/REVIEW_OVERVIEW.md"
  run git -C "$REPO" status --porcelain --untracked-files=all
  [ "$status" -eq 0 ]
  [[ "$output" != *REVIEW_OVERVIEW.md* ]] || false
}

@test "an unset workspace variable returns the project root" {
  cd "$REPO/src"
  run "$HELPER" < /dev/null
  [ "$status" -eq 0 ]
  [ "$output" = "$REPO" ]
  [ ! -e "$REPO/.context" ]
}

@test "all PR review report stems keep Markdown and HTML out of Conductor git status" {
  cd "$REPO"
  git add .gitignore
  git -c user.name=Test -c user.email=test@example.com commit -qm "Ignore workspace artifacts"

  for stem in PRODUCT_REVIEW_OVERVIEW GITHUB_PR_REVIEW_OVERVIEW GITHUB_STACK_REVIEW_OVERVIEW \
    GITHUB_REVIEW_REPLY_PLAN CONVENTION_REVIEW_OVERVIEW OVERENGINEERING_REVIEW_OVERVIEW COPY_REVIEW_OVERVIEW; do
    run "$HELPER" --files "$stem.md" "$stem.html"
    [ "$status" -eq 0 ]
    [ "$output" = "$REPO" ]

    CONDUCTOR_WORKSPACE_PATH="$REPO" run "$HELPER" --files "$stem.md" "$stem.html"
    [ "$status" -eq 0 ]
    [ "$output" = "$REPO/.context" ]
    touch "$output/$stem.md" "$output/$stem.html"
  done

  run git status --porcelain --untracked-files=all
  [ "$status" -eq 0 ]
  [ -z "$output" ]
}

@test "validates the requested report paths independently of the code review report" {
  mkdir "$REPO/.context"
  ln -s "$REPO/.gitignore" "$REPO/.context/REVIEW_OVERVIEW.md"
  cd "$REPO"
  export CONDUCTOR_WORKSPACE_PATH="$REPO"
  run "$HELPER" --files GITHUB_REVIEW_REPLY_PLAN.md GITHUB_REVIEW_REPLY_PLAN.html
  [ "$status" -eq 0 ]

  ln -s "$REPO/.gitignore" "$REPO/.context/GITHUB_REVIEW_REPLY_PLAN.html"
  run "$HELPER" --files GITHUB_REVIEW_REPLY_PLAN.md GITHUB_REVIEW_REPLY_PLAN.html
  [ "$status" -eq 1 ]
  [[ "$output" == *"Unsafe report path:"*"GITHUB_REVIEW_REPLY_PLAN.html"* ]] || false
}

@test "an empty workspace variable returns the project root" {
  cd "$REPO"
  CONDUCTOR_WORKSPACE_PATH="" run "$HELPER" < /dev/null
  [ "$status" -eq 0 ]
  [ "$output" = "$REPO" ]
}

@test "a .context that Git does not ignore returns the project root" {
  : > "$REPO/.gitignore"
  cd "$REPO"
  CONDUCTOR_WORKSPACE_PATH="$REPO" run "$HELPER" < /dev/null
  [ "$status" -eq 0 ]
  [ "$output" = "$REPO" ]
  [ ! -e "$REPO/.context" ]
}

@test "rejects an unsafe report path when Conductor falls back to the project root" {
  : > "$REPO/.gitignore"
  ln -s "$REPO/.gitignore" "$REPO/GITHUB_REVIEW_REPLY_PLAN.md"
  cd "$REPO"
  CONDUCTOR_WORKSPACE_PATH="$REPO" run "$HELPER" --files GITHUB_REVIEW_REPLY_PLAN.md GITHUB_REVIEW_REPLY_PLAN.html
  [ "$status" -eq 1 ]
  [[ "$output" == *"Unsafe report path:"*"GITHUB_REVIEW_REPLY_PLAN.md"* ]] || false
}

@test "a checkout other than the workspace returns its own project root" {
  OTHER="$BATS_TEST_TMPDIR/other"
  mkdir -p "$OTHER"
  cd "$REPO"
  CONDUCTOR_WORKSPACE_PATH="$OTHER" run "$HELPER" < /dev/null
  [ "$status" -eq 0 ]
  [ "$output" = "$REPO" ]
}

@test "a symlinked .context returns the project root" {
  mkdir -p "$BATS_TEST_TMPDIR/elsewhere"
  ln -s "$BATS_TEST_TMPDIR/elsewhere" "$REPO/.context"
  cd "$REPO"
  CONDUCTOR_WORKSPACE_PATH="$REPO" run "$HELPER" < /dev/null
  [ "$status" -eq 0 ]
  [ "$output" = "$REPO" ]
}

@test "a symlinked report inside ignored .context blocks automatic use" {
  mkdir "$REPO/.context"
  ln -s "$REPO/.gitignore" "$REPO/.context/REVIEW_OVERVIEW.md"
  cd "$REPO"
  CONDUCTOR_WORKSPACE_PATH="$REPO" run "$HELPER" < /dev/null
  [ "$status" -eq 1 ]
  [[ "$output" == *"Unsafe report path:"* ]] || false
}

@test "a tracked report inside ignored .context blocks automatic use" {
  mkdir "$REPO/.context"
  printf '# Review\n' > "$REPO/.context/REVIEW_OVERVIEW.html"
  git -C "$REPO" add -f -- .context/REVIEW_OVERVIEW.html
  cd "$REPO"
  CONDUCTOR_WORKSPACE_PATH="$REPO" run "$HELPER" < /dev/null
  [ "$status" -eq 1 ]
  [[ "$output" == *"Unsafe report path:"* ]] || false
}

@test "QA and audit output files stay out of git status in Conductor" {
  git -C "$REPO" add .gitignore
  git -C "$REPO" commit -qm "Ignore .context"
  cd "$REPO/src"
  names=(
    QA_REPORT.md QA_REPORT.html QA_BASELINE.json
    REFACTOR_OPPORTUNITIES_OVERVIEW.md REFACTOR_OPPORTUNITIES_OVERVIEW.html
    CODEBASE_WEAKNESS_REPORT.md CODEBASE_WEAKNESS_REPORT.html
    OUTSIDE_VIEW_REPORT.md OUTSIDE_VIEW_REPORT.html
    AGENT_NATIVE_AUDIT.md AGENT_NATIVE_AUDIT.html
    DEPENDENCY_AUDIT.md DEPENDENCY_AUDIT.html
    DOC_REVIEW.md DOC_REVIEW.html
    PRODUCT_AUDIT_OVERVIEW.md PRODUCT_AUDIT_OVERVIEW.html
    REBUILD_ASSESSMENT.md
    INVESTIGATION_FINDINGS.md
  )
  CONDUCTOR_WORKSPACE_PATH="$REPO" run "$HELPER" --files "${names[@]}"
  [ "$status" -eq 0 ]
  [ "$output" = "$REPO/.context" ]
  for name in "${names[@]}"; do
    touch "$output/$name"
  done
  run git status --porcelain --untracked-files=all
  [ "$status" -eq 0 ]
  [ -z "$output" ]
}

@test "named outputs use the project root outside Conductor" {
  cd "$REPO/src"
  run "$HELPER" --files QA_BASELINE.json QA_REPORT.md
  [ "$status" -eq 0 ]
  [ "$output" = "$REPO" ]
}

@test "named outputs validate the requested files before returning .context" {
  mkdir "$REPO/.context"
  ln -s "$REPO/.gitignore" "$REPO/.context/QA_BASELINE.json"
  cd "$REPO"
  CONDUCTOR_WORKSPACE_PATH="$REPO" run "$HELPER" --files QA_REPORT.md QA_BASELINE.json
  [ "$status" -eq 1 ]
  [ "$output" = "Unsafe report path: $REPO/.context/QA_BASELINE.json" ]
}

@test "find reads a prior baseline from either location and chooses the newer copy" {
  cd "$REPO/src"
  run "$HELPER" --find QA_BASELINE.json
  [ "$status" -eq 0 ]
  [ -z "$output" ]
  [ ! -e "$REPO/.context" ]

  touch -t 202501010100 "$REPO/QA_BASELINE.json"
  CONDUCTOR_WORKSPACE_PATH="$REPO" run "$HELPER" --find QA_BASELINE.json
  [ "$status" -eq 0 ]
  [ "$output" = "$REPO/QA_BASELINE.json" ]

  mkdir "$REPO/.context"
  touch -t 202501010200 "$REPO/.context/QA_BASELINE.json"
  run "$HELPER" --find QA_BASELINE.json
  [ "$status" -eq 0 ]
  [ "$output" = "$REPO/.context/QA_BASELINE.json" ]

  touch -t 202501010300 "$REPO/QA_BASELINE.json"
  CONDUCTOR_WORKSPACE_PATH="$REPO" run "$HELPER" --find QA_BASELINE.json
  [ "$status" -eq 0 ]
  [ "$output" = "$REPO/QA_BASELINE.json" ]
}

@test "find ignores symlinks and accepts only report basenames" {
  mkdir "$REPO/.context"
  touch "$REPO/QA_BASELINE.json"
  ln -s "$REPO/QA_BASELINE.json" "$REPO/.context/QA_BASELINE.json"
  cd "$REPO"
  run "$HELPER" --find QA_BASELINE.json
  [ "$status" -eq 0 ]
  [ "$output" = "$REPO/QA_BASELINE.json" ]
  run "$HELPER" --find ../QA_BASELINE.json
  [ "$status" -eq 2 ]
}

@test "outside a Git repository returns the current directory" {
  PLAIN="$BATS_TEST_TMPDIR/plain"
  mkdir -p "$PLAIN"
  PLAIN="$(cd "$PLAIN" && pwd -P)"
  cd "$PLAIN"
  CONDUCTOR_WORKSPACE_PATH="$PLAIN" GIT_CEILING_DIRECTORIES="$BATS_TEST_TMPDIR" run "$HELPER" < /dev/null
  [ "$status" -eq 0 ]
  [ "$output" = "$PLAIN" ]
}

@test "rejects filenames with a directory component" {
  run "$HELPER" --files ../REVIEW_OVERVIEW.md < /dev/null
  [ "$status" -eq 2 ]
  [[ "$output" == *"Usage: report-dir.sh"* ]] || false
}
