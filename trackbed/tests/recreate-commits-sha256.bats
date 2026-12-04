#!/usr/bin/env bats

load 'test_helper/common'

bats_require_minimum_version 1.5.0

@test "commit recreation resolves, verifies, rewrites and pushes SHA-256 commits" {
  local repo_root tmp_dir
  repo_root="$(cd "$BATS_TEST_DIRNAME/.." && pwd)"
  tmp_dir="$BATS_TEST_TMPDIR"
  local helper="$repo_root/skills/git:recreate-commits/scripts/recreate.sh"
  local resolver="$repo_root/scripts/resolve-base.sh"
  local sha256_remote="$tmp_dir/sha256.git"
  local sha256_work="$tmp_dir/sha256-work"
  init_empty_test_git_repo "$sha256_remote" --bare --object-format=sha256
  init_empty_test_git_repo "$sha256_work" --object-format=sha256 -b main
  cd "$sha256_work"
  git remote add origin "$sha256_remote"
  git commit --allow-empty -qm "base"
  git push -q -u origin main
  git switch -q -c feature
  printf 'feature\n' >feature.txt
  git add feature.txt
  git commit -qm "feature"
  git push -q -u origin feature

  local tip base base_branch reset_point original_tip state bad_state message_file
  tip="$(git rev-parse HEAD)"
  base="$(git rev-parse main)"
  [ "${#tip}" -eq 64 ]
  [ "${#base}" -eq 64 ]

  run "$resolver" --base "$base" --format json
  [ "$status" -eq 0 ]
  [ "$(jq -er .base_ref <<<"$output")" = "$base" ]
  run "$resolver" --base main --base-commit "${base:0:40}"
  [ "$status" -eq 1 ]
  [[ "$output" == *"--base-commit must be a full 64-character lowercase commit OID"* ]] || false
  run bash -O nocasematch "$resolver" --base main --base-commit "$(tr 'a-f' 'A-F' <<<"$base")"
  [ "$status" -eq 1 ]
  [[ "$output" == *"--base-commit must be a full 64-character lowercase commit OID"* ]] || false

  run bash "$helper" base --base main --base-commit "$base"
  [ "$status" -eq 0 ]
  base_branch="$(jq -er .base.base_branch <<<"$output")"
  reset_point="$(jq -er .base.reset_point <<<"$output")"
  original_tip="$(jq -er .base.original_tip <<<"$output")"
  [ "$base_branch" = main ]
  [ "$reset_point" = "$base" ]
  [ "$original_tip" = "$tip" ]

  run --separate-stderr bash "$helper" push-target "${original_tip:0:40}" "$base_branch" ""
  [ "$status" -eq 1 ]
  [[ "$stderr" == *"--original-tip must be a full 64-character lowercase commit OID"* ]] || false
  run env TMPDIR="$tmp_dir" bash "$helper" push-target "$original_tip" "$base_branch" ""
  [ "$status" -eq 0 ]
  [ "$(jq -er .lease_oid <<<"$output")" = "$tip" ]
  state="$(jq -er .push_state <<<"$output")"

  run --separate-stderr bash "$helper" verify-rewrite feature "$original_tip" "${reset_point:0:40}"
  [ "$status" -eq 1 ]
  [[ "$stderr" == *"--reset-point must be a full 64-character lowercase commit OID"* ]] || false
  run bash "$helper" verify-rewrite feature "$original_tip" "$reset_point"
  [ "$status" -eq 0 ]

  message_file="$tmp_dir/message"
  printf 'Recreated feature\n' >"$message_file"
  run bash "$helper" single-commit "$original_tip" "$reset_point" "$message_file"
  [ "$status" -eq 0 ]
  [ "$(git rev-parse HEAD)" != "$tip" ]

  bad_state="$tmp_dir/wrong-length-state"
  printf '%s\0' feature "$sha256_remote" refs/heads/feature "${tip:0:40}" >"$bad_state"
  run bash "$helper" push "$bad_state"
  [ "$status" -eq 1 ]
  [ "$(jq -er .message <<<"$output")" = "The frozen push lease must be a full 64-character lowercase commit OID." ]
  [ "$(git --git-dir="$sha256_remote" rev-parse refs/heads/feature)" = "$tip" ]
  run bash "$helper" push "$state"
  [ "$status" -eq 0 ]
  [ "$(git --git-dir="$sha256_remote" rev-parse refs/heads/feature)" = "$(git rev-parse HEAD)" ]
}
