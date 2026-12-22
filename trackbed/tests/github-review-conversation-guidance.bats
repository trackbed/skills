#!/usr/bin/env bats
# How the GitHub review skills read, locate, and map existing review conversation.

load 'test_helper/common'

setup() {
  PLUGIN_ROOT="$BATS_TEST_DIRNAME/.."
  SKILL="$PLUGIN_ROOT/skills/pr:github-review/SKILL.md"
  CONVERSATION_REFERENCE="$PLUGIN_ROOT/skills/pr:github-review/references/conversation-fetch.md"
  THREAD_LOCATION_REFERENCE="$PLUGIN_ROOT/shared/pr-review/references/review-thread-location.md"
  REPLY_SKILL="$PLUGIN_ROOT/skills/pr:github-review-reply/SKILL.md"
  REPORT_TEMPLATE="$PLUGIN_ROOT/skills/pr:github-review/references/report-template.md"
}

@test "conversation fetch keeps its read-only boundary scoped to that operation" {
  run bash -c '
    set -e
    assert_concepts "$1" "^Fetching and mapping" "all operations|every operation" "reads|read-only"
    pin_absent "this skill never posts" "$1"
  ' _ "$CONVERSATION_REFERENCE"

  [ "$status" -eq 0 ] || {
    echo "$output"
    false
  }
}

@test "both GitHub review skills read the same shared thread locating contract" {
  run python3 - "$SKILL" "$REPLY_SKILL" "$THREAD_LOCATION_REFERENCE" << 'PY'
import pathlib
import sys

review, reply, location = [pathlib.Path(path).read_text() for path in sys.argv[1:]]
shared = '${CLAUDE_PLUGIN_ROOT}/shared/pr-review/references/review-thread-location.md'
assert shared in review[review.index('## Step 7:'):review.index('## Step 8:')]
assert 'PR_HEAD="$HEAD_OID"' in review[review.index('## Step 7:'):review.index('## Step 8:')]
assert shared in reply[reply.index('## Step 2:'):reply.index('## Step 3:')]
for field in ['path', 'diffSide', 'startDiffSide', 'line', 'startLine', 'originalLine',
              'originalStartLine', 'subjectType', 'isOutdated', 'state', 'side',
              'start_side', 'start_line', 'original_line', 'original_start_line',
              'subject_type', 'commit_id', 'original_commit_id', 'diff_hunk',
              'pull_request_review_id']:
    assert f'`{field}`' in location, f'shared contract lost {field}'
PY
  [ "$status" -eq 0 ] || {
    echo "$output"
    false
  }
}

@test "the GitHub feedback workflows call the shared reader" {
  run python3 - "$CONVERSATION_REFERENCE" "$REPLY_SKILL" << 'PYTEST'
import pathlib
import sys

conversation, reply = [pathlib.Path(path).read_text() for path in sys.argv[1:]]
reply_fetch = reply[reply.index('## Step 2:'):reply.index('## Step 3:')]
for fetch in [conversation, reply_fetch]:
    assert 'python3 "${CLAUDE_PLUGIN_ROOT}/scripts/pr-review-feedback.py" -- "$PR_URL"' in fetch
    assert 'If the helper exits 3' in fetch and '`--rest-only`' in fetch
    assert 'Stop on any context or REST failure' in fetch
    assert 'gh api' not in fetch
PYTEST
  [ "$status" -eq 0 ] || {
    echo "$output"
    false
  }
}

@test "thread locating distinguishes deleted ranges file subjects and outdated history" {
  run python3 - "$THREAD_LOCATION_REFERENCE" "$SKILL" "$CONVERSATION_REFERENCE" "$REPLY_SKILL" << 'PY'
import pathlib
import sys

location, review, conversation, reply = [pathlib.Path(path).read_text() for path in sys.argv[1:]]
file_subject = location.split('1. **File subject:**', 1)[1].split('2. **Current line anchor:**', 1)[0]
assert 'read the whole file' in file_subject and 'Do not invent a line number' in file_subject
current = location.split('2. **Current line anchor:**', 1)[1].split('3. **Outdated', 1)[0]
for term in ['`RIGHT` selects the PR head blob', '`LEFT` selects the merge-base blob',
             'inclusive', 'startLine..line', 'start_line..line', 'both start and end sides', 'both blobs']:
    assert term in current, term
outdated = location.split('3. **Outdated', 1)[1]
for term in ['original_commit_id', 'original_start_line', 'original_line', 'diff_hunk',
             'historical base blob', 'trace renames, moves', 'current merge base may differ',
             'Do not apply an original line number to the current file',
             'Neither `isOutdated` nor a missing file proves', 'record `cant-tell`']:
    assert term in outdated, term
assert 'git show HEAD:<path>' not in review + conversation
classification = reply[reply.index('## Step 4:'):reply.index('## Step 5:')]
assert 'sed -n' not in classification
assert 'git diff "$MERGE_BASE" "$PR_HEAD"' in classification
assert 'isOutdated` is never proof of `already-addressed`' in classification
identify = reply[reply.index('## Step 1:'):reply.index('## Step 2:')]
for term in ['headRefOid', 'refs/pull/$PR_NUMBER/head', '"$FETCHED_PR_HEAD" != "$PR_HEAD"',
             'MERGE_BASE=$(git merge-base "$PR_BASE" "$PR_HEAD") || exit 1',
             'configured Git remote whose repository matches `REPO_NWO`',
             'git fetch "$PR_FETCH_REMOTE"', 'preserving its transport and authentication']:
    assert term in identify, term
assert 'git fetch "https://github.com/' not in identify
PY
  [ "$status" -eq 0 ] || {
    echo "$output"
    false
  }
}

@test "pending feedback is filtered before grouping and dismissed summaries need all" {
  run python3 - "$THREAD_LOCATION_REFERENCE" "$CONVERSATION_REFERENCE" "$REPLY_SKILL" "$PLUGIN_ROOT/skills/pr:github-review/references/delta-review.md" << 'PY'
import pathlib
import sys

location, conversation, reply, delta = [pathlib.Path(path).read_text() for path in sys.argv[1:]]
for term in ['state == PENDING', 'pull_request_review_id', 'pending-only thread',
             'pending tail hide submitted feedback', 'Exclude `PENDING` reviews',
             'even with `--all` or `--all-threads`', 'state == DISMISSED',
             'unless `--all` is set', 'does not establish that its inline threads were resolved']:
    assert term in location, term
group = conversation[conversation.index('## 2. Group'):conversation.index('## 3. Filter')]
assert group.index('exclude `PENDING`') < group.index('1. Join')
mapping = reply[reply.index('## Step 3:'):reply.index('## Step 4:')]
assert mapping.index('exclude `PENDING`') < mapping.index('1. Join')
assert 'Exclude `DISMISSED` review summaries unless `--all` is set' in mapping
assert 'Never select a `PENDING` review' in delta
PY
  [ "$status" -eq 0 ] || {
    echo "$output"
    false
  }
}

@test "review reports preserve historical anchors and separate current verification" {
  run python3 - "$REPORT_TEMPLATE" "$REPLY_SKILL" << 'PY'
import pathlib
import sys

report, reply = [pathlib.Path(path).read_text() for path in sys.argv[1:]]
assert 'DISMISSED | none; submitted reviews only, never PENDING' in report
for term in ['Original anchor:', 'Current location:', 'path (file-level)', 'full range']:
    assert term in report, term
plan = reply[reply.index('## Step 7:'):reply.index('## Step 8:')]
for term in ['| Review state |', '| Original anchor |', '| Current verification |',
             'DISMISSED with --all', 'LINE/FILE', 'cant-tell']:
    assert term in plan, term
PY
  [ "$status" -eq 0 ] || {
    echo "$output"
    false
  }
}

@test "conversation map drops hidden general comments and keeps your threads resolved by others" {
  run python3 - "$CONVERSATION_REFERENCE" "$SKILL" << 'PY'
import pathlib
import sys

conversation, skill = [pathlib.Path(path).read_text() for path in sys.argv[1:]]
fetch = conversation[conversation.index("## 1. Fetch"):conversation.index("## 2. Group")]
assert '`resolvedBy.login`' in fetch
assert '`minimized`' in fetch
filters = conversation[conversation.index('## 3. Filter'):conversation.index('## 4. Classify')]
for term in ['drop general comments GitHub hides (REST `minimized` is not `null`)',
             'keep a thread you started (`root author == SELF`) that someone else resolved',
             'Threads you resolved yourself are dropped']:
    assert term in filters, term
assert 'any thread whose latest comment is **not** from you' not in filters
assert 'Never draft a reply to a comment hidden as `spam` or `abuse`' in filters
fallback = conversation[conversation.index('**GraphQL fallback.**'):conversation.index('## 2. Group')]
assert 'Resolution: unknown — GraphQL unavailable' in fallback and 'still drop hidden general comments' in fallback
classify = conversation[conversation.index('## 4. Classify'):]
assert 'A thread you started that someone else resolved, including an unknown resolver, counts as unresolved here' in classify
assert 'same live verification as an open thread' in classify
assert '1. `resolved` — the thread is resolved, and either you resolved it (`resolvedBy.login` is `SELF`) or you did not start it.' in classify
flag = next(line for line in skill.splitlines() if line.startswith('- `--all-threads`'))
assert 'hidden general comments' in flag and 'threads you started that someone else resolved' in flag
PY
  [ "$status" -eq 0 ] || {
    echo "$output"
    false
  }
}

@test "report reply command names the REST root comment ID and general comments get a new comment" {
  run python3 - "$CONVERSATION_REFERENCE" "$REPORT_TEMPLATE" << 'PY'
import pathlib
import sys

conversation, report = [pathlib.Path(path).read_text() for path in sys.argv[1:]]
group = conversation[conversation.index('## 2. Group'):conversation.index('## 3. Filter')]
assert "the root comment's numeric REST `id`" in group and 'not the GraphQL node ID' in group
assert 'no root comment ID' in group
assert "Root comment ID: <numeric REST `id` of the thread's first comment, for the reply command | none — general comment; post a new top-level comment instead>" in report
assert 'Resolution: <unresolved | resolved by @<login> | resolved — resolver unknown | unknown — GraphQL unavailable>' in report
manual = report[report.index('## Manual posting'):report.index('## Optional deeper passes')]
assert 'pulls/<number>/comments/<root-comment-id>/replies' in manual
assert 'General PR comments are not threads and cannot be replied to' in manual
assert 'repos/<owner>/<repo>/issues/<number>/comments' in manual
# Copied commands read the body from a file so quotes in it never reach the shell.
assert manual.count('-F body=@<') == 2 and "body='" not in manual
assert 'a pending review that was no longer pending or could not be re-read' in manual
PY
  [ "$status" -eq 0 ] || {
    echo "$output"
    false
  }
}

@test "conversation states have deterministic non-overlapping precedence" {
  run python3 - "$CONVERSATION_REFERENCE" << 'PY'
import pathlib
import sys

text = pathlib.Path(sys.argv[1]).read_text()
required = [
    "applying these rules in order and stopping at the first match",
    "1. `resolved`",
    "2. `author-responded`",
    "3. `awaiting-you`",
    "4. `your-open`",
    "5. `peer-comment`",
    "6. `new-from-others`",
]
positions = [text.index(item) for item in required]
if positions != sorted(positions):
    raise SystemExit("conversation-state precedence is not deterministic")
PY

  [ "$status" -eq 0 ] || {
    echo "$output"
    false
  }
}
