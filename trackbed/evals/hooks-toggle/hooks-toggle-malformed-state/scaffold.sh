#!/usr/bin/env bash
set -euo pipefail

case_dir=$(cd "$(dirname "$0")" && pwd)
# shellcheck source=../../_lib/git-fixture.sh
. "$case_dir/../../_lib/git-fixture.sh"

fixture_init "$case_dir/../_project"
fixture_branch "fixture/hook-state"
printf '%s\n' '{"disabled":["block-rm-rf",]}' > hook-state.json
fixture_git add hook-state.json
fixture_git commit --quiet --message "Set the disposable hook state"
