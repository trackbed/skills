#!/usr/bin/env bash
#
# Resolve whether the current branch belongs to a GitHub stack.
#
# Output is shell-quoted KEY=VALUE lines suitable for:
#   eval "$("${CLAUDE_PLUGIN_ROOT}/scripts/resolve-stack-membership.sh")"
#
# A successful result is definitive:
#   STACK_MEMBERSHIP=local  - the gh-stack extension tracks this branch locally
#   STACK_MEMBERSHIP=remote - GitHub associates the branch's PR with a stack,
#                             but the extension does not track it locally
#   STACK_MEMBERSHIP=none   - this is not a GitHub repository, the branch has no
#                             open PR, or its open PR is not stacked
#
# STACK_CLI_SUPPORTED=1 means the installed gh-stack is v0.3.0 or newer and safe
# for stack rewrites and pushes. An older or unparseable version only reads
# membership: the script warns on stderr, still reports none or remote, and
# exits non-zero only when that version tracks the branch locally, because every
# caller would then run stack commands the old version handles unsafely.
#
# Operational failures are never reported as "none": the script exits non-zero
# so a caller cannot rewrite or push history under an unknown stack state.
#
# Local membership requires stack JSON on stdout, not merely a zero exit status
# from "gh stack view --json": gh-stack can report "is not part of a stack" while
# still exiting 0 (observed in v0.1.0 and not confirmed fixed since), and trusting
# that exit code alone routes an unstacked branch into stack-wide rebase and push
# commands.

set -euo pipefail

SCRIPT_DIR=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)
# shellcheck source=lib/shell-helpers.sh
source "$SCRIPT_DIR/lib/shell-helpers.sh"

emit_result() {
  quote_assignment STACK_MEMBERSHIP "$STACK_MEMBERSHIP"
  quote_assignment STACK_CLI_AVAILABLE "$STACK_CLI_AVAILABLE"
  quote_assignment STACK_CLI_SUPPORTED "$STACK_CLI_SUPPORTED"
  quote_assignment STACK_PR_NUMBER "$STACK_PR_NUMBER"
  quote_assignment STACK_NUMBER "$STACK_NUMBER"
}

# True when "gh stack view --json" printed the documented stack shape and the
# current branch appears in its branch inventory.
stack_view_reports_stack() {
  local output="$1"
  printf '%s\n' "$output" | jq -e '
    type == "object"
      and (.currentBranch | type == "string" and length > 0)
      and (.branches | type == "array")
      and (.currentBranch as $current
        | any(.branches[]?; type == "object" and .name == $current))
  ' > /dev/null 2>&1
}

# True when both output streams are empty or contain only the known untracked
# notice. Other zero-exit output is ambiguous and must fail closed.
stack_view_reports_untracked() {
  local stream
  local trimmed
  for stream in "$@"; do
    trimmed="${stream#"${stream%%[![:space:]]*}"}"
    case "$trimmed" in
      '') ;;
      '{'* | '['*) return 1 ;;
      *'current branch "'*'" is not part of a stack'*) ;;
      *) return 1 ;;
    esac
  done
}

# A same-named tag can make symbolic-ref --short return heads/<branch>.
if ! CURRENT_BRANCH=$(git branch --show-current) || [ -z "$CURRENT_BRANCH" ]; then
  echo "Cannot resolve stack membership from a detached HEAD." >&2
  exit 1
fi

STACK_MEMBERSHIP=""
STACK_CLI_AVAILABLE=0
STACK_CLI_SUPPORTED=0
STACK_PR_NUMBER=""
STACK_NUMBER=""
GH_STACK_MINIMUM_VERSION="0.3.0"

REMOTE_NAMES=$(git remote) || {
  echo "Could not enumerate Git remotes; stack membership is unknown." >&2
  exit 1
}
GITHUB_REMOTE_FOUND=0
while IFS= read -r remote_name; do
  [ -n "$remote_name" ] || continue
  REMOTE_URLS=$(git remote get-url --all -- "$remote_name") || {
    echo "Could not inspect remote '$remote_name'; stack membership is unknown." >&2
    exit 1
  }
  case "$REMOTE_URLS" in
    *github.com:* | *github.com/*)
      GITHUB_REMOTE_FOUND=1
      break
      ;;
  esac
done <<< "$REMOTE_NAMES"
if [ "$GITHUB_REMOTE_FOUND" -eq 0 ]; then
  STACK_MEMBERSHIP="none"
  emit_result
  exit 0
fi

if ! command -v gh > /dev/null 2>&1; then
  echo "Cannot determine GitHub stack membership because gh is unavailable." >&2
  exit 1
fi

if GH_STACK_VERSION_OUTPUT=$(gh stack --version 2>&1); then
  STACK_CLI_AVAILABLE=1
  GH_STACK_UPGRADE_HINT="upgrade to v$GH_STACK_MINIMUM_VERSION or newer with 'gh extension upgrade stack'"
  if [[ "$GH_STACK_VERSION_OUTPUT" =~ ([0-9]+)\.([0-9]+)\.[0-9]+ ]]; then
    if ((10#${BASH_REMATCH[1]} > 0 || 10#${BASH_REMATCH[2]} >= 3)); then
      STACK_CLI_SUPPORTED=1
    else
      echo "Warning: gh-stack v${BASH_REMATCH[0]} is older than v$GH_STACK_MINIMUM_VERSION, so stack membership is checked read-only and stack commands are unavailable; $GH_STACK_UPGRADE_HINT." >&2
    fi
  else
    echo "Warning: could not parse the installed gh-stack version, so stack membership is checked read-only and stack commands are unavailable; $GH_STACK_UPGRADE_HINT." >&2
  fi

  STACK_VIEW_STDERR_FILE=$(mktemp "${TMPDIR:-/tmp}/resolve-stack-membership-view-stderr.XXXXXX") || {
    echo "Could not create a temporary file for gh stack output; stack membership is unknown." >&2
    exit 1
  }
  set +e
  STACK_VIEW_OUTPUT=$(run_review_command 30 gh stack view --json 2> "$STACK_VIEW_STDERR_FILE")
  STACK_VIEW_STATUS=$?
  set -e
  STACK_VIEW_STDERR=$(cat "$STACK_VIEW_STDERR_FILE")
  rm -f "$STACK_VIEW_STDERR_FILE"

  # Exit 2 and the recognized zero-exit untracked output both fall through to
  # the server-side lookup rather than claiming membership.
  case "$STACK_VIEW_STATUS" in
    0)
      if stack_view_reports_untracked "$STACK_VIEW_OUTPUT" "$STACK_VIEW_STDERR"; then
        :
      elif ! command -v jq > /dev/null 2>&1; then
        echo "Cannot validate gh stack JSON because jq is unavailable; stack membership is unknown." >&2
        exit 1
      elif stack_view_reports_stack "$STACK_VIEW_OUTPUT"; then
        if [ "$STACK_CLI_SUPPORTED" -eq 0 ]; then
          echo "Branch '$CURRENT_BRANCH' is in a local gh-stack stack, and stack commands are unsafe on this gh-stack version; $GH_STACK_UPGRADE_HINT, then retry." >&2
          exit 1
        fi
        STACK_MEMBERSHIP="local"
        emit_result
        exit 0
      else
        [ -z "$STACK_VIEW_OUTPUT" ] || printf '%s\n' "$STACK_VIEW_OUTPUT" >&2
        [ -z "$STACK_VIEW_STDERR" ] || printf '%s\n' "$STACK_VIEW_STDERR" >&2
        echo "gh stack view returned invalid stack JSON; stack membership is unknown." >&2
        exit 1
      fi
      ;;
    2) ;;
    *)
      [ -z "$STACK_VIEW_OUTPUT" ] || printf '%s\n' "$STACK_VIEW_OUTPUT" >&2
      [ -z "$STACK_VIEW_STDERR" ] || printf '%s\n' "$STACK_VIEW_STDERR" >&2
      echo "gh stack view failed with exit code $STACK_VIEW_STATUS; stack membership is unknown." >&2
      exit "$STACK_VIEW_STATUS"
      ;;
  esac
fi

STACK_PR_NUMBER=$(run_review_command 30 gh pr list \
  --head "$CURRENT_BRANCH" \
  --state open \
  --limit 1 \
  --json number \
  --jq '.[0].number // empty') || {
  echo "Could not query the open pull request for '$CURRENT_BRANCH'; stack membership is unknown." >&2
  exit 1
}

if [ -z "$STACK_PR_NUMBER" ]; then
  STACK_MEMBERSHIP="none"
  emit_result
  exit 0
fi

REPO_WITH_OWNER=$(run_review_command 30 gh repo view --json nameWithOwner --jq '.nameWithOwner') || {
  echo "Could not resolve the current GitHub repository; stack membership is unknown." >&2
  exit 1
}
case "$REPO_WITH_OWNER" in
  */*)
    REPO_OWNER=${REPO_WITH_OWNER%%/*}
    REPO_NAME=${REPO_WITH_OWNER#*/}
    ;;
  *)
    echo "GitHub returned an invalid repository name: '$REPO_WITH_OWNER'." >&2
    exit 1
    ;;
esac

STACK_NUMBER=$(run_review_command 30 gh api graphql \
  -f query='query($owner:String!,$name:String!,$number:Int!){repository(owner:$owner,name:$name){pullRequest(number:$number){stack{number}}}}' \
  -f owner="$REPO_OWNER" \
  -f name="$REPO_NAME" \
  -F number="$STACK_PR_NUMBER" \
  --jq '.data.repository.pullRequest.stack.number // empty') || {
  echo "Could not query GitHub stack metadata for PR #$STACK_PR_NUMBER; stack membership is unknown." >&2
  exit 1
}

if [[ "$STACK_NUMBER" =~ ^[1-9][0-9]*$ ]]; then
  STACK_MEMBERSHIP="remote"
elif [ -z "$STACK_NUMBER" ]; then
  STACK_MEMBERSHIP="none"
else
  echo "GitHub returned an invalid stack number for PR #$STACK_PR_NUMBER; stack membership is unknown." >&2
  exit 1
fi
emit_result
