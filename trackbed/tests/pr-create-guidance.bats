#!/usr/bin/env bats

load 'test_helper/common'

bats_require_minimum_version 1.5.0

extract_commit_and_include_block() {
  python3 - "$1" "$2" << 'PY'
import pathlib
import sys

source = pathlib.Path(sys.argv[1]).read_text()
section = source.split('#### If "Commit and include"', 1)[1]
block = section.split("```bash", 1)[1].split("```", 1)[0].strip()
pathlib.Path(sys.argv[2]).write_text(f"{block}\n")
PY
}

init_single_commit_fixture() {
  repo="$BATS_TEST_TMPDIR/repo"
  recreate_helper="$BATS_TEST_DIRNAME/../skills/git:recreate-commits/scripts/recreate.sh"
  MESSAGE_FILE="$BATS_TEST_TMPDIR/message with spaces.txt"
  init_test_git_repo "$repo"
  cd "$repo"
  RESET_POINT=$(git rev-parse HEAD)
  git checkout -q -b feature
  printf 'Add the feature in one step\n\nExplain why the feature exists.\n' > "$MESSAGE_FILE"
}

file_mode() {
  if [ "$(uname -s)" = "Darwin" ]; then
    stat -f '%Lp' "$1"
  else
    stat -c '%a' "$1"
  fi
}

@test "pr-create owns lease-protected remote publication" {
  cd "$BATS_TEST_DIRNAME/.."
  create="skills/pr:create/SKILL.md"
  branch="skills/pr:create/references/branch-and-platform-handling.md"
  confirmation="skills/pr:create/references/confirmation-and-creation.md"
  recreate="skills/git:recreate-commits/SKILL.md"
  description="skills/pr:generate-description/SKILL.md"

  assert_required_text "$create" "disable-model-invocation: false"
  assert_required_text "$recreate" "disable-model-invocation: false"
  assert_required_text "$description" "disable-model-invocation: false"
  assert_required_text "$recreate" "### Model Invocation Contract"
  assert_required_text "$create" "### Model Invocation Contract"
  assert_concepts "$create" "Model Invocation Contract" "no other parent" "authorize" "routing only" "preserve every|keep every" "never publish outside|do not publish outside"
  assert_concepts "$recreate" "Model Invocation Contract" "trackbed:pr:create" "--require-unstacked --no-push" "backup ref" "no other parent" "authorize"
  assert_concepts "$recreate" "Model Invocation Contract" "outside that exact|except in that exact" "trackbed:pr:create" "never invent|do not invent" "--authorize-history-rewrite"
  assert_required_text "$recreate" "The model must never invent \`--force-backup\`"
  assert_concepts "$recreate" "Model Invocation Contract" "never invent \`--force-backup\`|not invent \`--force-backup\`" "--backup-ref" "only with the exact|only the exact" "trackbed:pr:create" "not authorization|never authorization"
  assert_required_text "$description" "Every model-initiated invocation must include \`--no-update\`"
  assert_required_text "$create" "args: \"--base {base-source-ref} --base-commit {base-ref} --backup-ref {recreate-backup-ref} --require-unstacked --no-push\""
  invocation='skill: "trackbed:git:recreate-commits", args:'
  assert_text_count "$create" "$invocation" 5
  assert_text_count "$create" '--base {base-source-ref} --base-commit {base-ref}' 5 "$invocation"
  assert_text_count "$create" '--backup-ref {recreate-backup-ref}' 5 "$invocation"
  assert_text_count "$create" '--require-unstacked --no-push' 5 "$invocation"
  assert_text_count "$create" '--manual ' 2 "$invocation"
  assert_text_count "$create" '--authorize-history-rewrite' 2 "$invocation"
  assert_text_count "$create" '--after {observed-origin-oid}' 1 "$invocation"
  assert_absent_text "$create" "args: \"--no-push\""
  assert_required_text "$create" "Always pass \`--no-update --base {base-source-ref} --base-commit {base-ref}\`, and never \`--manual\`"
  assert_concepts "$branch" "Already on a feature branch" "do not push|never push" "upstream configuration"
  assert_absent_text "$branch" "git push -u origin \$(git branch --show-current)"
  assert_text_count "$confirmation" 'FINAL_STACK_RESOLVED=' 3
  assert_text_order "$confirmation" 'FINAL_STACK_RESOLVED=' 'git push --no-follow-tags'
  assert_text_order "$confirmation" 'FINAL_STACK_RESOLVED=' 'git push --force-with-lease="{rollback-origin-ref}:"' 2
  assert_text_order "$confirmation" 'FINAL_STACK_RESOLVED=' 'env GH_PROMPT_DISABLED=1 gh pr create' 3
  assert_required_text "$confirmation" "[ \"\$STACK_MEMBERSHIP\" = none ]"
  assert_required_text "$confirmation" "The branch joined a local or server-side stack before the fast-forward push"
  assert_required_text "$confirmation" "The branch joined a local or server-side stack before the fresh push"
  assert_required_text "$confirmation" "The branch joined a local or server-side stack before Pull Request creation"
  assert_required_text "$confirmation" "If an open Pull Request appeared after Step 3.5"
  assert_required_text "$confirmation" "--force-with-lease=\"refs/heads/{feature-branch}:{observed-origin-oid}\""
  assert_required_text "$confirmation" "--no-follow-tags"
  assert_required_text "$confirmation" "-- \"\$ORIGIN_PUSH_URL\" \"{publication-commit}:refs/heads/{feature-branch}\""
  assert_required_text "$confirmation" "{origin-push-url-assignment}"
  assert_absent_text "$confirmation" "\"{origin-push-url}\""
  assert_absent_text "$confirmation" "-u origin \"HEAD:refs/heads/{feature-branch}\""
  assert_concepts "$confirmation" "Fresh remote publication" "authentication failure" "hard blocker" "never a reason to wait|not a reason to wait|never wait" "terminal input"
  assert_absent_text "$confirmation" "--force-with-lease=\"{rollback-origin-ref}:{rollback-origin-oid}\""
  assert_concepts "$confirmation" "OID-leased publication" "exact lease" "reject every|refuse every" "after classification" "strict-ancestor" "cannot use the force|never uses the force" "remote-only work"
  assert_required_text "$recreate" "[--require-unstacked] [--no-push] [--authorize-history-rewrite]"
  assert_concepts "$recreate" "Conductor workspaces" "--no-push" "do not run any push|never run any push|run no push" "delegated" "POTENTIAL CONCERNS"
  assert_required_text docs/shipping.md "Automatic stack-wide rewriting additionally requires \`--authorize-history-rewrite\`"
  assert_concepts docs/shipping.md "Rewriting History" "--authorize-history-rewrite" "--manual" "separate interactive confirmations|separate confirmations" "full stack|whole stack"
  assert_required_text "$create" "\${CLAUDE_PLUGIN_ROOT}/scripts/resolve-stack-membership.sh"
  assert_required_text "$create" "trackbed:pr:create does not publish stacked branches; use trackbed:pr:stack instead."
  assert_absent_text "$create" "leaves any stacked rewrite to the nested skill"
  assert_absent_text "$recreate" "\`--auto\` alone is not authorization"

  assert_required_contracts_registered \
    pr-create-description-generation-contract \
    pr-create-history-rewrite-authorization \
    pr-create-stack-publication-boundary \
    pr-create-deferred-upstream-contract \
    pr-create-absence-lease-contract \
    pr-create-origin-push-url-helper \
    push-endpoint-helper \
    pr-create-push-failure-rollback \
    pr-create-remote-absence-contract \
    pr-create-preflight-helper \
    recreate-commits-deferred-push-contract \
    pr-generate-description-subskill-contract \
    recreate-commits-push-target-helper \
    recreate-commits-retry-safe-backup \
    resolve-base-pinned-commit-contract \
    verify-rewrite-state-helper

}

@test "recreate-commits auto mode stays within the protected unstacked boundary" {
  run bash -c '
    set -e
    cd "'"$BATS_TEST_DIRNAME"'/.."
    recreate="skills/git:recreate-commits/SKILL.md"
    helper="skills/git:recreate-commits/scripts/recreate.sh"

    assert_concepts "$recreate" "^Steps" "IN_STACK=true" "neither \`--manual\` nor \`--authorize-history-rewrite\`|neither \`--authorize-history-rewrite\` nor \`--manual\`" "stop before the reset|stop before resetting" "only the current unstacked branch"
    assert_concepts "$recreate" "^Steps" "REQUIRE_UNSTACKED=true" "--no-push" "trackbed:pr:create" "skip this initial resolution" "IN_STACK=false" "already rejected stacked branches"
    assert_concepts "$recreate" "Conductor workspaces" "--require-unstacked" "only when" "REQUIRE_UNSTACKED=true" "state drift" "stop before the reset|stop before resetting" "even in auto mode" "do not reinterpret|never reinterpret"
    pin "The branch joined a local or server-side stack after initial validation; stop before rewriting history." "$helper"
    pin_absent "\${REQUIRE_UNSTACKED:-false}" "$recreate"
    latest_stack_line=$(grep -nF "recreate.sh\" verify-rewrite " "$recreate" | head -1 | cut -d: -f1)
    reset_line=$(grep -nF "git reset --hard \"\$RESET_POINT\"" "$recreate" | head -1 | cut -d: -f1)
    [ "$latest_stack_line" -lt "$reset_line" ]
    pin "stack-branch-names.sh" "$helper"
    assert_concepts "$recreate" "^Steps" "STACK_BRANCHES" "same number, order, and exact spelling" "before resetting" "before pushing" "differs" "stop" "stale authorization"
    pin "enumerate every branch in \`STACK_BRANCHES\`" "$recreate"
    assert_concepts "$recreate" "Conductor workspaces" "enumerate every branch|list every branch" "STACK_BRANCHES" "explicit confirmation" "both the reset and that restack|the reset and the restack" "insufficient|not enough"
    assert_concepts "$recreate" "Conductor workspaces" "before pushing" "publication confirmation" "STACK_BRANCHES" "explicit confirmation" "whole-stack push" "does not also authorize|never also authorizes"
    pin -- "--base-branch \"\$2\"" "$helper"
    pin "The current branch changed after base resolution; stop before rewriting history." "$helper"
    pin "verify-rewrite-state.sh" "$helper"
    publication="skills/pr:create/references/confirmation-and-creation.md"
    assert_concepts "$publication" "Revalidate and Publish the Branch" "FINAL_STACK_RESOLVED" "state drift" "do not publish|never publish" "stale unstacked authorization"
    authorization_line=$(grep -nF "Do not publish or create a default-base Pull Request from stale unstacked authorization." "$publication" | cut -d: -f1)
    first_guard_line=$(grep -nF "FINAL_STACK_RESOLVED=" "$publication" | head -1 | cut -d: -f1)
    [ "$authorization_line" -lt "$first_guard_line" ]
    pin "The current branch changed after push-target resolution; stop before pushing." "$helper"
    pin "without the captured ref-specific \`--force-with-lease\`" "$recreate"
    pin -- "--no-follow-tags" "$helper"
    pin -- "--force-with-lease=\"\$remote_ref:\$lease_oid\"" "$helper"
    pin -- "-- \"\$remote_url\" \"HEAD:\$remote_ref\"" "$helper"
    pin_absent "push with \`git push --force-with-lease\`" "$recreate"
    pin_absent "\`--auto\` alone is not authorization" "$recreate"
	'

  [ "$status" -eq 0 ]
}

@test "recreate-commits coarse mode selects first-pass granularity without widening authorization" {
  run bash -c '
    set -e
    cd "'"$BATS_TEST_DIRNAME"'/.."
    recreate="skills/git:recreate-commits/SKILL.md"

    pin "[--manual] [--coarse|--granular]" "$recreate"
    assert_concepts "$recreate" "Resume After Compaction" "--coarse" "one commit per major grouping" "does not authorize|never authorizes" "history rewrite" "auto mode keeps" "\`--manual\` keeps" "do not combine|never combine"
    assert_concepts "$recreate" "Parse Arguments" "stop before Step 1" "unknown flag" "positional token" "\`--coarse\` combined with \`--granular\`|\`--granular\` combined with \`--coarse\`"
    assert_concepts "$recreate" "Conductor workspaces" "\`--coarse\` selects" "unconditionally" "skips the granularity question" "replaces automatic granularity" "every other auto-mode behavior|all other auto-mode behavior"
    assert_concepts "$recreate" "Conductor workspaces" "coarse" "stop here" "each grouping becomes one commit|one commit per grouping"
    assert_concepts "$recreate" "Conductor workspaces" "before resetting" "unless \`--authorize-history-rewrite\` was passed" "IN_STACK=false" "confirmation" "BACKUP_REF" "not the backup or validation|never the backup or validation"
    assert_concepts "$recreate" "Conductor workspaces" "before pushing" "unless \`--authorize-history-rewrite\` was passed" "IN_STACK=false" "publication confirmation"
    pin "[--manual] [--coarse\\|--granular]" ../README.md
	  '

  [ "$status" -eq 0 ]
}

@test "recreate-commits single-commit fast path runs only after every pre-reset gate" {
  run bash -c '
    set -e
    cd "'"$BATS_TEST_DIRNAME"'/.."
    recreate="skills/git:recreate-commits/SKILL.md"
    helper="skills/git:recreate-commits/scripts/recreate.sh"

    [ "$(grep -c "^## Single-Commit Fast Path$" "$recreate")" -eq 1 ]
    assert_concepts "$recreate" "Conductor workspaces" "exactly one commit|a single commit" "no \`{branch_name}-clean\` branch" "Single-Commit Fast Path" "instead of the reset|in place of the reset" "Step 6"
    heading_line=$(grep -n "^## Single-Commit Fast Path$" "$recreate" | cut -d: -f1)
    routing_line=$(grep -nF "follow \`## Single-Commit Fast Path\`" "$recreate" | cut -d: -f1)
    latest_stack_line=$(grep -nF "recreate.sh\" verify-rewrite " "$recreate" | head -1 | cut -d: -f1)
    reset_line=$(grep -nF "git reset --hard \"\$RESET_POINT\"" "$recreate" | head -1 | cut -d: -f1)
    [ "$latest_stack_line" -lt "$routing_line" ]
    [ "$routing_line" -lt "$reset_line" ]
    [ "$latest_stack_line" -lt "$heading_line" ]

    section=$(awk "/^## Single-Commit Fast Path\$/{found=1; next} found && /^## /{exit} found" "$recreate")
    pin "recreate.sh\" single-commit " <<<"$section"
    pin "git reset --soft \"\$reset_point\"" "$helper"
    pin "git rev-list --no-merges --count" "$helper"
    pin "HEAD moved after revalidation; stop before rewording." "$helper"
    pin "git diff \"\$ORIGINAL_TIP\" HEAD" <<<"$section"
    pin "git reset --hard \"\$BACKUP_REF\"" <<<"$section"
    pin "Never move or delete \`BACKUP_REF\`" <<<"$section"
    pin "never with a \`{branch_name}-clean\` branch" <<<"$section"
    assert_concepts "$recreate" "Single-Commit Fast Path" "every Step 5 gate|all Step 5 gates" "verify-rewrite-state.sh" "already run before|run before this point"
    pin_absent "git push" <<<"$section"
    pin_absent "git reset --hard \"\$RESET_POINT\"" <<<"$section"
	'

  [ "$status" -eq 0 ]
}

@test "recreate-commits fast path rewords one commit in place and keeps its author and tree" {
  init_single_commit_fixture
  printf 'feature\n' > feature.txt
  git add feature.txt
  GIT_AUTHOR_NAME="Original Author" GIT_AUTHOR_EMAIL="original@example.com" \
    git commit -q -m "Include uncommitted changes for PR creation"
  ORIGINAL_TIP=$(git rev-parse HEAD)
  git branch feature-recreate-backup "$ORIGINAL_TIP"

  run bash "$recreate_helper" single-commit "$ORIGINAL_TIP" "$RESET_POINT" "$MESSAGE_FILE"
  [ "$status" -eq 0 ]
  [ "$(jq -r .mode <<< "$output")" = reworded ]

  [ "$(git rev-parse HEAD^)" = "$RESET_POINT" ]
  [ "$(git rev-list --count "$RESET_POINT..HEAD")" -eq 1 ]
  [ -z "$(git diff "$ORIGINAL_TIP" HEAD)" ]
  [ "$(git log -1 --format='%an <%ae>')" = "Original Author <original@example.com>" ]
  [ "$(git log -1 --format='%s')" = "Add the feature in one step" ]
  [ "$(git rev-parse feature-recreate-backup)" = "$ORIGINAL_TIP" ]
  [ "$(git symbolic-ref --short HEAD)" = "feature" ]
}

@test "recreate-commits fast path squashes a range containing a merge into one commit" {
  init_single_commit_fixture
  printf 'one\n' > one.txt
  git add one.txt
  git commit -q -m "First feature step"
  git checkout -q -b side "$RESET_POINT"
  printf 'side\n' > side.txt
  git add side.txt
  git commit -q -m "Side work"
  git checkout -q feature
  git merge -q --no-ff --no-edit side
  ORIGINAL_TIP=$(git rev-parse HEAD)
  git branch feature-recreate-backup "$ORIGINAL_TIP"
  [ "$(git rev-list --count "$RESET_POINT..HEAD")" -eq 3 ]

  run bash "$recreate_helper" single-commit "$ORIGINAL_TIP" "$RESET_POINT" "$MESSAGE_FILE"
  [ "$status" -eq 0 ]
  [ "$(jq -r .mode <<< "$output")" = squashed ]
  [ "$(jq -r .count <<< "$output")" -eq 3 ]

  [ "$(git rev-list --count "$RESET_POINT..HEAD")" -eq 1 ]
  [ "$(git rev-list --parents -n 1 HEAD | wc -w | tr -d ' ')" -eq 2 ]
  [ "$(git rev-parse HEAD^)" = "$RESET_POINT" ]
  [ "$(git rev-parse 'HEAD^{tree}')" = "$(git rev-parse "$ORIGINAL_TIP^{tree}")" ]
  [ -z "$(git diff "$ORIGINAL_TIP" HEAD)" ]
  [ "$(git log -1 --format='%s')" = "Add the feature in one step" ]
  [ "$(git rev-parse feature-recreate-backup)" = "$ORIGINAL_TIP" ]
}

@test "recreate-commits fast path refuses when HEAD moved after revalidation" {
  init_single_commit_fixture
  printf 'feature\n' > feature.txt
  git add feature.txt
  git commit -q -m "Include uncommitted changes for PR creation"
  ORIGINAL_TIP=$(git rev-parse HEAD)
  printf 'later\n' > later.txt
  git add later.txt
  git commit -q -m "Concurrent work"
  moved_head=$(git rev-parse HEAD)

  run bash "$recreate_helper" single-commit "$ORIGINAL_TIP" "$RESET_POINT" "$MESSAGE_FILE"
  [ "$status" -ne 0 ]
  [[ "$output" == *"HEAD moved after revalidation; stop before rewording."* ]] || false
  [ "$(git rev-parse HEAD)" = "$moved_head" ]
  [ "$(git log -1 --format='%s')" = "Concurrent work" ]
}

@test "absence lease rejects a concurrently created remote branch" {
  run bash -c '
    set -e
    source "$2"
    root="$1"
    remote="$root/remote.git"
    publisher="$root/publisher"
    contender="$root/contender"

    init_empty_test_git_repo "$remote" --bare
    init_empty_test_git_repo "$publisher"
    printf "base\n" >"$publisher/file.txt"
    git -C "$publisher" add file.txt
    git -C "$publisher" commit -m "base" >/dev/null
    git -C "$publisher" branch -M main
    git -C "$publisher" remote add origin "$remote"
    git -C "$publisher" push -u origin main >/dev/null
    git --git-dir="$remote" symbolic-ref HEAD refs/heads/main

    clone_test_git_repo "$remote" "$contender"
    git -C "$publisher" checkout -b feature >/dev/null
    printf "publisher\n" >>"$publisher/file.txt"
    git -C "$publisher" commit -am "publisher work" >/dev/null

    test -z "$(git -C "$publisher" ls-remote --heads origin refs/heads/feature)"
    git -C "$contender" checkout -b feature origin/main >/dev/null
    git -C "$contender" push origin HEAD:refs/heads/feature >/dev/null
    expected=$(git -C "$contender" rev-parse HEAD)

    if "${CONDUCTOR_REAL_GIT_PATH:-git}" -C "$publisher" push \
      --force-with-lease=refs/heads/feature: \
      origin HEAD:refs/heads/feature >/dev/null 2>&1; then
      exit 1
    fi

    actual=$(git -C "$publisher" ls-remote --heads origin refs/heads/feature | awk "{print \$1}")
    test "$actual" = "$expected"
  ' _ "$BATS_TEST_TMPDIR" "$BATS_TEST_DIRNAME/test_helper/common.bash"

  [ "$status" -eq 0 ]
}

@test "OID lease publishes the immutable strict fast-forward without widening or retargeting" {
  remote="$BATS_TEST_TMPDIR/remote.git"
  publisher="$BATS_TEST_TMPDIR/publisher"
  resolver="$BATS_TEST_DIRNAME/../skills/pr:create/scripts/resolve-origin-push-url.sh"
  init_test_git_repo "$publisher" --origin "$remote" --file file.txt
  git --git-dir="$remote" symbolic-ref HEAD refs/heads/main

  git -C "$publisher" checkout -b feature > /dev/null
  printf "published\n" >> "$publisher/file.txt"
  git -C "$publisher" commit -am "published work" > /dev/null
  git -C "$publisher" push -u origin feature > /dev/null
  observed=$(git -C "$publisher" rev-parse HEAD)

  printf "local one\n" >> "$publisher/file.txt"
  git -C "$publisher" commit -am "local work one" > /dev/null
  printf "local two\n" >> "$publisher/file.txt"
  git -C "$publisher" commit -am "local work two" > /dev/null
  entry_commit=$(git -C "$publisher" rev-parse HEAD)
  upstream_remote=$(git -C "$publisher" config --get branch.feature.remote)
  upstream_merge=$(git -C "$publisher" config --get branch.feature.merge)

  git -C "$publisher" merge-base --is-ancestor "$observed" "$entry_commit"
  git -C "$publisher" tag -a release-candidate "$entry_commit" -m "release candidate"
  git -C "$publisher" config push.followTags true
  printf "late local change\n" >> "$publisher/file.txt"
  git -C "$publisher" commit -am "late local work" > /dev/null
  live_head=$(git -C "$publisher" rev-parse HEAD)
  [ "$live_head" != "$entry_commit" ]

  cd "$publisher"
  run "$resolver"
  [ "$status" -eq 0 ]
  eval "$output"
  [ "$ORIGIN_PUSH_URL" = "$remote" ]

  run "${CONDUCTOR_REAL_GIT_PATH:-git}" push \
    --no-follow-tags \
    --force-with-lease=refs/heads/feature:"$observed" \
    -- "$ORIGIN_PUSH_URL" "$entry_commit:refs/heads/feature"
  [ "$status" -eq 0 ]

  remote_head=$(git ls-remote --heads -- "$ORIGIN_PUSH_URL" refs/heads/feature | awk '{print $1}')
  [ "$remote_head" = "$entry_commit" ]
  [ "$(git rev-parse HEAD)" = "$live_head" ]
  [ "$(git config --get branch.feature.remote)" = "$upstream_remote" ]
  [ "$(git config --get branch.feature.merge)" = "$upstream_merge" ]
  ! git --git-dir="$remote" show-ref --verify --quiet refs/tags/release-candidate || false
}

@test "OID lease rejects a remote change after fast-forward classification" {
  remote="$BATS_TEST_TMPDIR/remote.git"
  publisher="$BATS_TEST_TMPDIR/publisher"
  contender="$BATS_TEST_TMPDIR/contender"
  init_test_git_repo "$publisher" --origin "$remote" --file file.txt
  git --git-dir="$remote" symbolic-ref HEAD refs/heads/main

  git -C "$publisher" checkout -b feature > /dev/null
  printf "published\n" >> "$publisher/file.txt"
  git -C "$publisher" commit -am "published work" > /dev/null
  git -C "$publisher" push -u origin feature > /dev/null
  observed=$(git -C "$publisher" rev-parse HEAD)

  clone_test_git_repo "$remote" "$contender"
  git -C "$contender" config user.name "Other User"
  git -C "$contender" config user.email "other@example.com"
  git -C "$contender" checkout feature > /dev/null

  printf "local\n" >> "$publisher/file.txt"
  git -C "$publisher" commit -am "local work" > /dev/null
  entry_commit=$(git -C "$publisher" rev-parse HEAD)
  git -C "$publisher" merge-base --is-ancestor "$observed" "$entry_commit"

  printf "remote\n" >> "$contender/file.txt"
  git -C "$contender" commit -am "remote work" > /dev/null
  git -C "$contender" push origin HEAD:refs/heads/feature > /dev/null
  contender_head=$(git -C "$contender" rev-parse HEAD)

  run "${CONDUCTOR_REAL_GIT_PATH:-git}" -C "$publisher" push \
    --no-follow-tags \
    --force-with-lease=refs/heads/feature:"$observed" \
    -- "$remote" "$entry_commit:refs/heads/feature"
  [ "$status" -ne 0 ]

  remote_head=$(git -C "$publisher" ls-remote --heads -- "$remote" refs/heads/feature | awk '{print $1}')
  [ "$remote_head" = "$contender_head" ]
  [ "$remote_head" != "$entry_commit" ]
}

@test "serialized push URL remains inert across shell invocations" {
  remote="$BATS_TEST_TMPDIR/remote-\$(touch injected-by-url).git"
  publisher="$BATS_TEST_TMPDIR/publisher"
  resolver="$BATS_TEST_DIRNAME/../skills/pr:create/scripts/resolve-origin-push-url.sh"
  init_test_git_repo "$publisher" --origin "$remote" --file file.txt
  git --git-dir="$remote" symbolic-ref HEAD refs/heads/main

  cd "$publisher"
  run "$resolver"
  [ "$status" -eq 0 ]
  assignment="$output"
  [[ "$assignment" == ORIGIN_PUSH_URL=* ]] || false

  run bash -c '
    set -e
    assignment=$1
    eval "$assignment"
    git ls-remote --heads -- "$ORIGIN_PUSH_URL" refs/heads/main
  ' _ "$assignment"

  [ "$status" -eq 0 ]
  [ ! -e "$publisher/injected-by-url" ]
}

@test "origin push URL resolver rejects inline credentials without echoing them" {
  remote="$BATS_TEST_TMPDIR/remote.git"
  publisher="$BATS_TEST_TMPDIR/publisher"
  resolver="$BATS_TEST_DIRNAME/../skills/pr:create/scripts/resolve-origin-push-url.sh"
  init_test_git_repo "$publisher" --origin "$remote" --file file.txt
  git -C "$publisher" remote set-url --push origin "https://oauth2:secret-token@example.invalid/repo.git"

  cd "$publisher"
  run "$resolver"

  [ "$status" -ne 0 ]
  [[ "$output" == *"must not contain inline HTTP credentials"* ]] || false
  [[ "$output" != *"secret-token"* ]] || false
}

@test "origin push URL resolver rejects executable and unknown transports" {
  remote="$BATS_TEST_TMPDIR/remote.git"
  publisher="$BATS_TEST_TMPDIR/publisher"
  resolver="$BATS_TEST_DIRNAME/../skills/pr:create/scripts/resolve-origin-push-url.sh"
  init_test_git_repo "$publisher" --origin "$remote" --file file.txt

  for push_url in "ext::sh -c touch% payload-marker" "custom-helper::payload-marker" "custom://payload-marker"; do
    git -C "$publisher" remote set-url --push origin "$push_url"
    cd "$publisher"
    run "$resolver"

    [ "$status" -ne 0 ]
    [[ "$output" == *"executable Git remote-helper syntax"* || "$output" == *"unsupported transport"* ]] || false
    [[ "$output" != *"payload-marker"* ]] || false
  done
}

@test "dirty append preserves the published prefix for exact and ancestor tips" {
  resolver="$BATS_TEST_DIRNAME/../skills/pr:create/scripts/resolve-origin-push-url.sh"

  for mode in exact ancestor; do
    remote="$BATS_TEST_TMPDIR/$mode-remote.git"
    publisher="$BATS_TEST_TMPDIR/$mode-publisher"
    init_test_git_repo "$publisher" --origin "$remote" --file tracked.txt
    git --git-dir="$remote" symbolic-ref HEAD refs/heads/main
    git -C "$publisher" checkout -b feature > /dev/null
    printf 'published\n' >> "$publisher/tracked.txt"
    git -C "$publisher" commit -am "published prefix" > /dev/null
    git -C "$publisher" push -u origin feature > /dev/null
    observed=$(git -C "$publisher" rev-parse HEAD)

    if [ "$mode" = ancestor ]; then
      printf 'unpublished\n' >> "$publisher/tracked.txt"
      git -C "$publisher" commit -am "unpublished local work" > /dev/null
    fi
    entry_commit=$(git -C "$publisher" rev-parse HEAD)
    printf 'staged\n' > "$publisher/staged.txt"
    git -C "$publisher" add staged.txt
    printf 'unstaged\n' >> "$publisher/tracked.txt"
    printf 'untracked\n' > "$publisher/untracked.txt"
    git -C "$publisher" add -A
    git -C "$publisher" commit -m "include dirty work" > /dev/null
    include_commit=$(git -C "$publisher" rev-parse HEAD)

    git -C "$publisher" reset --soft "$observed"
    git -C "$publisher" commit -m "narrative append" > /dev/null
    publication_commit=$(git -C "$publisher" rev-parse HEAD)
    git -C "$publisher" diff --quiet "$include_commit" "$publication_commit"
    [ "$(git -C "$publisher" rev-parse "$publication_commit^")" = "$observed" ]
    git -C "$publisher" merge-base --is-ancestor "$observed" "$publication_commit"

    cd "$publisher"
    run "$resolver"
    [ "$status" -eq 0 ]
    eval "$output"
    run git push --no-follow-tags \
      --force-with-lease=refs/heads/feature:"$observed" \
      -- "$ORIGIN_PUSH_URL" "$publication_commit:refs/heads/feature"
    [ "$status" -eq 0 ]

    remote_head=$(git ls-remote --heads -- "$ORIGIN_PUSH_URL" refs/heads/feature | awk '{print $1}')
    [ "$remote_head" = "$publication_commit" ]
    [ "$(git show "$remote_head:staged.txt")" = staged ]
    [ "$(git show "$remote_head:untracked.txt")" = untracked ]
    [[ "$(git show "$remote_head:tracked.txt")" == *unstaged* ]] || false
    if [ "$mode" = exact ]; then
      [ "$entry_commit" = "$observed" ]
    else
      [ "$entry_commit" != "$observed" ]
      [[ "$(git show "$remote_head:tracked.txt")" == *unpublished* ]] || false
    fi
  done
}

@test "dirty append can safely restore its pre-publication state" {
  remote="$BATS_TEST_TMPDIR/rollback-remote.git"
  publisher="$BATS_TEST_TMPDIR/rollback-publisher"
  clean_check="$BATS_TEST_DIRNAME/../skills/pr:create/scripts/verify-clean-worktree.sh"
  init_test_git_repo "$publisher" --origin "$remote" --file tracked.txt
  git --git-dir="$remote" symbolic-ref HEAD refs/heads/main
  git -C "$publisher" checkout -b feature > /dev/null
  printf 'published\n' >> "$publisher/tracked.txt"
  git -C "$publisher" commit -am "published prefix" > /dev/null
  git -C "$publisher" push -u origin feature > /dev/null
  original_commit=$(git -C "$publisher" rev-parse HEAD)

  printf 'dirty tracked\n' >> "$publisher/tracked.txt"
  printf 'dirty untracked\n' > "$publisher/untracked.txt"
  git -C "$publisher" add -A
  git -C "$publisher" commit -m "include dirty work" > /dev/null
  include_commit=$(git -C "$publisher" rev-parse HEAD)
  git -C "$publisher" reset --soft "$original_commit"
  git -C "$publisher" commit -m "narrative append" > /dev/null
  publication_commit=$(git -C "$publisher" rev-parse HEAD)

  cd "$publisher"
  run "$clean_check"
  [ "$status" -eq 0 ]
  [ "$(git -C "$publisher" branch --show-current)" = feature ]
  [ "$(git -C "$publisher" rev-parse HEAD)" = "$publication_commit" ]
  git -C "$publisher" reset --keep "$original_commit" > /dev/null
  git -C "$publisher" cherry-pick --no-commit "$include_commit" > /dev/null
  git -C "$publisher" reset > /dev/null

  [ "$(git -C "$publisher" rev-parse HEAD)" = "$original_commit" ]
  [ "$(git -C "$publisher" ls-remote --heads origin refs/heads/feature | awk '{print $1}')" = "$original_commit" ]
  [[ "$(git -C "$publisher" status --porcelain)" == *" M tracked.txt"* ]] || false
  [[ "$(git -C "$publisher" status --porcelain)" == *"?? untracked.txt"* ]] || false
  [[ "$(cat "$publisher/tracked.txt")" == *"dirty tracked"* ]] || false
  [ "$(cat "$publisher/untracked.txt")" = "dirty untracked" ]
}

@test "dirty append can restore a safe pre-recreation input after child failure" {
  remote="$BATS_TEST_TMPDIR/pre-recreation-remote.git"
  publisher="$BATS_TEST_TMPDIR/pre-recreation-publisher"
  clean_check="$BATS_TEST_DIRNAME/../skills/pr:create/scripts/verify-clean-worktree.sh"
  init_test_git_repo "$publisher" --origin "$remote" --file tracked.txt
  git --git-dir="$remote" symbolic-ref HEAD refs/heads/main
  git -C "$publisher" checkout -b feature > /dev/null
  printf 'published\n' >> "$publisher/tracked.txt"
  git -C "$publisher" commit -am "published prefix" > /dev/null
  git -C "$publisher" push -u origin feature > /dev/null
  original_commit=$(git -C "$publisher" rev-parse HEAD)

  printf 'dirty tracked\n' >> "$publisher/tracked.txt"
  printf 'dirty untracked\n' > "$publisher/untracked.txt"
  git -C "$publisher" add -A
  git -C "$publisher" commit -m "include dirty work" > /dev/null
  include_commit=$(git -C "$publisher" rev-parse HEAD)
  recreate_input_tip=$include_commit

  cd "$publisher"
  run "$clean_check"
  [ "$status" -eq 0 ]
  [ "$(git branch --show-current)" = feature ]
  [ "$(git rev-parse HEAD)" = "$recreate_input_tip" ]

  git reset --keep "$original_commit" > /dev/null
  git cherry-pick --no-commit "$include_commit" > /dev/null
  git reset > /dev/null

  [ "$(git rev-parse HEAD)" = "$original_commit" ]
  [[ "$(git status --porcelain)" == *" M tracked.txt"* ]] || false
  [[ "$(git status --porcelain)" == *"?? untracked.txt"* ]] || false
}

@test "dirty append rollback refuses work added after its final guard" {
  repo="$BATS_TEST_TMPDIR/rollback-drift-repo"
  clean_check="$BATS_TEST_DIRNAME/../skills/pr:create/scripts/verify-clean-worktree.sh"
  init_test_git_repo "$repo" --file tracked.txt
  original_commit=$(git -C "$repo" rev-parse HEAD)

  printf 'prepared\n' > "$repo/tracked.txt"
  git -C "$repo" commit -am "prepared append" > /dev/null
  prepared_commit=$(git -C "$repo" rev-parse HEAD)

  cd "$repo"
  run "$clean_check"
  [ "$status" -eq 0 ]
  [ "$(git rev-parse HEAD)" = "$prepared_commit" ]

  printf 'parallel work\n' > tracked.txt
  run git reset --keep "$original_commit"

  [ "$status" -ne 0 ]
  [ "$(git rev-parse HEAD)" = "$prepared_commit" ]
  [ "$(cat tracked.txt)" = "parallel work" ]
}

@test "origin push URL resolver rejects multiple publication endpoints" {
  remote="$BATS_TEST_TMPDIR/remote.git"
  mirror="$BATS_TEST_TMPDIR/mirror.git"
  publisher="$BATS_TEST_TMPDIR/publisher"
  resolver="$BATS_TEST_DIRNAME/../skills/pr:create/scripts/resolve-origin-push-url.sh"
  init_test_git_repo "$publisher" --origin "$remote" --file file.txt
  clone_test_git_repo "$remote" "$mirror" --bare
  git -C "$publisher" remote set-url --push origin "$remote"
  git -C "$publisher" remote set-url --add --push origin "$mirror"

  cd "$publisher"
  run "$resolver"

  [ "$status" -ne 0 ]
  [[ "$output" == *"must resolve to exactly one push URL"* ]] || false
}

@test "existing remote branch recovers at exact tip or safely fast-forwards from an ancestor" {
  cd "$BATS_TEST_DIRNAME/.."
  create="skills/pr:create/SKILL.md"
  branch="skills/pr:create/references/branch-and-platform-handling.md"
  state="skills/pr:create/references/state-and-rollback.md"
  confirmation="skills/pr:create/references/confirmation-and-creation.md"

  assert_required_text "$create" "REMOTE_RECOVERY_MODE=true"
  assert_required_text "$create" "REMOTE_FAST_FORWARD_MODE=true"
  assert_required_text "$create" "REMOTE_APPEND_MODE=true"
  assert_required_text "$create" "skip Steps 5 and 6"
  assert_concepts "$create" "do not stop mid-flow" "exact-tip recovery" "fast-forward mode" "skip Step 6" "preserve" "existing local commit history"
  assert_concepts "$branch" "Classify local and remote targets" "reject malformed" "exact full OID" "{observed-origin-oid}" "otherwise" "<absent>"
  assert_required_text "$branch" "scripts/resolve-origin-push-url.sh"
  assert_required_text "$branch" "{origin-push-url-assignment}"
  assert_required_text "$branch" "git ls-remote --heads -- \"\$ORIGIN_PUSH_URL\""
  assert_required_text "$branch" "git fetch --no-tags --no-write-fetch-head -- \"\$ORIGIN_PUSH_URL\""
  assert_required_text "$branch" "git merge-base --is-ancestor \"{observed-origin-oid}\" \"{entry-commit}\""
  assert_required_text "$branch" "record \`{branch-action}=fast-forward-existing-remote\`"
  assert_concepts "$branch" "Classify local and remote targets" "only to classify" "remote contains commits absent locally|remote has commits missing locally" "divergence" "never merge|do not merge" "rebase" "history rewriting"
  assert_required_text "$branch" "report genuine divergence"
  assert_concepts "$branch" "Classify local and remote targets" "never adopt|do not adopt" "remote branch" "different entry checkout" "local tracking branch"
  assert_concepts "$state" "Mode-Specific Rollback Baseline" "continue only when|only continue when" "no matching ref" "rollback-origin-oid" "blocker" "entry checkout"
  assert_concepts "$state" "Mode-Specific Rollback Baseline" "full OID" "stop before branch creation" "trackbed:git:recreate-commits" "never check out|do not check out"
  assert_concepts "$state" "Mode-Specific Rollback Baseline" "cannot atomically prevent|cannot prevent" "another actor" "Pull Request" "force-push"
  assert_required_text "$confirmation" "REMOTE_RECOVERY_MODE=true"
  assert_required_text "$confirmation" "REMOTE_FAST_FORWARD_MODE=true"
  assert_required_text "$confirmation" "REMOTE_APPEND_MODE=true"
  assert_concepts "$confirmation" "Existing exact-tip recovery" "HEAD" "authoritative remote OID" "remain exactly" "hard blocker" "do not run \`git push\`|never run \`git push\`" "only after every invariant|only once every invariant"
  assert_required_text "$confirmation" "Require \`HEAD\` to remain exactly \`{entry-commit}\`"
  assert_concepts "$confirmation" "OID-leased publication" "frozen-endpoint" "OID" "remain exactly" "{observed-origin-oid}" "strict ancestor" "hard blocker"
  assert_concepts "$confirmation" "OID-leased publication" "frozen endpoint" "exact lease" "reject every|refuse every" "remote change" "after classification"
  assert_required_text "$confirmation" "execute Step 10 before stopping"
  assert_required_text "$confirmation" "--head \"{feature-branch}\""
  assert_concepts "$confirmation" "8.4 Create PR" "always pass" "--head" "prevent" "gh pr create" "push or fork" "only allowed push"
  assert_absent_text "$state" "git fetch --no-tags origin \"{rollback-origin-ref}\""

  assert_required_contracts_registered \
    pr-create-existing-remote-orchestration \
    pr-create-clean-worktree-helper \
    hidden-edits-helper \
    pr-create-existing-remote-classification \
    pr-create-existing-remote-publication

}

@test "pr-create auto mode appends dirty work to a safely reusable existing remote" {
  cd "$BATS_TEST_DIRNAME/.."
  create="skills/pr:create/SKILL.md"
  state="skills/pr:create/references/state-and-rollback.md"
  abort="skills/pr:create/references/abort-and-rollback.md"
  confirmation="skills/pr:create/references/confirmation-and-creation.md"

  assert_required_text "$create" "REMOTE_APPEND_MODE=true"
  assert_required_text "$create" "require \`AUTO_MODE=true\`"
  assert_required_text "$create" "execute Step 5"

  assert_required_text "$state" "When \`REMOTE_APPEND_MODE=true\`"
  assert_required_text "$state" "set \`{rollback-origin-oid}\` to \`{observed-origin-oid}\`"
  assert_required_text "$state" "Commit and include"
  assert_required_text "$state" "verify-clean-worktree.sh\" --allow-visible"
  assert_required_text "$state" "origin-push-url-assignment"

  assert_required_text "$confirmation" "--force-with-lease=\"refs/heads/{feature-branch}:{observed-origin-oid}\""
  assert_required_text "$abort" "### 10.0 Refuse Rollback After Local Drift"
  assert_required_text "$abort" "derive \`{rollback-expected-tip}\`"
  assert_required_text "$abort" "Otherwise require \`{recreate-input-tip}\`"
  assert_concepts "$abort" "Refuse Rollback After Local Drift" "ownership proof" "guard and reset in one|guard and the reset in one" "shell invocation"
  assert_required_text "$abort" "git reset --keep \"{original-commit}\""
  assert_required_text "$abort" "Never substitute \`git reset --hard\` in remote-append mode"
  assert_required_text "$abort" "shell tool's bounded timeout"
  assert_required_text "$abort" "git ls-remote --heads -- \"\$ORIGIN_PUSH_URL\""
  assert_concepts "$confirmation" "Confirm Creation" "remote append is auto-only|remote append runs only in auto mode" "cannot reach|never reaches" "do not push"
  assert_concepts "$create" "Finalize the Remote Mode" "reject inline credentials" "remote-helper" "unsupported transports" "before returning" "never carry|do not carry" "decoded URL"

  assert_required_contracts_registered \
    pr-create-existing-remote-append-orchestration \
    pr-create-existing-remote-append-state \
    pr-create-existing-remote-append-publication \
    pr-create-abort-and-rollback

}

@test "pr-create clean-worktree verifier overrides hidden-untracked configuration" {
  verifier="$BATS_TEST_DIRNAME/../skills/pr:create/scripts/verify-clean-worktree.sh"
  repo="$BATS_TEST_TMPDIR/repo"

  init_empty_test_git_repo "$repo"
  printf 'tracked\n' > "$repo/tracked.txt"
  git -C "$repo" add tracked.txt
  git -C "$repo" commit -m "initial"
  git -C "$repo" config status.showUntrackedFiles no
  printf 'hidden\n' > "$repo/untracked.txt"

  run bash -c 'cd "$1" && "$2"' _ "$repo" "$verifier"
  [ "$status" -ne 0 ]
  [[ "$output" == *"Working tree has uncommitted or untracked changes"* ]] || false
}

@test "pr-create clean-worktree verifier rejects modified assume-unchanged content" {
  verifier="$BATS_TEST_DIRNAME/../skills/pr:create/scripts/verify-clean-worktree.sh"
  repo="$BATS_TEST_TMPDIR/repo"

  init_empty_test_git_repo "$repo"
  printf 'tracked\n' > "$repo/tracked.txt"
  git -C "$repo" add tracked.txt
  git -C "$repo" commit -m "initial"
  git -C "$repo" update-index --assume-unchanged tracked.txt
  printf 'modified\n' > "$repo/tracked.txt"

  run bash -c 'cd "$1" && "$2"' _ "$repo" "$verifier"
  [ "$status" -ne 0 ]
  [[ "$output" == *"Hidden tracked content differs from the index"* ]] || false
}

@test "pr-create verifier detects skip-worktree edits while allowing visible work" {
  verifier="$BATS_TEST_DIRNAME/../skills/pr:create/scripts/verify-clean-worktree.sh"
  repo="$BATS_TEST_TMPDIR/repo"

  init_empty_test_git_repo "$repo"
  printf 'hidden\n' > "$repo/hidden.txt"
  printf 'visible\n' > "$repo/visible.txt"
  git -C "$repo" add hidden.txt visible.txt
  git -C "$repo" commit -m "initial"

  printf 'visible change\n' > "$repo/visible.txt"
  run bash -c 'cd "$1" && "$2" --allow-visible' _ "$repo" "$verifier"
  [ "$status" -eq 0 ]

  git -C "$repo" checkout -- visible.txt
  git -C "$repo" update-index --skip-worktree hidden.txt
  printf 'hidden change\n' > "$repo/hidden.txt"
  run bash -c 'cd "$1" && "$2"' _ "$repo" "$verifier"
  [ "$status" -ne 0 ]
  [[ "$output" == *"Hidden tracked content differs from the index"* ]] || false

  printf 'visible change\n' > "$repo/visible.txt"
  run bash -c 'cd "$1" && "$2" --allow-visible' _ "$repo" "$verifier"
  [ "$status" -ne 0 ]
  [[ "$output" == *"Hidden tracked content differs from the index"* ]] || false
}

@test "pr-create verifier accepts clean sparse-checkout omissions" {
  verifier="$BATS_TEST_DIRNAME/../skills/pr:create/scripts/verify-clean-worktree.sh"
  repo="$BATS_TEST_TMPDIR/sparse-repo"

  init_empty_test_git_repo "$repo"
  mkdir -p "$repo/kept" "$repo/omitted"
  printf 'kept\n' > "$repo/kept/file.txt"
  printf 'omitted\n' > "$repo/omitted/file.txt"
  git -C "$repo" add .
  git -C "$repo" commit -m "initial"
  git -C "$repo" sparse-checkout init --cone
  git -C "$repo" sparse-checkout set kept
  [ ! -e "$repo/omitted/file.txt" ]

  cd "$repo"
  run "$verifier"
  [ "$status" -eq 0 ]

  printf 'visible change\n' > kept/file.txt
  run "$verifier" --allow-visible
  [ "$status" -eq 0 ]
}

@test "pr-create clean-worktree verifier fails closed when status inspection fails" {
  verifier="$BATS_TEST_DIRNAME/../skills/pr:create/scripts/verify-clean-worktree.sh"
  repo="$BATS_TEST_TMPDIR/repo"
  fake_bin="$BATS_TEST_TMPDIR/fake-bin"
  real_git=$(command -v git)

  init_empty_test_git_repo "$repo"
  mkdir -p "$fake_bin"
  printf '#!/bin/sh\nif [ "${1:-}" = status ]; then exit 73; fi\nexec "%s" "$@"\n' "$real_git" > "$fake_bin/git"
  chmod +x "$fake_bin/git"

  run bash -c 'cd "$1" && PATH="$2:$PATH" "$3"' _ "$repo" "$fake_bin" "$verifier"
  [ "$status" -ne 0 ]
  [[ "$output" == *"Could not inspect the working tree"* ]] || false
}

@test "pr-create clean-worktree verifier fails closed when hidden paths cannot be compared" {
  verifier="$BATS_TEST_DIRNAME/../skills/pr:create/scripts/verify-clean-worktree.sh"
  repo="$BATS_TEST_TMPDIR/repo"
  fake_bin="$BATS_TEST_TMPDIR/fake-bin"
  real_git=$(command -v git)

  init_empty_test_git_repo "$repo"
  mkdir -p "$fake_bin"
  printf '#!/bin/sh\ncase " $* " in *" ls-files "*) exit 73 ;; esac\nexec "%s" "$@"\n' "$real_git" > "$fake_bin/git"
  chmod +x "$fake_bin/git"

  run bash -c 'cd "$1" && PATH="$2:$PATH" "$3" --allow-visible' _ "$repo" "$fake_bin" "$verifier"
  [ "$status" -ne 0 ]
  [[ "$output" == *"Could not compare hidden tracked paths with the index"* ]] || false
}

@test "pr-create guidance contracts are registered and files are wired" {
  run bash -c '
    set -e
    cd "'"$BATS_TEST_DIRNAME"'/.."
    create="skills/pr:create/SKILL.md"
    preflight="skills/pr:create/references/pre-validation-checks.md"
    branch="skills/pr:create/references/branch-and-platform-handling.md"
    confirmation="skills/pr:create/references/confirmation-and-creation.md"

    test -f "$create"
    test -f "$preflight"
    test -f "$branch"
    test -f "$confirmation"
    test -x "skills/pr:create/scripts/validate-branch-name.sh"
    test -x "skills/pr:create/scripts/verify-clean-worktree.sh"

    pin "references/pre-validation-checks.md" "$create"
    pin "references/branch-and-platform-handling.md" "$create"
    pin "references/state-and-rollback.md" "$create"
    pin "references/abort-and-rollback.md" "$create"
    pin "references/confirmation-and-creation.md" "$create"
    pin "## Step 3.5: Reject an Existing Pull Request" "$create"
    pin "Step 3.5 in \`references/branch-and-platform-handling.md\`" "$create"
    pin "Steps 4.1–4.3 of \`references/pre-validation-checks.md\`" "$create"
    assert_concepts "$branch" "Ref trust boundary" "whole string" "[A-Za-z0-9][A-Za-z0-9._/-]*" "reject a leading \`-\`|reject leading \`-\`" "outside that allowlist"
    assert_concepts "$branch" "Reject an Existing Pull Request" "successful empty list" "API error" "blocker" "malformed" "stop"
    pin "scripts/validate-branch-name.sh" "$branch"
    pin "capture it as pinned \`{base-ref}\`" "$branch"
    assert_concepts "$branch" "Resolve one immutable base" "{base-source-ref}" "{base-ref}" "{base-branch}" "unchanged" "both downstream skills" "never independently re-resolve|do not re-resolve"
    pin "git status --porcelain --untracked-files=all" "$preflight"
    pin "git rev-list --count \"{base-ref}..HEAD\"" "$preflight"
    pin "scripts/verify-clean-worktree.sh" "$create"
    pin "scripts/verify-clean-worktree.sh" "$confirmation"
    pin "headRefOid" "$confirmation"
    pin "equal \`{publication-head}\` exactly" "$confirmation"

    branch_validation_line=$(grep -nF "Apply the ref trust boundary above to \`{feature-branch}\`" "$branch" | cut -d: -f1)
    git_validation_line=$(grep -nF "git check-ref-format --branch \"{feature-branch}\"" "$branch" | cut -d: -f1)
    existing_pr_query_line=$(grep -nF "env GH_PROMPT_DISABLED=1 gh pr list --head \"{feature-branch}\" --state open" "$branch" | cut -d: -f1)
    [ "$branch_validation_line" -lt "$git_validation_line" ]
    [ "$git_validation_line" -lt "$existing_pr_query_line" ]

    pin_absent "pr-title.XXXXXX.txt" "$confirmation"
    pin_absent "pr-body.XXXXXX.md" "$confirmation"
    pin_absent -G -- "--body \"\$(cat <<" "$confirmation"
  '

  assert_required_contracts_registered \
    pr-create-gh-prevalidation \
    pr-create-existing-pr-preflight \
    pr-create-ref-trust-boundary \
    pr-create-branch-validator-script \
    pr-create-description-generation-contract \
    pr-create-linear-id-normalization \
    pr-create-branch-linear-state \
    pr-create-body-file-contract \
    pr-create-edit-loop-linear-normalization

  [ "$status" -eq 0 ]
}

@test "pr-create restores the original index when the include commit fails" {
  state="$BATS_TEST_DIRNAME/../skills/pr:create/references/state-and-rollback.md"
  block="$BATS_TEST_TMPDIR/commit-and-include.sh"
  repo="$BATS_TEST_TMPDIR/repo"
  extract_commit_and_include_block "$state" "$block"

  init_empty_test_git_repo "$repo" --shared=group
  cd "$repo"
  printf 'initial\n' > tracked.txt
  git add tracked.txt
  git commit -m "Initial commit"
  printf '#!/bin/sh\nexit 1\n' > .git/hooks/pre-commit
  chmod +x .git/hooks/pre-commit

  printf 'staged\n' > staged.txt
  git add staged.txt
  printf 'unstaged\n' >> tracked.txt
  printf 'untracked\n' > untracked.txt
  index_path=$(git rev-parse --git-path index)
  chmod 0664 "$index_path"

  before_head=$(git rev-parse HEAD)
  before_index=$(git hash-object "$index_path")
  before_mode=$(file_mode "$index_path")
  before_cached=$(git diff --cached --binary)
  before_unstaged=$(git diff --binary)
  before_status=$(git status --porcelain)

  run bash "$block"
  [ "$status" -ne 0 ]
  [[ "$output" == *"restored the original Git index"* ]] || false
  [ "$(git rev-parse HEAD)" = "$before_head" ]
  [ "$(git hash-object "$index_path")" = "$before_index" ]
  [ "$(file_mode "$index_path")" = "$before_mode" ]
  [ "$(git diff --cached --binary)" = "$before_cached" ]
  [ "$(git diff --binary)" = "$before_unstaged" ]
  [ "$(git status --porcelain)" = "$before_status" ]
}

@test "pr-create preserves the index backup when restoration fails" {
  state="$BATS_TEST_DIRNAME/../skills/pr:create/references/state-and-rollback.md"
  block="$BATS_TEST_TMPDIR/commit-and-include.sh"
  repo="$BATS_TEST_TMPDIR/repo"
  fake_bin="$BATS_TEST_TMPDIR/fake-bin"
  extract_commit_and_include_block "$state" "$block"

  init_empty_test_git_repo "$repo"
  cd "$repo"
  printf 'initial\n' > tracked.txt
  git add tracked.txt
  git commit -m "Initial commit"
  printf '#!/bin/sh\nexit 1\n' > .git/hooks/pre-commit
  chmod +x .git/hooks/pre-commit

  printf 'staged\n' > staged.txt
  git add staged.txt
  printf 'unstaged\n' >> tracked.txt
  index_path=$(git rev-parse --git-path index)
  before_head=$(git rev-parse HEAD)
  before_index=$(git hash-object "$index_path")

  mkdir -p "$fake_bin"
  printf '#!/bin/sh\nexit 73\n' > "$fake_bin/mv"
  chmod +x "$fake_bin/mv"

  run env PATH="$fake_bin:$PATH" bash "$block"
  [ "$status" -ne 0 ]
  [[ "$output" == *"Failed to restore the original Git index. Backup remains at "* ]] || false
  [[ "$output" != *"restored the original Git index"* ]] || false
  backup_path=${output##*Backup remains at }
  backup_path=${backup_path%.}
  [ -f "$backup_path" ]
  [ "$(git hash-object "$backup_path")" = "$before_index" ]
  [ "$(git rev-parse HEAD)" = "$before_head" ]
}

@test "pr-create state and rollback guidance keeps required sections" {
  run bash -c '
    set -e
    cd "'"$BATS_TEST_DIRNAME"'/.."
    state="skills/pr:create/references/state-and-rollback.md"
    abort="skills/pr:create/references/abort-and-rollback.md"

    test -f "$state"
    test -f "$abort"
    pin -G "^## Step 5: State Preservation" "$state"
    pin -G "^## Step 9.0: Restore Excluded Uncommitted Changes" "$state"
    pin_absent -G "^## Step 10" "$state"
    assert_concepts "$state" "^State Preservation and Rollback" "Step 10" "abort-and-rollback.md" "only when Step 10 runs|only if Step 10 runs"
    pin -G "^## Step 10: Abort and Rollback" "$abort"
    pin "{rollback-origin-ref}" "$state"
    pin "{rollback-origin-oid}" "$state"
    pin "git ls-remote --heads origin \"{rollback-origin-ref}\"" "$state"
    pin "git ls-remote --heads origin \"{rollback-origin-ref}\"" "$abort"
    assert_concepts "$state" "Mode-Specific Rollback Baseline" "continue only when|only continue when" "no matching ref" "rollback-origin-oid" "blocker" "entry checkout"
    assert_concepts "$state" "Mode-Specific Rollback Baseline" "neither auto mode nor \`--authorize-history-rewrite\`|neither \`--authorize-history-rewrite\` nor auto mode" "bypass" "remote-absence"
    assert_concepts "$abort" "Confirm Rollback" "read-only" "never force-push|do not force-push" "delete" "recreate the remote ref" "automatic rollback"
    pin "Remote state: {unchanged at captured OID/absence | diverged" "$abort"
    pin "Remote restoration is claimed only when the read-only comparison reports \`unchanged\`" "$abort"
    pin_absent "Your work has been restored to the pre-skill branch state." "$abort"
  '

  assert_required_contracts_registered \
    pr-create-remote-absence-contract \
    pr-create-state-restoration-contract \
    pr-create-abort-and-rollback

  [ "$status" -eq 0 ]
}

@test "pr-create auto mode includes uncommitted work and authorizes the protected reset without prompting" {
  cd "$BATS_TEST_DIRNAME/.."
  create="skills/pr:create/SKILL.md"
  state="skills/pr:create/references/state-and-rollback.md"

  assert_concepts "$create" "Parse Arguments" "all uncommitted changes|every uncommitted change" "Commit and include" "existing remote"
  assert_required_text "$create" "\`--manual\` -> set \`AUTO_MODE=false\`"
  assert_concepts "$create" "Parse Arguments" "auto mode authorizes" "unstacked rewrite" "does not synthesize|never synthesizes" "stack-wide authorization"
  assert_required_text "$create" "Step 5 uncommitted-work decision when \`AUTO_MODE=false\`"
  assert_concepts "$state" "Decide Uncommitted Changes" "AUTO_MODE=true" "do not prompt|never prompt" "Commit and include" "REMOTE_APPEND_MODE"
  assert_concepts "$state" "Decide Uncommitted Changes" "AUTO_MODE=false" "not** silently stash|never silently stash|not silently stash" "then ask|and ask"

}

@test "pr-create auto mode is fail-closed and fully non-interactive" {
  cd "$BATS_TEST_DIRNAME/.."
  create="skills/pr:create/SKILL.md"
  branch="skills/pr:create/references/branch-and-platform-handling.md"
  state="skills/pr:create/references/state-and-rollback.md"
  confirmation="skills/pr:create/references/confirmation-and-creation.md"

  assert_required_text "$create" "MISSING REQUIREMENT: generated PR title/body unavailable; placeholder publication is forbidden"
  assert_concepts "$create" "7.3 Handle Skill Failure" "never create a Pull Request|do not create a Pull Request" "placeholder"
  assert_required_text "$create" "Every other \`MISSING REQUIREMENT:\` marker is blocking"
  assert_concepts "$create" "Capture the Title and Description" "MISSING REQUIREMENT:" "not** proceed|never proceed|not proceed" "every other" "blocking" "any future requirement"
  assert_absent_text "$create" "**Fallback description**"
  assert_absent_text "$create" "**Fallback title**"

  assert_required_text "$branch" "Do not ask for initials"
  assert_required_text "$branch" "feature/{issue-id-lowercase}-{sanitized-title}"
  assert_required_text "$branch" "If \`AUTO_MODE=true\`, select the first non-empty candidate"
  assert_concepts "$branch" "File-based naming" "AUTO_MODE=true" "first non-empty candidate" "hard blocker without prompting|hard blocker and do not prompt" "AUTO_MODE=false" "ask the user to choose"
  assert_required_text "$branch" "env GIT_TERMINAL_PROMPT=0 GCM_INTERACTIVE=Never"
  assert_required_text "$branch" '. "${CLAUDE_PLUGIN_ROOT}/scripts/lib/shell-helpers.sh" || exit 1'
  assert_required_text "$branch" 'NONINTERACTIVE_GIT_SSH_COMMAND="$(noninteractive_git_ssh_command)" || exit 1'
  assert_required_text "$branch" "GIT_SSH_COMMAND=\"\$NONINTERACTIVE_GIT_SSH_COMMAND\""
  assert_required_text "$state" "env GIT_TERMINAL_PROMPT=0 GCM_INTERACTIVE=Never"

  assert_required_text "$confirmation" "env GH_PROMPT_DISABLED=1 gh pr list"
  assert_required_text "$confirmation" "env GIT_TERMINAL_PROMPT=0 GCM_INTERACTIVE=Never"
  assert_required_text "$confirmation" "shell tool's bounded timeout"
  assert_concepts "$confirmation" "Fresh remote publication" "push" "exits non-zero|fails" "outcome is ambiguous" "Step 10" "without modifying it|never modify it"
  assert_concepts "$confirmation" "Fresh remote publication" "never claim the description was saved" "never suggest blindly repeating" "never continue to \`gh pr create\`|do not continue to \`gh pr create\`" "non-zero"
  assert_absent_text "$confirmation" "The generated description is saved."

}

@test "pr-create remote check exports Git's SSH command with batch mode" {
  init_empty_test_git_repo "$BATS_TEST_TMPDIR/repo"
  cd "$BATS_TEST_TMPDIR/repo"
  real_git=$(command -v git)
  git config --local core.sshCommand 'config-ssh -i key'
  export GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_NOSYSTEM=1
  unset GIT_SSH_COMMAND

  # Execute the documented fresh-remote check with only the network call stubbed.
  check_script="$BATS_TEST_TMPDIR/remote-check.sh"
  awk '
		/^#### Fresh remote$/ { section = 1 }
		section && /^```bash$/ { block = 1; next }
		block && /^```$/ { exit }
		block { print }
	' "$CLAUDE_PLUGIN_ROOT/skills/pr:create/references/state-and-rollback.md" > "$check_script"
  mkdir "$BATS_TEST_TMPDIR/bin"
  cat > "$BATS_TEST_TMPDIR/bin/git" << 'EOF'
#!/usr/bin/env bash
if [ "$1" = ls-remote ]; then
  printf '%s\n' "$GIT_SSH_COMMAND"
else
  exec "$TEST_REAL_GIT" "$@"
fi
EOF
  chmod +x "$BATS_TEST_TMPDIR/bin/git"
  export PATH="$BATS_TEST_TMPDIR/bin:$PATH" TEST_REAL_GIT="$real_git"
  export GIT_SSH="$BATS_TEST_TMPDIR/custom ssh"

  run bash "$check_script"
  [ "$status" -eq 0 ]
  [ "$output" = 'config-ssh -i key -oBatchMode=yes' ]

  run env GIT_SSH_COMMAND='env-ssh -i other-key' bash "$check_script"
  [ "$status" -eq 0 ]
  [ "$output" = 'env-ssh -i other-key -oBatchMode=yes' ]

  git config --local --unset core.sshCommand
  run bash "$check_script"
  [ "$status" -eq 0 ]
  [ "$output" = "'$GIT_SSH' -oBatchMode=yes" ]
}

@test "branch validator rejects shell-active names that Git itself accepts" {
  validator="$BATS_TEST_DIRNAME/../skills/pr:create/scripts/validate-branch-name.sh"
  cd "$BATS_TEST_TMPDIR"

  for hostile in \
    'feature/x;touch-pwned' \
    'feature/x$(touch-pwned)' \
    'feature/x`touch-pwned`' \
    'feature/x&touch-pwned'; do
    git check-ref-format --branch "$hostile"
    run "$validator" "$hostile"
    [ "$status" -ne 0 ]
  done

  [ ! -e touch-pwned ]
  run "$validator" "feature/abc-123_safe"
  [ "$status" -eq 0 ]
  [ "$output" = "feature/abc-123_safe" ]
}

@test "new feature branch starts at immutable entry commit and rollback restores entry checkout" {
  branch_guidance="$BATS_TEST_DIRNAME/../skills/pr:create/references/branch-and-platform-handling.md"
  state_guidance="$BATS_TEST_DIRNAME/../skills/pr:create/references/state-and-rollback.md"
  repo="$BATS_TEST_TMPDIR/repo"
  grep -qF 'git diff --name-only "{base-ref}"...HEAD' "$branch_guidance"
  assert_concepts "$state_guidance" "Mode-Specific Rollback Baseline" "branch creation returns non-zero|branch creation fails" "without deleting any ref|do not delete any ref" "no ownership proof"
  grep -qF "{feature-branch}-recreate-backup-{recreate-input-tip}" "$state_guidance"
  ! grep -qF "If branch creation fails, inspect whether Git created the ref" "$state_guidance" || false

  init_empty_test_git_repo "$repo"
  printf 'base\n' > "$repo/file.txt"
  git -C "$repo" add file.txt
  git -C "$repo" commit -m "base"
  git -C "$repo" branch -M main
  printf 'local\n' >> "$repo/file.txt"
  git -C "$repo" commit -am "local entry work"

  entry_commit=$(git -C "$repo" rev-parse HEAD)
  git -C "$repo" checkout -b feature/preserved "$entry_commit"
  original_commit=$(git -C "$repo" rev-parse HEAD)
  [ "$original_commit" = "$entry_commit" ]
  [ "$(git -C "$repo" show HEAD:file.txt)" = $'base\nlocal' ]

  printf 'rewritten\n' > "$repo/file.txt"
  git -C "$repo" commit -am "simulated rewrite"
  git -C "$repo" reset --hard "$original_commit"
  git -C "$repo" checkout main
  git -C "$repo" branch -d feature/preserved

  [ "$(git -C "$repo" branch --show-current)" = "main" ]
  [ "$(git -C "$repo" rev-parse HEAD)" = "$entry_commit" ]
  ! git -C "$repo" show-ref --verify --quiet refs/heads/feature/preserved || false
}

@test "pr-create accepts --rebase and its --rebase-first alias" {
  run bash -c '
    set -e
    cd "'"$BATS_TEST_DIRNAME"'/.."
    create="skills/pr:create/SKILL.md"
    branch="skills/pr:create/references/branch-and-platform-handling.md"

    pin -E "^argument-hint: .*\[--rebase\]" "$create"
    pin -- "- \`--rebase\` (alias: \`--rebase-first\`) -> set \`REBASE_FIRST=true\`" "$create"
    pin "When \`REBASE_FIRST=true\`" "$create"
    pin "apply the protected/workbench/production branch guard" "$create"
    pin "Before classifying \`{entry-branch}\` as a feature" "$branch"
    assert_concepts "$branch" "Already on a feature branch" "protected" "stop" "do not publish|never publish" "production branch" "development workbench"
  '
  [ "$status" -eq 0 ]
}

@test "pr-create runs Steps 1-4.5 through the read-only preflight helper" {
  run bash -c '
    set -e
    cd "'"$BATS_TEST_DIRNAME"'/.."
    create="skills/pr:create/SKILL.md"
    prevalidation="skills/pr:create/references/pre-validation-checks.md"
    branch="skills/pr:create/references/branch-and-platform-handling.md"

    test -f "skills/pr:create/scripts/pr-create-preflight.py"
    [ "$(grep -c "^## Preflight Helper$" "$create")" -eq 1 ]
    helper_line=$(grep -n "^## Preflight Helper$" "$create" | cut -d: -f1)
    step_one_line=$(grep -n "^## Step 1: Pre-Validation$" "$create" | cut -d: -f1)
    [ "$helper_line" -lt "$step_one_line" ]
    pin "python3 \"\${CLAUDE_PLUGIN_ROOT}/skills/pr:create/scripts/pr-create-preflight.py\"" "$create"
    assert_concepts "$create" "Preflight Helper" "read-only" "JSON" "never \`eval\`|do not \`eval\`" "source"
    assert_concepts "$create" "Preflight Helper" "feature_branch_required" "ref trust boundary" "rerun the helper" "same flags" "--feature-branch"
    pin "starting at \"If they differ, freeze the one effective push endpoint\"" "$create"
    pin "If they differ, freeze the one effective push endpoint" "$branch"
    assert_concepts "$create" "Preflight Helper" "blocked" "stop and report" "matching step reference" "recovery guidance"
    assert_concepts "$create" "rebase-first" "REBASE_FIRST=true" "rerun the helper" "rebased entry state" "do not reuse|never reuse" "hard blocker"
    assert_concepts "$create" "Preflight Helper" "protected-branch guard" "trackbed.baseBranch" "before continuing" "repository instructions" "{feature-branch}"
    assert_concepts "$prevalidation" "^Pre-Validation Checks" "scripts/pr-create-preflight.py" "repository" "change detection check" "first failure" "blocked"
    pin "scripts/pr-create-preflight.py\` performs entry capture" "$branch"
    pin_absent ".git/rebase-merge" "$prevalidation" || exit 1
    pin_absent ".git/MERGE_HEAD" "$prevalidation" || exit 1
  '

  assert_required_contracts_registered pr-create-preflight-helper

  [ "$status" -eq 0 ]
}

@test "the fresh path resolves stack membership at the helper, the reset, each push, and creation" {
  run bash -c '
    set -e
    cd "'"$BATS_TEST_DIRNAME"'/.."
    create="skills/pr:create/SKILL.md"
    recreate="skills/git:recreate-commits/SKILL.md"
    publication="skills/pr:create/references/confirmation-and-creation.md"

    pin_absent "STACK_RESOLVED=\$(" "$create" || exit 1
    assert_concepts "$create" "Reject Stacked Branches" "resolves stack membership" "current feature branch" "scripts/resolve-stack-membership.sh" "before state preservation" "unresolved" "block"

    skip_line=$(grep -nF "skip this initial resolution" "$recreate" | cut -d: -f1)
    initial_line=$(grep -nF "recreate.sh\" stack" "$recreate" | head -1 | cut -d: -f1)
    latest_line=$(grep -nF "recreate.sh\" verify-rewrite " "$recreate" | head -1 | cut -d: -f1)
    drift_line=$(grep -nF "Under \`REQUIRE_UNSTACKED=true\`, any local or server-side membership is state drift" "$recreate" | cut -d: -f1)
    reset_line=$(grep -nF "git reset --hard \"\$RESET_POINT\"" "$recreate" | head -1 | cut -d: -f1)
    [ "$skip_line" -lt "$initial_line" ]
    [ "$latest_line" -lt "$drift_line" ]
    [ "$drift_line" -lt "$reset_line" ]
    assert_concepts "$recreate" "Conductor workspaces" "REQUIRE_UNSTACKED=true" "stop before the reset|stop before resetting" "even in auto mode" "--authorize-history-rewrite"

    pin_absent "LATEST_STACK_RESOLVED" "$publication" || exit 1
    pin_absent "STACK_REVALIDATION_FAILED" "$publication" || exit 1
    [ "$(grep -cF "FINAL_STACK_RESOLVED=" "$publication")" -eq 3 ]
  '

  [ "$status" -eq 0 ]
}

@test "pr-create Step 10 lives in the abort-only reference" {
  run bash -c '
    set -e
    cd "'"$BATS_TEST_DIRNAME"'/.."
    skill_dir="skills/pr:create"

    pin_absent -r "Step 10 from \`state-and-rollback.md\`" "$skill_dir" || exit 1
    pin_absent -r "Step 10 in \`references/state-and-rollback.md\`" "$skill_dir" || exit 1
    pin_absent -r "Step 10 from \`references/state-and-rollback.md\`" "$skill_dir" || exit 1
    [ "$(grep -cF "abort-and-rollback.md" "$skill_dir/references/confirmation-and-creation.md")" -eq 3 ]
    section=$(awk "/^## Step 10: Abort and Rollback Handling\$/{found=1; next} found && /^## /{exit} found" "$skill_dir/SKILL.md")
    pin "Read \`references/abort-and-rollback.md\` and execute its Step 10" <<<"$section"
    [ "$(grep -c "^### 10\.[0-4] " "$skill_dir/references/abort-and-rollback.md")" -eq 5 ]
  '

  [ "$status" -eq 0 ]
}

@test "pr-create keeps well-formed commits only on direct fresh runs without an include commit" {
  run bash -c '
    set -e
    cd "'"$BATS_TEST_DIRNAME"'/.."
    create="skills/pr:create/SKILL.md"

    keep_line=$(grep -n "^### 6.0 Keep Well-Formed Commits$" "$create" | cut -d: -f1)
    confirm_line=$(grep -n "^### 6.1 Confirm Commit Restructuring Approach$" "$create" | cut -d: -f1)
    [ "$keep_line" -lt "$confirm_line" ]
    section=$(awk "/^### 6.0 Keep Well-Formed Commits\$/{found=1; next} found && /^### /{exit} found" "$create")
    pin -- "- \`FRESH_REMOTE_MODE=true\`." <<<"$section"
    pin "\`{uncommitted-disposition}\` is \`none\` or \`excluded-and-stashed\`" <<<"$section"
    assert_concepts "$create" "Keep Well-Formed Commits" "did not include|does not include|without" "--require-generated-description" "trackbed:code:plan-to-pr" "always pass"
    pin "none carries a flag (\`merge\`, \`autosquash\`, \`placeholder\`, or \`ai-attribution\`)" <<<"$section"
    pin "\${CLAUDE_PLUGIN_ROOT}/shared/git/references/commit-conventions.md" <<<"$section"
    assert_concepts "$create" "Keep Well-Formed Commits" "selects \`auto\`" "scripts/resolve-branch-roles.sh" "first Bash argument"
    assert_concepts "$create" "Keep Well-Formed Commits" "none only fixes|none merely fixes" "earlier commit" "for example|such as"
    pin "History: kept {N} existing commits; no rewrite" <<<"$section"
    pin "**Keep existing commits (recommended)**" "$create"
    pin "When Step 6.0 qualified:" "$create"
    pin "label: \"Keep existing commits (recommended)\"" "$create"
    pin "label: \"Narrative\"" "$create"
    pin "Otherwise:" "$create"
    assert_concepts "$create" "Parse Arguments" "keep" "unpublished" "fresh-branch" "pass Step 6.0" "otherwise" "Narrative"
    grep -qF "trackbed:pr:create --base {base-branch} --require-generated-description" \
      "skills/code:plan-to-pr/references/shipping-contract.md"
    grep -qF "trackbed:pr:create --linear-issue {issue-id} --require-generated-description" \
      "skills/linear:issue-to-pr/references/shipping-contract.md"
    assert_concepts docs/shipping.md "Commit History" "direct invocation" "keeps unpublished commits" "commit conventions" "instead of rewriting|without rewriting" "always get the narrative rewrite"
  '

  [ "$status" -eq 0 ]
}

@test "generate-description skips its resolver for a caller-pinned base" {
  guidance="$BATS_TEST_DIRNAME/../skills/pr:generate-description/references/base-branch-resolution.md"
  block="$BATS_TEST_TMPDIR/pinned-base.sh"
  repo="$BATS_TEST_TMPDIR/repo"
  python3 - "$guidance" "$block" << 'PY'
import pathlib
import sys

source = pathlib.Path(sys.argv[1]).read_text()
section = source.split("When both `BASE_BRANCH_OVERRIDE` and `BASE_COMMIT_OVERRIDE` are set", 1)[1]
block = section.split("```bash", 1)[1].split("```", 1)[0]
pathlib.Path(sys.argv[2]).write_text(block)
PY
  ! grep -qF "resolve-base.sh" "$block" || false
  assert_concepts "$guidance" "Base Branch Resolution" "shared plugin script" "BASE_BRANCH_OVERRIDE" "trackbed.baseBranch" "BASE_COMMIT_OVERRIDE" "strict mode"
  init_test_git_repo "$repo"
  cd "$repo"
  pinned=$(git rev-parse HEAD)
  git remote add origin https://github.com/acme/repo.git

  for base in refs/remotes/origin/main refs/heads/main origin/main; do
    BASE_BRANCH_OVERRIDE="$base" BASE_COMMIT_OVERRIDE="$pinned" run bash "$block"
    [ "$status" -eq 0 ]
    [ "$output" = "Base branch: main" ]
  done

  BASE_BRANCH_OVERRIDE=main BASE_COMMIT_OVERRIDE="$(printf 'a%.0s' $(seq 40))" run bash "$block"
  [ "$status" -ne 0 ]
  [[ "$output" == *"Pinned base commit does not resolve locally"* ]] || false
}

@test "PR creation carries bounded independent review evidence through description and publication" {
  run python3 - "$BATS_TEST_DIRNAME/.." << 'PYTEST'
import pathlib
import sys
root = pathlib.Path(sys.argv[1])
create = (root / "skills/pr:create/SKILL.md").read_text()
generate = (root / "skills/pr:generate-description/SKILL.md").read_text()
publish = (root / "skills/pr:create/references/confirmation-and-creation.md").read_text()
hooks = (root / "skills/linear:issue-to-pr/references/shipping-contract.md").read_text()
record = (root / "shared/implementation/references/independent-review.md").read_text()
for skill in (create, generate):
    assert "${CLAUDE_PLUGIN_ROOT}/shared/implementation/references/independent-review.md" in skill
    assert "--independent-review-line <line>" in skill
    assert "Reject duplicate, missing, or malformed values" in skill
    assert "byte-for-byte" in skill
assert "When `ADVERSARIAL_REVIEW=true`, append `--independent-review-line <line>`" in hooks
assert "also pass `--independent-review-line <line>` as one inert quoted argument, unchanged" in create
assert "use only with `--no-update`, and reject it with `--check`" in generate
assert "MISSING REQUIREMENT: independent review record missing or changed" in generate
assert "immediately before any push or `gh pr create`" in publish
assert "missing, changed, duplicate, or stale record blocks publication" in publish
assert "at most 1024 ASCII characters" in record
assert "patch ID against the full committed change" in record and "reviewed tree" in record
PYTEST
  [ "$status" -eq 0 ] || {
    echo "$output"
    false
  }
}

@test "PR creation stages checked documents and uploads them as artifacts after creation" {
  run python3 - "$BATS_TEST_DIRNAME/.." << 'PYTEST'
import pathlib
import sys
root = pathlib.Path(sys.argv[1])
create = (root / "skills/pr:create/SKILL.md").read_text()
artifacts = (root / "skills/pr:create/references/pr-artifacts.md").read_text()
publish = (root / "skills/pr:create/references/confirmation-and-creation.md").read_text()
state = (root / "skills/pr:create/references/state-and-rollback.md").read_text()

assert "[--artifact <file[#name]>]... [--no-artifacts]" in create
assert "`--artifact <file[#name]>` -> append one document to `ARTIFACT_SPECS`" in create
assert "collects no documents on its own; `--artifact` files are still uploaded" in create
assert "${CLAUDE_PLUGIN_ROOT}/scripts/pr-artifacts.py" in create
explicit_stage = create.index('follow “Stage Explicit Artifacts”')
rebase_invocation = create.index('Then invoke `trackbed:pr:rebase` with `--force-push')
assert explicit_stage < rebase_invocation < create.index("### Step 4.7")
assert "Stop on any rejection." in create[explicit_stage:rebase_invocation]
assert "an upload failure never fails or rolls back the Pull Request" in create
assert "such as a prototype, a walkthrough page, or a decision record, and at most one QA, review, or audit report" in create

staging, upload = artifacts.split("## Step 8.6: Upload Artifacts")
assert "before Step 5 can commit anything" in staging
explicit, automatic = staging.split("## Step 4.7: Stage Artifacts")
assert "Any rejection of a `--artifact` file is a hard blocker before rebase or publication" in explicit
assert "--source user" in explicit and "--source user" not in automatic
assert "An exit of 3 means the original may enter Git's include set" in automatic
assert "Before rejecting one based on its content, call `inspect` on its original path" in automatic
assert "If add exits 3, record the diagnostic in `ARTIFACT_INCLUDE_BLOCKERS`" in automatic
assert "continue checking originals for exit 3" in automatic
assert "Skip documents intended for the PR diff before running `inspect`" in automatic
assert "In auto mode, stop before Step 5" in automatic
assert "In manual mode, carry the blockers into Step 5.2" in automatic
assert "offer only **Exclude from PR** and **Abort**" in state
include = state.split('#### If "Commit and include"')[1].split('#### If "Exclude from PR"')[0]
assert include.index("Require `ARTIFACT_INCLUDE_BLOCKERS` to be empty") < include.index("git add -A")
assert "--check-source '{artifact-spec}'" in automatic
assert "each original `ARTIFACT_SPECS` value, including when `NO_ARTIFACTS=true`" in automatic
assert "Never search the rest of the repository or the home directory for candidates." in staging
assert "Keep archived review reports local: every `.context/<workflow>/reviews/` directory" in staging
qualify, order = staging.split("### What To Stage First")
order = order.split("### Check Before Staging")[0]
assert "Pages under `~/.trackbed/diagrams/` and `~/.trackbed/decisions/` that this session generated." in qualify
assert order.index("A prototype or mockup page") < order.index("A decision record or decision page") < order.index("The plan or specification") < order.index("Review output, one document at most")
assert "One QA, review, or audit report, and only when it tells a reviewer what the diff and the description do not" in order
assert "A report whose findings are all fixed does not qualify." in order
assert "Screenshots and recordings are not artifacts." in order
assert "Eligible archived plans elsewhere in `.context/code-plan-to-pr/` can still be collected." in staging
assert "a review or audit report with a finding that is neither fixed nor explicitly accepted" in staging
assert "Read every successful inspection in full before staging it" in staging
assert "Skip a candidate whose inspection result was truncated" in automatic
assert "a security weakness this Pull Request does not fix" in staging
assert "Skip a document when unsure" in staging
assert "a file name is not trusted text" in staging
assert "--file '{path}' --name '{name}' --source workflow --reviewed-sha256 '{sha256}'" in staging
assert "a document that describes a security weakness at all, fixed or not" in staging
assert "Add `--public-ok` only when the document also passes the public repository checks" in staging
assert "exact repository named by the verified Pull Request URL" in staging
assert "gh repo view" not in staging
assert "Never edit the manifest or a staged file by hand" in staging
assert "Run `show` after removal and recompute `ARTIFACT_COUNT` and `{artifact-status}`" in staging
assert "An empty list sets `ARTIFACT_COUNT=0` and skips Step 8.6" in staging
assert "show the refreshed Step 8.1 preview and obtain confirmation again before publishing" in staging
assert "upload --repo-root" not in staging

assert "only after Step 8.4 proved the created Pull Request and captured `{pr-url}`" in upload
assert 'upload --repo-root "{repo-root}" --manifest "{ARTIFACT_MANIFEST}" --pr-url "{pr-url}"' in upload
assert "Never rerun `upload` automatically" in upload
assert "It never sends an `unconfirmed` document again" in upload
assert "Any are in `skipped_visibility`" in upload
assert "zero confirmed and zero unconfirmed uploads" in upload
assert "run `show` on the same manifest" in upload
assert "report the upload outcome as unknown" in upload
assert "including any returned artifact URLs on the verified GitHub host" in upload
assert "only if that destination exposes the control" in upload
assert "An upload failure is not a Pull Request creation failure." in upload

assert publish.count("Artifacts: {artifact-status}") == 3
confirm = publish.split("### 8.2 Confirm Creation")[1].split("### 8.3 Revalidate and Publish the Branch")[0]
assert "refresh the preview, and repeat confirmation with the remaining artifacts" in confirm
create_pr = publish.split("### 8.4")[1].split("### 8.5")[0]
assert "record a warning that the description may show broken images and include it in Step 9" in create_pr
assert "continue to Step 8.6 even if evidence cleanup failed" in create_pr
assert publish.index("### 8.5 Handle PR Creation Failure") < publish.index("### 8.6 Upload Artifacts") < publish.index("## Step 9: Success Output")
PYTEST
  [ "$status" -eq 0 ] || {
    echo "$output"
    false
  }
}

assert_same_in_bash_and_zsh() {
  local expected_status="$1"
  shift
  run bash -c 'bash "$@"' helper "$@"
  [ "$status" -eq "$expected_status" ]
  local bash_output="$output"
  run zsh -c 'bash "$@"' helper "$@"
  [ "$status" -eq "$expected_status" ]
  [ "$output" = "$bash_output" ]
}

@test "history helpers return identical JSON from Bash and zsh" {
  init_single_commit_fixture
  fixup_helper="$BATS_TEST_DIRNAME/../skills/git:fixup/scripts/fixup.sh"
  printf 'feature\n' > 'tracked file.txt'
  git add -- 'tracked file.txt'
  git commit -q -m 'Add tracked file'
  ORIGINAL_TIP=$(git rev-parse HEAD)

  assert_same_in_bash_and_zsh 0 "$fixup_helper" target "$RESET_POINT" 'tracked file.txt'
  [[ "$(jq -r .output <<< "$output")" == *'Add tracked file'* ]] || false

  assert_same_in_bash_and_zsh 0 "$recreate_helper" verify-rewrite feature "$ORIGINAL_TIP" "$RESET_POINT"
  [ "$(jq -r .status <<< "$output")" = ok ]

  assert_same_in_bash_and_zsh 1 "$fixup_helper" branch feature
  [ "$(jq -r .message <<< "$output")" = "Current branch is the base branch 'feature'; fixup rewrites feature-branch history only." ]
}

@test "fixup keeps Git trace diagnostics out of the fixup list" {
  init_single_commit_fixture
  fixup_helper="$BATS_TEST_DIRNAME/../skills/git:fixup/scripts/fixup.sh"
  run --separate-stderr env GIT_TRACE=1 bash "$fixup_helper" fixups "$RESET_POINT"
  [ "$status" -eq 0 ]
  [ -n "$stderr" ]
  [ "$(jq -r .output <<< "$output")" = "" ]
}

@test "fixup protects a configured workbench even with a different resolved base" {
  init_single_commit_fixture
  fixup_helper="$BATS_TEST_DIRNAME/../skills/git:fixup/scripts/fixup.sh"
  export CONDUCTOR_DEFAULT_BRANCH=
  git symbolic-ref refs/remotes/origin/HEAD refs/remotes/origin/main
  git config --local trackbed.baseBranch origin/development
  git switch -q -c development
  git tag development
  printf '%s\n' 'raise RuntimeError("fixture code must not be imported")' > json.py

  run bash "$fixup_helper" branch main
  [ "$status" -eq 1 ]
  [ "$(jq -r .message <<< "$output")" = "Current branch 'development' is protected; fixup rewrites feature-branch history only." ]

  git switch -q -c develop
  run bash "$fixup_helper" branch main
  [ "$status" -eq 0 ]
  [ "$(jq -r .branch <<< "$output")" = develop ]
}

@test "fixup serializes a log above the platform argument limit" {
  fixup_helper="$BATS_TEST_DIRNAME/../skills/git:fixup/scripts/fixup.sh"
  mkdir "$BATS_TEST_TMPDIR/bin"
  cat > "$BATS_TEST_TMPDIR/bin/git" << 'MOCK'
#!/usr/bin/env bash
printf '%01100000d\n' 0
MOCK
  chmod +x "$BATS_TEST_TMPDIR/bin/git"
  run env PATH="$BATS_TEST_TMPDIR/bin:$PATH" bash "$fixup_helper" log main
  [ "$status" -eq 0 ]
  [ "$(jq '.output | length' <<< "$output")" -eq 1100000 ]
}

@test "fixup reports an actual autosquash conflict and preserves the fixup for abort" {
  init_single_commit_fixture
  fixup_helper="$BATS_TEST_DIRNAME/../skills/git:fixup/scripts/fixup.sh"
  printf 'first\n' > feature.txt
  git add -- feature.txt
  git commit -q -m 'Add feature'
  target="$(git rev-parse HEAD)"
  printf 'second\n' > feature.txt
  git commit -qam 'Adjust feature'
  printf 'third\n' > feature.txt
  run bash "$fixup_helper" commit "$target" feature.txt
  [ "$status" -eq 0 ]
  tip="$(git rev-parse HEAD)"

  run --separate-stderr bash "$fixup_helper" autosquash "$RESET_POINT"
  [ "$status" -eq 1 ]
  [ "$(jq -r .message <<< "$output")" = 'Rebase failed due to conflicts between fixup changes and target commit.' ] || {
    printf '%s\n' "$stderr"
    false
  }
  git rebase --abort
  [ "$(git rev-parse HEAD)" = "$tip" ]
}

@test "argv-only JSON serialization works with closed stdin" {
  library="$BATS_TEST_DIRNAME/../scripts/lib/shell-helpers.sh"
  run bash -c 'source "$1"; emit_json_object missing str:status ok <&-' shell "$library"
  [ "$status" -eq 0 ]
  [ "$(jq -r .status <<< "$output")" = ok ]
}
