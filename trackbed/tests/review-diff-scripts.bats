#!/usr/bin/env bats

load 'test_helper/common'

setup() {
	SCRIPT_DIR="$(cd "$BATS_TEST_DIRNAME/.." && pwd)/scripts"
	TMP_DIR="$(mktemp -d)"
	ORIGIN="$TMP_DIR/origin.git"
	WORK="$TMP_DIR/work"
	BIN_DIR="$TMP_DIR/bin"
	mkdir -p "$BIN_DIR"
	write_no_pr_gh
	export PATH="$BIN_DIR:$PATH"

	init_test_git_repo "$WORK" --origin "$ORIGIN"
	cd "$WORK"
	git remote set-head origin main >/dev/null 2>&1
	git switch -c feature >/dev/null 2>&1
}

teardown() {
	if [ -n "$TMP_DIR" ] && [ -d "$TMP_DIR" ]; then
		rm -rf "$TMP_DIR"
	fi
}

write_no_pr_gh() {
	cat >"$BIN_DIR/gh" <<'GH'
#!/bin/sh
echo "no pull requests found for branch \"$(git branch --show-current)\"" >&2
exit 1
GH
	chmod +x "$BIN_DIR/gh"
}

@test "resolve-base resolves origin HEAD and merge base" {
	run "$SCRIPT_DIR/resolve-base.sh"

	[ "$status" -eq 0 ]
	[[ "$output" == *"BASE_BRANCH=main"* ]] || false
	[[ "$output" == *"BASE_REF=refs/remotes/origin/main"* ]] || false
	[[ "$output" == *"MERGE_BASE="* ]] || false
}

@test "resolve-base strict mode fails when fetch fails" {
	git fetch origin main >/dev/null 2>&1
	git remote set-url origin "$TMP_DIR/missing-origin.git"

	run "$SCRIPT_DIR/resolve-base.sh" --strict

	[ "$status" -eq 1 ]
	[[ "$output" == *"Failed to fetch origin/main"* ]] || false
}

@test "resolve-base can tolerate fetch failure when cached ref exists" {
	git fetch origin main >/dev/null 2>&1
	git remote set-url origin "$TMP_DIR/missing-origin.git"

	run "$SCRIPT_DIR/resolve-base.sh" --tolerate-fetch-failure

	[ "$status" -eq 0 ]
	[[ "$output" == *"BASE_BRANCH=main"* ]] || false
	[[ "$output" == *"Warning: failed to fetch origin/main"* ]] || false
}

@test "collect-review-diff includes committed staged unstaged and untracked files" {
	printf 'committed\n' >committed.txt
	git add committed.txt
	git commit -m "feature commit" >/dev/null

	printf 'staged\n' >staged.txt
	git add staged.txt

	printf 'base\nunstaged\n' >tracked.txt
	printf 'untracked\n' >untracked.txt

	run bash -c '
    set -e
    eval "$("'"$SCRIPT_DIR"'/collect-review-diff.sh")"
    printf "%s\n" "$CHANGED_FILES"
  '

	[ "$status" -eq 0 ]
	[ "$output" = $'committed.txt\nstaged.txt\ntracked.txt\nuntracked.txt' ]
}

@test "collect-review-diff excludes development trunk commits when production main is remote default" {
	git switch -q -c development main
	printf 'trunk\n' > development.txt
	git add development.txt
	git commit -qm 'Add development work'
	git push -q origin development
	git switch -q feature
	git merge -q --ff-only development
	printf 'feature\n' > feature.txt
	git add feature.txt
	git commit -qm 'Add feature work'
	git config --local trackbed.baseBranch development

	run env CONDUCTOR_DEFAULT_BRANCH=main "$SCRIPT_DIR/collect-review-diff.sh"

	[ "$status" -eq 0 ]
	eval "$output"
	[ "$BASE_BRANCH" = development ]
	[ "$CHANGED_FILES" = feature.txt ]
}

@test "collect-review-diff keeps a caller-pinned base without refetching" {
	local pinned_base
	pinned_base="$(git rev-parse refs/remotes/origin/main)"
	printf 'committed\n' >committed.txt
	git add committed.txt
	git commit -m "feature commit" >/dev/null
	git remote set-url origin "$TMP_DIR/missing-origin.git"

	run "$SCRIPT_DIR/collect-review-diff.sh" --base main --base-commit "$pinned_base"

	[ "$status" -eq 0 ]
	eval "$output"
	[ "$BASE_REF" = "$pinned_base" ]
	[ "$BASE_BRANCH" = "main" ]
	[ "$CHANGED_FILES" = "committed.txt" ]
}

@test "collect-review-diff scopes an explicit local commit base without fetching a branch" {
	printf 'first\n' >first.txt
	git add first.txt
	git commit -m "first feature commit" >/dev/null
	local pre_batch_commit
	pre_batch_commit="$(git rev-parse HEAD)"
	printf 'remediation\n' >remediation.txt
	git add remediation.txt
	git commit -m "remediation commit" >/dev/null
	git remote set-url origin "$TMP_DIR/missing-origin.git"

	run "$SCRIPT_DIR/collect-review-diff.sh" --base "$pre_batch_commit" --strict --format json --exclude-review-artifacts

	[ "$status" -eq 0 ]
	COLLECTED_JSON="$output" PRE_BATCH_COMMIT="$pre_batch_commit" python3 - <<'PY'
import json
import os

data = json.loads(os.environ["COLLECTED_JSON"])
assert data["base_ref"] == os.environ["PRE_BATCH_COMMIT"], data
assert data["base_branch"] == "", data
assert data["merge_base"] == os.environ["PRE_BATCH_COMMIT"], data
assert data["changed_files"] == ["remediation.txt"], data
PY
}

@test "collect-review-diff emits JSON for structured consumers" {
	printf 'committed\n' >committed.txt
	git add committed.txt
	git commit -m "feature commit" >/dev/null

	printf 'staged\n' >staged.txt
	git add staged.txt

	printf 'base\nunstaged\n' >tracked.txt
	printf 'untracked\n' >untracked.txt

	run "$SCRIPT_DIR/collect-review-diff.sh" --format json

	[ "$status" -eq 0 ]
	COLLECTED_JSON="$output" python3 - <<'PY'
import json
import os
import sys

data = json.loads(os.environ["COLLECTED_JSON"])
expected_changed_files = [
    "committed.txt",
    "staged.txt",
    "tracked.txt",
    "untracked.txt",
]
assert data["base_ref"] == "refs/remotes/origin/main", data
assert data["base_branch"] == "main", data
assert isinstance(data["merge_base"], str) and data["merge_base"], data
assert data["changed_files"] == expected_changed_files, data
PY
}

@test "collect-review-diff emits collected fields directly as NUL-delimited values" {
	local fields="$TMP_DIR/collected-fields"
	printf 'committed\n' >committed.txt
	git add committed.txt
	git commit -m "feature commit" >/dev/null

	printf 'staged\n' >staged.txt
	git add staged.txt

	printf 'base\nunstaged\n' >tracked.txt
	printf 'untracked\n' >untracked.txt

	run bash -c '"$1" --format nul >"$2"' \
		_ "$SCRIPT_DIR/collect-review-diff.sh" "$fields"

	[ "$status" -eq 0 ]
	run bash -c '
    if ! {
      IFS= read -r -d "" base_ref &&
        IFS= read -r -d "" base_branch &&
        IFS= read -r -d "" merge_base &&
        IFS= read -r -d "" changed_files &&
        IFS= read -r -d "" stack_context
    } <"$1"; then
      exit 1
    fi
    [ "$base_ref" = "refs/remotes/origin/main" ]
    [ "$base_branch" = "main" ]
    [ -n "$merge_base" ]
    [ "$changed_files" = "$2" ]
    [ -z "$stack_context" ]
  ' _ "$fields" $'committed.txt\nstaged.txt\ntracked.txt\nuntracked.txt'
	[ "$status" -eq 0 ]
}

@test "collect-review-diff NUL output preserves hostile values without evaluating them" {
	local fields="$TMP_DIR/hostile-collected-fields"
	local pwned="$WORK/nul-output-pwned"
	local hostile='$(touch${IFS}nul-output-pwned)'
	printf 'hostile\n' >"$hostile"

	run bash -c '"$1" --format nul >"$2"' \
		_ "$SCRIPT_DIR/collect-review-diff.sh" "$fields"

	[ "$status" -eq 0 ]
	[ ! -e "$pwned" ]
	FIELDS_FILE="$fields" HOSTILE_FILE="$hostile" python3 - <<'PY'
import os
from pathlib import Path

fields = Path(os.environ["FIELDS_FILE"]).read_bytes().split(b"\0")
assert fields[0] == b"refs/remotes/origin/main", fields
assert fields[1] == b"main", fields
assert fields[2], fields
assert fields[3] == os.environ["HOSTILE_FILE"].encode(), fields
assert fields[4] == b"", fields
assert fields[5:] == [b""], fields
PY
	[ ! -e "$pwned" ]
}

@test "collect-review-diff decodes validated JSON fields once without evaluating content" {
	local decoded="$TMP_DIR/decoded-fields"
	local pwned="$TMP_DIR/decoder-pwned"
	local fixture
	fixture=$(PWNED_FILE="$pwned" python3 - <<'PY'
import json
import os

print(json.dumps({
    "base_ref": "refs/remotes/origin/main",
    "base_branch": "main branch\n$(touch${IFS}" + os.environ["PWNED_FILE"] + ")",
    "merge_base": "abc 123",
    "changed_files": ["space name.txt", "nested/line\nbreak.txt", "$(false)"],
}, separators=(",", ":")))
PY
)

	run bash -c 'printf "%s" "$1" | "$2" --decode-json >"$3"' \
		_ "$fixture" "$SCRIPT_DIR/collect-review-diff.sh" "$decoded"

	[ "$status" -eq 0 ]
	run bash -c '
    if ! {
      IFS= read -r -d "" base_ref &&
        IFS= read -r -d "" base_branch &&
        IFS= read -r -d "" merge_base &&
        IFS= read -r -d "" changed_files
    } <"$1"; then
      exit 1
    fi
    [ "$base_ref" = "$2" ]
    [ "$base_branch" = "$3" ]
    [ "$merge_base" = "$4" ]
    [ "$changed_files" = "$5" ]
  ' _ "$decoded" \
		'refs/remotes/origin/main' \
		$'main branch\n$(touch${IFS}'"$pwned"')' \
		'abc 123' \
		$'space name.txt\nnested/line\nbreak.txt\n$(false)'
	[ "$status" -eq 0 ]
	DECODED_FILE="$decoded" PWNED_FILE="$pwned" python3 - <<'PY'
import os
from pathlib import Path

fields = Path(os.environ["DECODED_FILE"]).read_bytes().split(b"\0")
assert fields == [
    b"refs/remotes/origin/main",
    b"main branch\n$(touch${IFS}" + os.environ["PWNED_FILE"].encode() + b")",
    b"abc 123",
    b"space name.txt\nnested/line\nbreak.txt\n$(false)",
    b"",
], fields
assert not Path(os.environ["PWNED_FILE"]).exists()
PY
}

@test "collect-review-diff decoder rejects malformed and missing JSON fields" {
	run bash -c 'printf "%s" "$1" | "$2" --decode-json' \
		_ '{not-json' "$SCRIPT_DIR/collect-review-diff.sh"
	[ "$status" -eq 1 ]
	[[ "$output" == *"Invalid collect-review-diff JSON output"* ]] || false

	run bash -c 'printf "%s" "$1" | "$2" --decode-json' \
		_ '{"base_ref":"origin/main","base_branch":"main","changed_files":[]}' \
		"$SCRIPT_DIR/collect-review-diff.sh"
	[ "$status" -eq 1 ]
	[[ "$output" == *"field 'merge_base' must be a string"* ]] || false
}

@test "collect-review-diff decoder rejects wrong field types" {
	run bash -c 'printf "%s" "$1" | "$2" --decode-json' \
		_ '{"base_ref":[],"base_branch":"main","merge_base":"abc","changed_files":[]}' \
		"$SCRIPT_DIR/collect-review-diff.sh"
	[ "$status" -eq 1 ]
	[[ "$output" == *"field 'base_ref' must be a string"* ]] || false

	run bash -c 'printf "%s" "$1" | "$2" --decode-json' \
		_ '{"base_ref":"origin/main","base_branch":"main","merge_base":"abc","changed_files":["ok",7]}' \
		"$SCRIPT_DIR/collect-review-diff.sh"
	[ "$status" -eq 1 ]
	[[ "$output" == *"field 'changed_files' must be a string list"* ]] || false

	run bash -c 'printf "%s" "$1" | "$2" --decode-json' \
		_ '{"base_ref":"origin/main","base_branch":"main\u0000evil","merge_base":"abc","changed_files":[]}' \
		"$SCRIPT_DIR/collect-review-diff.sh"
	[ "$status" -eq 1 ]
	[[ "$output" == *"field 'base_branch' must not contain NUL"* ]] || false
}

@test "collect-review-diff propagates resolver failure" {
	git remote set-url origin "$TMP_DIR/missing-origin.git"

	run "$SCRIPT_DIR/collect-review-diff.sh" --strict --format json

	[ "$status" -eq 1 ]
	[[ "$output" == *"Base resolution failed; see the message above and stop."* ]] || false
}

@test "collect-review-diff NUL output propagates resolver failure without partial fields" {
	local fields="$TMP_DIR/failed-collected-fields"
	git remote set-url origin "$TMP_DIR/missing-origin.git"

	run bash -c '"$1" --strict --format nul >"$2"' \
		_ "$SCRIPT_DIR/collect-review-diff.sh" "$fields"

	[ "$status" -eq 1 ]
	[[ "$output" == *"Base resolution failed; see the message above and stop."* ]] || false
	[ ! -s "$fields" ]
}

@test "collect-review-diff parses JSON resolver output without eval" {
	local fake_scripts="$TMP_DIR/fake-scripts"
	local pwned="$TMP_DIR/collect-pwned"
	local merge_base
	merge_base="$(git merge-base refs/remotes/origin/main HEAD)"
	mkdir -p "$fake_scripts/lib"
	cp "$SCRIPT_DIR/collect-review-diff.sh" "$fake_scripts/collect-review-diff.sh"
	cp "$SCRIPT_DIR/lib/shell-helpers.sh" "$SCRIPT_DIR/lib/review-artifacts.sh" "$fake_scripts/lib/"
	cat >"$fake_scripts/resolve-base.sh" <<'SH'
#!/usr/bin/env bash
if [ "${1-}" != "--format" ] || [ "${2-}" != "json" ]; then
  echo "expected JSON format request" >&2
  exit 2
fi
python3 - <<'PY'
import json
import os

print(json.dumps({
    "base_ref": "refs/remotes/origin/main",
    "base_branch": "main$(touch${IFS}$PWNED_FILE)",
    "merge_base": os.environ["MERGE_BASE_FOR_TEST"],
    "after_commit": "",
    "reset_point": "",
    "original_tip": "",
    "backup_ref": "",
}, separators=(",", ":")))
PY
SH
	chmod +x "$fake_scripts/resolve-base.sh"
	export MERGE_BASE_FOR_TEST="$merge_base"
	export PWNED_FILE="$pwned"

	run "$fake_scripts/collect-review-diff.sh" --format json

	[ "$status" -eq 0 ]
	COLLECTED_JSON="$output" python3 - <<'PY'
import json
import os

data = json.loads(os.environ["COLLECTED_JSON"])
assert data["base_ref"] == "refs/remotes/origin/main", data
assert "touch" in data["base_branch"], data
PY
	[ ! -e "$pwned" ]
}

@test "collect-review-diff excludes canonical review artifacts only when asked" {
	local expected
	printf 'committed\n' >committed.txt
	mkdir -p docs
	printf 'nested\n' >docs/REVIEW_OVERVIEW.md
	git add committed.txt docs/REVIEW_OVERVIEW.md
	git commit -m "feature commit" >/dev/null

	printf 'report\n' >REVIEW_OVERVIEW.md
	printf 'plan\n' >PR_PLAN_W03A_EXAMPLE.md
	printf 'baseline\n' >QA_BASELINE.json
	printf 'source\n' >REVIEW_OVERVIEW_helper.md

	run "$SCRIPT_DIR/collect-review-diff.sh"
	[ "$status" -eq 0 ]
	eval "$output"
	expected="$(printf '%s\n' committed.txt docs/REVIEW_OVERVIEW.md \
		PR_PLAN_W03A_EXAMPLE.md QA_BASELINE.json REVIEW_OVERVIEW.md \
		REVIEW_OVERVIEW_helper.md | sort)"
	[ "$CHANGED_FILES" = "$expected" ]

	run "$SCRIPT_DIR/collect-review-diff.sh" --exclude-review-artifacts
	[ "$status" -eq 0 ]
	eval "$output"
	expected="$(printf '%s\n' committed.txt REVIEW_OVERVIEW_helper.md | sort)"
	[ "$CHANGED_FILES" = "$expected" ]
}

@test "collect-review-diff retains a rename source when its destination is protected" {
	mkdir docs
	git mv tracked.txt docs/REVIEW_OVERVIEW.md
	git commit -m "Move tracked file" >/dev/null

	run "$SCRIPT_DIR/collect-review-diff.sh" --exclude-review-artifacts
	[ "$status" -eq 0 ]
	eval "$output"
	[ "$CHANGED_FILES" = tracked.txt ]
}

@test "collect-review-diff never lists an untracked visual report page" {
	printf 'tracked page\n' >QA_REPORT.html
	git add QA_REPORT.html
	git commit -m "feature commit" >/dev/null
	printf 'tracked page, edited\n' >QA_REPORT.html

	mkdir -p siw docs siw/notes
	printf 'page\n' >REVIEW_OVERVIEW.html
	printf 'page\n' >DEPRECATION_PLAN_old-api.html
	printf 'page\n' >siw/AUDIT_SPEC_REPORT.html
	printf 'report\n' >REVIEW_OVERVIEW.md
	printf 'ui\n' >index.html
	printf 'ui\n' >docs/REVIEW_OVERVIEW.html
	printf 'ui\n' >siw/notes/REVIEW_OVERVIEW.html
	printf 'ui\n' >REVIEW_OVERVIEW.html.bak

	# Without any option: pages at the root and directly under siw/ drop; the
	# Markdown report, a tracked file with a page name, nested files, and other
	# HTML stay in scope.
	run "$SCRIPT_DIR/collect-review-diff.sh"
	[ "$status" -eq 0 ]
	eval "$output"
	expected="$(printf '%s\n' QA_REPORT.html REVIEW_OVERVIEW.html.bak REVIEW_OVERVIEW.md \
		docs/REVIEW_OVERVIEW.html index.html siw/notes/REVIEW_OVERVIEW.html | sort)"
	[ "$CHANGED_FILES" = "$expected" ]
}

@test "collect-review-diff keeps untracked pages in scope when the artifact list is absent" {
	local fake_scripts="$BATS_TEST_TMPDIR/scripts-without-list"
	mkdir -p "$fake_scripts"
	cp -R "$SCRIPT_DIR/." "$fake_scripts/"
	printf 'committed\n' >committed.txt
	git add committed.txt
	git commit -m "feature commit" >/dev/null
	printf 'page\n' >REVIEW_OVERVIEW.html

	run "$fake_scripts/collect-review-diff.sh"
	[ "$status" -eq 0 ]
	eval "$output"
	# The script's sort follows the runner's locale, so compare in C order.
	[ "$(printf '%s\n' "$CHANGED_FILES" | LC_ALL=C sort)" = $'REVIEW_OVERVIEW.html\ncommitted.txt' ]
}

@test "collect-review-diff filtering does not evaluate hostile file names" {
	printf 'committed\n' >committed.txt
	git add committed.txt
	git commit -m "feature commit" >/dev/null
	printf 'report\n' >REVIEW_OVERVIEW.md
	printf 'hostile\n' >'$(touch${IFS}filter-pwned).md'

	run "$SCRIPT_DIR/collect-review-diff.sh" --exclude-review-artifacts --format json

	[ "$status" -eq 0 ]
	[ ! -e filter-pwned ]
	COLLECTED_JSON="$output" python3 - <<'PY'
import json
import os

data = json.loads(os.environ["COLLECTED_JSON"])
assert data["changed_files"] == [
    "$(touch${IFS}filter-pwned).md",
    "committed.txt",
], data
PY
}

@test "collect-review-diff accepts an absent or untracked local review artifact" {
	printf 'committed\n' >committed.txt
	git add committed.txt
	git commit -m "feature commit" >/dev/null

	run "$SCRIPT_DIR/collect-review-diff.sh" \
		--require-local-artifact OVERENGINEERING_REVIEW_OVERVIEW.md
	[ "$status" -eq 0 ]
	eval "$output"
	[ "$CHANGED_FILES" = "committed.txt" ]

	printf 'previous review\n' >OVERENGINEERING_REVIEW_OVERVIEW.md

	run "$SCRIPT_DIR/collect-review-diff.sh" --exclude-review-artifacts \
		--require-local-artifact OVERENGINEERING_REVIEW_OVERVIEW.md
	[ "$status" -eq 0 ]
	eval "$output"
	[ "$CHANGED_FILES" = "committed.txt" ]
}

@test "collect-review-diff rejects branch-controlled previous-review state" {
	local artifact=OVERENGINEERING_REVIEW_OVERVIEW.md
	local trust_message="must be an untracked local workflow artifact"

	printf 'staged report\n' >"$artifact"
	git add "$artifact"
	run "$SCRIPT_DIR/collect-review-diff.sh" --require-local-artifact "$artifact"
	[ "$status" -eq 1 ]
	[[ "$output" == *"$artifact $trust_message"* ]] || false

	git commit -m "commit review report" >/dev/null
	run "$SCRIPT_DIR/collect-review-diff.sh" --require-local-artifact "$artifact"
	[ "$status" -eq 1 ]
	[[ "$output" == *"$trust_message"* ]] || false

	git rm -q "$artifact"
	git commit -m "remove review report" >/dev/null
	ln -s /etc/passwd "$artifact"
	run "$SCRIPT_DIR/collect-review-diff.sh" --require-local-artifact "$artifact"
	[ "$status" -eq 1 ]
	[[ "$output" == *"$trust_message"* ]] || false

	rm "$artifact"
	mkdir "$artifact"
	run "$SCRIPT_DIR/collect-review-diff.sh" --require-local-artifact "$artifact"
	[ "$status" -eq 1 ]
	[[ "$output" == *"$trust_message"* ]] || false
}

@test "collect-review-diff fails closed without the canonical artifact list" {
	local fake_scripts="$TMP_DIR/no-hooks/scripts"
	mkdir -p "$fake_scripts/lib"
	cp "$SCRIPT_DIR/collect-review-diff.sh" "$fake_scripts/collect-review-diff.sh"
	cp "$SCRIPT_DIR/lib/shell-helpers.sh" "$SCRIPT_DIR/lib/review-artifacts.sh" "$fake_scripts/lib/"

	run "$fake_scripts/collect-review-diff.sh" --exclude-review-artifacts

	[ "$status" -eq 1 ]
	[[ "$output" == *"Review artifact list not found"* ]] || false
	[[ "$output" == *"refusing to filter review scope without it"* ]] || false
}

@test "collect-review-diff rejects review-preparation options in decoder mode" {
	run bash -c 'printf "%s" "$1" | "$2" --decode-json --exclude-review-artifacts' \
		_ '{}' "$SCRIPT_DIR/collect-review-diff.sh"
	[ "$status" -eq 1 ]
	[[ "$output" == *"--decode-json cannot be combined with collection options"* ]] || false

	run bash -c 'printf "%s" "$1" | "$2" --decode-json --format nul' \
		_ '{}' "$SCRIPT_DIR/collect-review-diff.sh"
	[ "$status" -eq 1 ]
	[[ "$output" == *"--decode-json cannot be combined with collection options"* ]] || false

	run bash -c 'printf "%s" "$1" | "$2" --decode-json --require-local-artifact "$3"' \
		_ '{}' "$SCRIPT_DIR/collect-review-diff.sh" OVERENGINEERING_REVIEW_OVERVIEW.md
	[ "$status" -eq 1 ]
	[[ "$output" == *"--decode-json cannot be combined with collection options"* ]] || false

	run "$SCRIPT_DIR/collect-review-diff.sh" --require-local-artifact
	[ "$status" -eq 1 ]
	[[ "$output" == *"--require-local-artifact requires a value"* ]] || false
}

# Two local gh-stack layers on main with no Pull Requests: layer-b is checked
# out on top of layer-a. A github.com remote lets the stack helper consult the
# mocked gh while origin stays the local bare repository.
setup_unsubmitted_stack() {
	git remote add github https://github.com/acme/demo.git
	git switch -q -c layer-a main
	printf 'a\n' >a.txt
	git add a.txt
	git commit -qm 'Add layer a'
	git switch -q -c layer-b
	printf 'b\n' >b.txt
	git add b.txt
	git commit -qm 'Add layer b'
	MOCK_STACK_VIEW=$(printf '{"trunk":"main","currentBranch":"layer-b","branches":[{"name":"layer-a","base":"%s","isMerged":false,"needsRebase":false},{"name":"layer-b","base":"%s","isMerged":false,"needsRebase":false}]}' \
		"$(git rev-parse main)" "$(git rev-parse layer-a)")
	export MOCK_STACK_VIEW
	cat >"$BIN_DIR/gh" <<'GH'
#!/bin/sh
case "$1 $2" in
"stack --version") echo "gh stack version 0.2.1" ;;
"stack view") printf '%s\n' "$MOCK_STACK_VIEW" ;;
"pr list") echo "[]" ;;
"pr view")
	echo "no pull requests found for branch \"$(git branch --show-current)\"" >&2
	exit 1
	;;
*) exit 97 ;;
esac
GH
	chmod +x "$BIN_DIR/gh"
}

@test "collect-review-diff reviews an unsubmitted gh-stack layer against its parent" {
	setup_unsubmitted_stack

	run bash -c '
    "$1" --stack-context --format nul >"$2" || exit 1
    {
      IFS= read -r -d "" base_ref &&
        IFS= read -r -d "" base_branch &&
        IFS= read -r -d "" merge_base &&
        IFS= read -r -d "" changed_files &&
        IFS= read -r -d "" stack_context
    } <"$2" || exit 1
    printf "%s\n%s\n%s\n" "$base_ref" "$base_branch" "$changed_files"
    printf "%s" "$stack_context" >"$3"
  ' _ "$SCRIPT_DIR/collect-review-diff.sh" "$TMP_DIR/fields" "$TMP_DIR/context.json"

	[ "$status" -eq 0 ]
	[ "$output" = "$(git rev-parse layer-a)"$'\nlayer-a\nb.txt' ]
	CONTEXT_FILE="$TMP_DIR/context.json" LAYER_A="$(git rev-parse layer-a)" python3 - <<'PY'
import json
import os
from pathlib import Path

context = json.loads(Path(os.environ["CONTEXT_FILE"]).read_text())
assert (context["state"], context["source"], context["position"], context["size"]) == ("stacked", "gh-stack", 2, 2), context
assert context["review_base"] == {"branch": "layer-a", "commit": os.environ["LAYER_A"]}, context
PY
}

@test "collect-review-diff accepts an unsubmitted bottom layer without a pinned commit" {
	setup_unsubmitted_stack
	git switch -q layer-a
	MOCK_STACK_VIEW=$(printf '{"trunk":"main","currentBranch":"layer-a","branches":[{"name":"layer-a","base":"%s","isMerged":false,"needsRebase":false},{"name":"layer-b","base":"%s","isMerged":false,"needsRebase":false}]}' \
		"$(git rev-parse main)" "$(git rev-parse layer-a)")
	export MOCK_STACK_VIEW

	run "$SCRIPT_DIR/collect-review-diff.sh" --stack-context

	[ "$status" -eq 0 ]
	eval "$output"
	[ "$BASE_BRANCH" = main ]
	[ "$CHANGED_FILES" = a.txt ]
	[[ "$STACK_CONTEXT" == *'"review_base":{"branch":"main","commit":null}'* ]] || false
}

@test "collect-review-diff keeps an explicit base over the stack base" {
	setup_unsubmitted_stack
	MOCK_STACK_VIEW=${MOCK_STACK_VIEW/layer-a/café}

	run env PYTHONIOENCODING=ascii "$SCRIPT_DIR/collect-review-diff.sh" --stack-context --base main

	[ "$status" -eq 0 ]
	eval "$output"
	[ "$BASE_BRANCH" = main ]
	[ "$CHANGED_FILES" = $'a.txt\nb.txt' ]
	[[ "$STACK_CONTEXT" == *'"state":"stacked"'* ]] || false
	[[ "$STACK_CONTEXT" == *'"review_base":{"branch":"caf\u00e9"'* ]] || false
}

@test "hindsight prints the current stack layer scope for later shell calls" {
	setup_unsubmitted_stack
	local parent
	parent=$(git rev-parse layer-a)
	mkdir child
	cd child

	run env CLAUDE_PLUGIN_ROOT="$SCRIPT_DIR/.." python3 -c '
from pathlib import Path
import os
import subprocess

skill = Path(os.environ["CLAUDE_PLUGIN_ROOT"]) / "skills" / "pr:hindsight" / "SKILL.md"
block = skill.read_text().split("```bash\n", 1)[1].split("```", 1)[0]
subprocess.run(["bash", "-c", block], check=True)
'
	[ "$status" -eq 0 ]
	[[ "$output" == *"Repository root: $(git rev-parse --show-toplevel)"* ]] || false
	[[ "$output" == *"Base ref: $parent"* ]] || false
	[[ "$output" == *"Merge base: $parent"* ]] || false
	[[ "$output" == *'"state":"stacked"'* ]] || false
	[[ "$output" == *$'Changed paths:\nb.txt' ]] || false
}

@test "collect-review-diff embeds the stack context object in JSON output" {
	setup_unsubmitted_stack

	run "$SCRIPT_DIR/collect-review-diff.sh" --stack-context --format json

	[ "$status" -eq 0 ]
	OUTPUT="$output" python3 - <<'PY'
import json
import os

data = json.loads(os.environ["OUTPUT"])
assert data["changed_files"] == ["b.txt"], data
assert data["stack_context"]["parent"]["branch"] == "layer-a", data
PY
}

@test "collect-review-diff uses the default base when the stack helper reports an unknown stack" {
	local expected_context
	git remote add github https://github.com/example/repo.git
	printf 'committed\n' >committed.txt
	git add committed.txt
	git commit -qm 'feature commit'
	expected_context=$(python3 "$SCRIPT_DIR/resolve-stack-context.py")

	run "$SCRIPT_DIR/collect-review-diff.sh" --stack-context --format json

	[ "$status" -eq 0 ]
	OUTPUT="$output" EXPECTED_CONTEXT="$expected_context" python3 - <<'PY'
import json
import os

data = json.loads(os.environ["OUTPUT"])
assert data["base_branch"] == "main", data
assert data["changed_files"] == ["committed.txt"], data
context = data["stack_context"]
assert context["state"] == "unknown", context
assert context == json.loads(os.environ["EXPECTED_CONTEXT"]), context
PY
}

@test "collect-review-diff rejects non-JSON stack context even with an explicit base" {
	local real_python helper_output
	real_python="$(command -v python3)"
	printf '#!/bin/sh\ncase "$1" in */resolve-stack-context.py) printf "%%b\\n" "$MOCK_STACK_CONTEXT"; exit 0 ;; esac\nexec "%s" "$@"\n' \
		"$real_python" >"$BIN_DIR/python3"
	chmod +x "$BIN_DIR/python3"

	for helper_output in 'not JSON' NaN Infinity -Infinity 'nu\000ll' '{"reason":"\0377"}'; do
		run env MOCK_STACK_CONTEXT="$helper_output" "$SCRIPT_DIR/collect-review-diff.sh" --stack-context --base main
		[ "$status" -eq 1 ]
		[[ "$output" == *'Stack context helper returned malformed JSON'* ]] || false
	done
}

@test "shared scripts parse as bash" {
	run bash -n "$SCRIPT_DIR/resolve-base.sh"
	[ "$status" -eq 0 ]

	run bash -n "$SCRIPT_DIR/collect-review-diff.sh"
	[ "$status" -eq 0 ]
}


@test "collect-review-diff preserves repository scope and raw path names from subdirectories" {
	COLLECTOR="$SCRIPT_DIR/collect-review-diff.sh" WORK="$WORK" python3 - <<'PYTEST'
import json
import os
from pathlib import Path
import subprocess

root = Path(os.environ["WORK"])
collector = os.environ["COLLECTOR"]
(root / "child").mkdir()
(root / "sibling").mkdir()

def git(*args):
    subprocess.run(["git", *args], cwd=root, check=True, capture_output=True)

committed = 'sibling/committed-é".txt'
staged = "child/staged-\t.txt"
unstaged = "tracked.txt"
untracked = ["root-é.txt", "sibling/back\\slash.txt", "child/white space.txt",
             "sibling/line\rseparator.txt", "sibling/line\u2028separator.txt"]
(root / committed).write_text("committed\n")
git("add", "--", committed)
git("commit", "-qm", "Add unusual tracked path")
(root / staged).write_text("staged\n")
git("add", "--", staged)
(root / unstaged).write_text("unstaged\n")
for name in untracked:
    (root / name).write_text("untracked\n")
for name in ["REVIEW_OVERVIEW.md", "REVIEW_OVERVIEW.html", "sibling/REVIEW_OVERVIEW.md"]:
    (root / name).write_text("report\n")

expected = {committed, staged, unstaged, *untracked}
for flags in [[], ["--exclude-review-artifacts"],
              ["--exclude-review-artifacts", "--require-local-artifact", "REVIEW_OVERVIEW.md"]]:
    results = []
    for cwd in [root, root / "child", root / "sibling"]:
        result = subprocess.run([collector, "--format", "json", *flags], cwd=cwd,
                                capture_output=True, check=True)
        data = json.loads(result.stdout)
        want = expected if flags else expected | {"REVIEW_OVERVIEW.md", "sibling/REVIEW_OVERVIEW.md"}
        assert set(data["changed_files"]) == want, data
        assert len(data["changed_files"]) == len(want), data
        results.append(data)
    assert results[0] == results[1] == results[2], results
PYTEST
}

@test "collect-review-diff refuses newline paths instead of returning an ambiguous scope" {
	local path=$'sibling/new\nline.txt'
	mkdir sibling
	printf 'untracked\n' >"$path"
	mkdir child
	cd child

	run "$SCRIPT_DIR/collect-review-diff.sh" --format json
	[ "$status" -eq 1 ]
	[[ "$output" == *"cannot represent a path containing a newline byte"* ]] || false

	git -C "$WORK" add -- "$path"
	run "$SCRIPT_DIR/collect-review-diff.sh" --format nul
	[ "$status" -eq 1 ]
	[[ "$output" == *"cannot represent a path containing a newline byte"* ]] || false
}

@test "collect-review-diff validates root review artifacts when invoked below root" {
	local artifact=OVERENGINEERING_REVIEW_OVERVIEW.md
	printf 'branch controlled\n' >"$artifact"
	git add "$artifact"
	mkdir child
	cd child

	run "$SCRIPT_DIR/collect-review-diff.sh" --require-local-artifact "$artifact"
	[ "$status" -eq 1 ]
	[[ "$output" == *"must be an untracked local workflow artifact"* ]] || false
}

@test "committed-only scope preserves raw paths and ignores local changes" {
	local base
	base=$(git rev-parse HEAD)
	printf 'committed\n' >'café"file.txt'
	git add -- 'café"file.txt'
	git commit -qm 'Add committed unusual path'
	printf 'staged\n' >staged.txt
	git add staged.txt
	printf 'local\n' >>tracked.txt
	printf 'untracked\n' >untracked.txt

	run "$SCRIPT_DIR/collect-review-diff.sh" --base main --base-commit "$base" --committed-only --format json
	[ "$status" -eq 0 ]
	COLLECTED_JSON="$output" python3 - <<'PY'
import json
import os
assert json.loads(os.environ["COLLECTED_JSON"])["changed_files"] == ['café"file.txt']
PY
}

@test "committed-only scope works in a pinned worktree without checkout" {
	local base empty_worktree="$TMP_DIR/empty"
	base=$(git rev-parse HEAD)
	printf 'committed\n' >'café"file.txt'
	git add -- 'café"file.txt'
	git commit -qm 'Add committed unusual path'
	git -c core.hooksPath=/dev/null worktree add --quiet --no-checkout --detach "$empty_worktree" HEAD
	cd "$empty_worktree"
	[ "$(find . -mindepth 1 -maxdepth 1 | sort)" = ./.git ]

	run "$SCRIPT_DIR/collect-review-diff.sh" --base main --base-commit "$base" --strict --committed-only --format json
	[ "$status" -eq 0 ]
	COLLECTED_JSON="$output" python3 - <<'PY'
import json
import os
assert json.loads(os.environ["COLLECTED_JSON"])["changed_files"] == ['café"file.txt']
PY
	[ "$(find . -mindepth 1 -maxdepth 1 | sort)" = ./.git ]
	cd "$WORK"
	git worktree remove --force "$empty_worktree"
}

@test "split mode shares complete root scope while retaining cached-base fallback" {
	local reference="$SCRIPT_DIR/../skills/code:breakdown-findings/references/split-mode.md"
	printf 'new\n' >'root café.txt'
	mkdir child sibling
	printf 'new\n' >'sibling/quote"file.txt'
	git remote set-url origin "$TMP_DIR/missing-origin.git"
	cd child

	REFERENCE="$reference" PLUGIN_ROOT="$SCRIPT_DIR/.." python3 - <<'PY'
import os
from pathlib import Path
import subprocess

block = Path(os.environ["REFERENCE"]).read_text().split("```bash\n", 1)[1].split("```", 1)[0]
result = subprocess.run(["bash", "-c", block + '\nprintf "%s\\0" "$CHANGED_FILES"'],
                        env=dict(os.environ, CLAUDE_PLUGIN_ROOT=os.environ["PLUGIN_ROOT"]),
                        capture_output=True, check=True)
assert set(result.stdout[:-1].decode().split("\n")) == {'root café.txt', 'sibling/quote"file.txt'}, result.stdout
assert b"using existing" in result.stderr, result.stderr
PY
}

@test "audit and refactor consumers resolve content paths from a subdirectory" {
	local base
	base=$(git rev-parse HEAD)
	printf 'new\n' >'root café.txt'
	mkdir child sibling
	printf 'new\n' >'sibling/quote"file.txt'
	cd child

	BASE_COMMIT="$base" PLUGIN_ROOT="$SCRIPT_DIR/.." python3 - <<'PY'
import os
from pathlib import Path
import subprocess

plugin = Path(os.environ["PLUGIN_ROOT"])
for name in ("test:audit", "code:refactor-pass"):
    text = (plugin / "skills" / name / "SKILL.md").read_text()
    blocks = text.split("```bash\n")[1:]
    block = next(block.split("```", 1)[0] for block in blocks
                 if "collect_review_scope" in block)
    tail = '\nwhile IFS= read -r file; do [ -f "$file" ] || exit 1; done <<< "$CHANGED_FILES"\nprintf "%s\\0" "$CHANGED_FILES"'
    result = subprocess.run(["bash", "-c", block + tail],
                            env=dict(os.environ, CLAUDE_PLUGIN_ROOT=str(plugin),
                                     BASE_REF_ARG=os.environ["BASE_COMMIT"]),
                            capture_output=True, check=True)
    assert set(result.stdout[:-1].decode().split("\n")) == {'root café.txt', 'sibling/quote"file.txt'}, (name, result.stdout)
PY
}
