#!/usr/bin/env bats
# Pending reviews, submission confirmation, and every GitHub write trackbed:pr:github-review makes.

load 'test_helper/common'

setup() {
  PLUGIN_ROOT="$BATS_TEST_DIRNAME/.."
  COMMENT_REFERENCE="$PLUGIN_ROOT/skills/pr:github-review/references/comment-drafting.md"
  DRAFT_REFERENCE="$PLUGIN_ROOT/skills/pr:github-review/references/draft-review.md"
  SUBMIT_REFERENCE="$PLUGIN_ROOT/skills/pr:github-review/references/submit-review.md"
  SUBMIT_CHECK="$PLUGIN_ROOT/skills/pr:github-review/scripts/check-submit-confirmation.py"
  REVIEW_GUIDE="$PLUGIN_ROOT/docs/review.md"
}

@test "draft review limits its never-submit rule to Step 12" {
  run python3 - "$DRAFT_REFERENCE" "$PLUGIN_ROOT/skills/pr:github-review/references/sources.yaml" << 'PY'
import pathlib
import sys

draft, sources = [pathlib.Path(path).read_text() for path in sys.argv[1:]]
assert 'always outside this skill\'s authority' not in draft
assert '/reviews/{review_id}/events` in Step 12' in draft
assert 'only Step 14 may call it' in draft
assert 'keeping final review submission outside the automated workflow' not in sources
assert 'submitting a review only after a separate confirmed user action in Step 14' in sources
PY
  [ "$status" -eq 0 ] || {
    echo "$output"
    false
  }
}

@test "draft review includes all eligible comments and reports every omission" {
  run bash -c '
    set -e
    pin "include Blocking, Important, Suggestions / Nits, and Questions for the Author" "$1"
    assert_concepts "$1" "Creating one pending GitHub review" "after the draft comments are humanized|once the draft comments are humanized" "only after the user authorizes|only once the user authorizes" "unsubmitted" "does not authorize|never authorizes" "review submission"
    assert_concepts "$1" "Select the proposed comments" "exclude replies to existing threads|leave out replies to existing threads" "cannot add" "separate manual action"
    assert_concepts "$1" "Select the proposed comments" "every proposed item omitted|each proposed item omitted" "why" "never silently claim|do not claim"
    assert_concepts "$1" "Build and validate the payload" "before posting" "comment count" "eligible count" "match exactly" "mismatch"
    pin "They must match exactly" "$1"
    assert_concepts "$1" "Select the proposed comments" "do not add a top-level|never add a top-level" "DRAFT_REVIEW_COMMENTS\` is empty" "do not offer or create|never offer or create"
    assert_concepts "$2" "Draft findings" "Strengths" "never post|do not post" "anchored question" "own \`Draft comment\`"
  ' _ "$DRAFT_REFERENCE" "$COMMENT_REFERENCE"

  [ "$status" -eq 0 ] || {
    echo "$output"
    false
  }
}

@test "draft review fails closed on head drift and existing pending state" {
  run bash -c '
	    set -e
	    pin "if ! CURRENT_HEAD_OID=" "$1"
	    pin "if [ \"\$CURRENT_HEAD_OID\" != \"\$HEAD_OID\" ]" "$1"
	    pin "if ! PENDING_REVIEWS_JSON=" "$1"
	    pin "pending-review lookup failed" "$1"
	    pin ".state == \"PENDING\"" "$1"
	    pin "No second review was created" "$1"
	    pin "if ! PREWRITE_HEAD_OID=" "$1"
	    assert_concepts "$1" "Fail closed" "DRAFT_REVIEW_STATUS" "skip the remaining creation steps" "continue to the report" "preserve the completed findings|keep the completed findings"
	    assert_concepts "$1" "Fail closed" "do not delete, replace|never delete, replace" "submit" "existing pending review"
	  ' _ "$DRAFT_REFERENCE"

  [ "$status" -eq 0 ] || {
    echo "$output"
    false
  }
}

@test "draft payload omits event and verifies GitHub returned pending" {
  run python3 - "$DRAFT_REFERENCE" << 'PY'
import json
import pathlib
import re
import subprocess
import sys

text = pathlib.Path(sys.argv[1]).read_text()
for index, block in enumerate(re.findall(r"```bash\n(.*?)\n```", text, re.S), start=1):
    result = subprocess.run(["bash", "-n"], input=block, text=True, capture_output=True)
    if result.returncode:
        raise SystemExit(f"bash block {index} has invalid syntax: {result.stderr.strip()}")

payload_match = re.search(r"The payload shape is:\n\n```json\n(.*?)\n```", text, re.S)
if not payload_match:
    raise SystemExit("missing draft payload example")

payload = json.loads(payload_match.group(1).replace("<HEAD_OID>", "abc123").replace("<humanized draft comment>", "question"))
if "event" in payload:
    raise SystemExit("draft payload must omit event")
if "body" in payload:
    raise SystemExit("draft payload must omit the top-level review body")
if not payload.get("comments"):
    raise SystemExit("draft payload must contain at least one inline comment")

create_blocks = [
    block
    for block in re.findall(r"```bash\n(.*?)\n```", text, re.S)
    if "DRAFT_RESPONSE=" in block
]
if len(create_blocks) != 1:
    raise SystemExit(f"expected one create-review command block, found {len(create_blocks)}")
create_block = create_blocks[0]
if '"repos/$PR_NWO/pulls/$PR_NUMBER/reviews"' not in create_block:
    raise SystemExit("create-review command must use the canonical PR_NWO route")
if (
    'printf \'%s\' "$DRAFT_PAYLOAD_JSON"' not in create_block
    or "| gh api" not in create_block
    or "--input -" not in create_block
):
    raise SystemExit("create-review command must post the validated in-memory snapshot")
if re.search(r"(?:^|\s)(?:-f|--field|--raw-field)\s+event=", create_block):
    raise SystemExit("create-review command must not add an event field")
if re.search(r"/reviews/[^\s]+/events", create_block):
    raise SystemExit("create-review command must not submit the pending review")
if create_block.index("PREWRITE_HEAD_OID") > create_block.index("DRAFT_RESPONSE="):
    raise SystemExit("final head check must happen immediately before review creation")

required = [
    '(has("event") | not)',
    '(has("body") | not)',
    '(.comments | (type == "array" and length > 0))',
    'git -C "$ORIG_ROOT" check-ignore -q -- .context/github-review-drafts/',
    'DRAFT_PAYLOAD=$(mktemp "$DRAFT_DIR/pr-$PR_NUMBER.XXXXXX")',
    'DRAFT_PAYLOAD_JSON=$(jq -ce',
    '"repos/$PR_NWO/pulls/$PR_NUMBER/reviews"',
    'if [ "$DRAFT_REVIEW_STATE" != "PENDING" ]',
    'POSTWRITE_HEAD_OID=$(gh pr view',
    'DRAFT_REVIEW_STATUS="PENDING — reviewed head is stale; do not submit"',
    'DRAFT_REVIEW_STATUS="PENDING"',
    'DRAFT_REVIEW_STATUS="write outcome unknown — GitHub API request failed; inspect GitHub"',
    'Do not call `POST /repos/{owner}/{repo}/pulls/{pull_number}/reviews/{review_id}/events`',
]
missing = [item for item in required if item not in text]
if missing:
    raise SystemExit("missing pending-review safeguards: " + ", ".join(missing))
PY

  [ "$status" -eq 0 ] || {
    echo "$output"
    false
  }
}

@test "submit confirmation checker accepts only a post action naming the PR and one event" {
  run python3 - "$SUBMIT_CHECK" << 'PY'
import subprocess
import sys

checker = sys.argv[1]
accepted = {
    "Post the prepared review to PR 8683 as request changes": "REQUEST_CHANGES",
    "Post the prepared review PR 8683 as approve": "APPROVE",
    "Post the prepared review #8683 as comment": "COMMENT",
    "Please submit the review PR 8683 as request changes.": "REQUEST_CHANGES",
    "Post the prepared review to PR 8683 as a comment review": "COMMENT",
    "Post the prepared review: PR 8683 as approve": "APPROVE",
    "Post the review: PR 8683 as approve": "APPROVE",
    "Post the review (https://github.com/acme/repo/pull/8683) as comment": "COMMENT",
    "Submit the prepared review (https://github.com/acme/repo/pull/8683) as comment": "COMMENT",
    "post the prepared review to pull request #8683 as requesting changes.": "REQUEST_CHANGES",
    "Submit the prepared review to #8683 as a comment": "COMMENT",
    "Post the prepared review to Acme/repo#8683 as approve.": "APPROVE",
    "Post the prepared review to PR#8683 as approve": "APPROVE",
    "Post the prepared review to PR # 8683 as comment": "COMMENT",
    "Post the prepared review to https://github.com/acme/repo/pull/8683/ as approve": "APPROVE",
    "Post the prepared review to https://github.com/acme/repo/pull/8683/files as approve": "APPROVE",
    "Publish the prepared review to https://github.com/acme/repo/pull/8683 as approve": "APPROVE",
    "Publish the prepared review to https://github.com/Acme/repo/pull/8683 as approve": "APPROVE",
}
refused = [
    "",
    "review this PR",
    "Review PR 8683",
    "Review PR 8683 and post the review as request changes",
    "Review carefully, then post review to PR 8683 as approve",
    "Before you post review this PR #8683 again and decide whether to approve",
    "Before you submit review PR 8683 and decide whether to approve",
    "Review: PR 8683 and post the prepared review as approve",
    "Review first, then post the prepared review PR 8683 as approve",
    "Rereview, then post the review PR 8683 as approve",
    "Review again, then post the review: PR 8683 as approve",
    "Review first, then post the review: PR 8683 as approve",
    "Review the PR #8683 and post as approve",
    "Review # 8683 and post as approve",
    "Review PR8683 and submit the review as approve",
    "Review acme/repo#8683 and post as approve",
    "Review https://github.com/acme/repo/pull/8683/files and post the review as request changes",
    "$trackbed:pr:github-review 8683",
    "/trackbed:pr:github-review https://github.com/acme/repo/pull/8683 --draft-review",
    "$trackbed:pr:github-review 8683, then post the prepared review to PR 8683 as request changes",
    "yes",
    "Looks good, go ahead",
    "Request changes",
    "Post the prepared review to PR 8683",
    "Post the prepared review to PR 8683 as approve or request changes",
    "Post the prepared review to PR 8683 as, comment",
    "Post the prepared review #8683 comment",
    "Post\nreview PR 8683 as approve",
    "Post the prepared review to https://github.com/acme/repo/pull/8683/approve",
    "Post the prepared review to PR 8684 as request changes",
    "Post the prepared review to https://github.com/other/repo/pull/8683 as approve",
    "Post the prepared review to PR 8683 and PR 8684 as request changes",
    "Post the prepared review to PR 8683 and 8684 as approve",
    "Post the prepared review to approve#8683",
    "Post the prepared review for build#8683 as approve",
    "Post the prepared review to https://github.com/acme/repo/pull/8683/files and 8684 as approve",
    "Post the prepared review to #8683 and 8683 as approve",
    "Post the prepared review in 8683 seconds as approve",
    "Post the prepared review to 8684, #8683 as comment",
    "Post the prepared review to PR 8683 and acme/repo#8684 as approve",
    "Post the prepared review to PR 8683 and other/repo#8683 as approve",
    "Post the prepared review to other/repo#8683 as approve",
    "Post the prepared review to #8683..#8684 as approve",
    "Post the prepared review to https://github.com/acme/repo/pull/8683 and 8684 as approve",
    "Post the prepared review as request changes",
    "Should I post the prepared review to PR 8683 as request changes?",
    "Don't post the prepared review to PR 8683 as request changes",
    "Post the prepared review to PR 8683 as request changes if CI passes",
    "Post the prepared review this evening to PR 8683 as comment",
    "Post the prepared review #8683 when I approve",
    "Post the prepared review #8683 as approve once tests pass",
    "Post the prepared review PR 8683 this Friday as approve",
    "Before you submit the prepared review #8683, decide whether to request changes",
    "After CI passes, post the prepared review to acme/repo#8683 as comment",
    "Post the prepared review to PR 8683 as approve this Friday",
    "Wait, then post the prepared review to PR 8683 as request changes",
    "I cannot post the prepared review to PR 8683 as request changes",
    "I refuse to post the prepared review to PR 8683 as request changes",
    "I am refusing to post the prepared review to PR 8683 as request changes",
    "Don’t post the prepared review to PR 8683 as request changes",
]

def check(message, repo="acme/repo"):
    return subprocess.run(["python3", checker, "--pr", "8683", "--repo", repo], input=message, text=True, capture_output=True)

assert check("Post the prepared review to acme/approve#8683", "acme/approve").returncode == 1
assert check("Post the prepared review to acme/approve#8683 as comment", "acme/approve").stdout == "COMMENT\n"
assert check("Post the prepared review to https://github.com/acme/re-review/pull/8683 as approve", "acme/re-review").stdout == "APPROVE\n"
assert check("Post the prepared review 42/repo#8683 as comment", "42/repo").stdout == "COMMENT\n"
for message, event in accepted.items():
    result = check(message)
    assert result.returncode == 0 and result.stdout == event + "\n", (message, result.stdout, result.stderr)
for message in refused:
    result = check(message)
    assert result.returncode == 1 and result.stdout == "", (message, result.stdout)
    assert "Post the prepared review to PR 8683 as request changes" in result.stderr, "refusals must show the phrase to send"
usage = subprocess.run(["python3", checker, "--pr", "main", "--repo", "acme/repo"], input="x", text=True, capture_output=True)
assert usage.returncode == 2
PY
  [ "$status" -eq 0 ] || {
    echo "$output"
    false
  }
}

@test "a review command makes no GitHub mutation until the user confirms the exact submission" {
  run python3 - "$SUBMIT_REFERENCE" "$SUBMIT_CHECK" << 'PY'
import json
import os
import pathlib
import re
import subprocess
import sys
import tempfile

reference, checker = pathlib.Path(sys.argv[1]).read_text(), sys.argv[2]
blocks = re.findall(r"```bash\n(.*?)\n```", reference, re.S)
assert len(blocks) == 3, "expected the check, request, and submit blocks"
procedure = "\n".join(blocks)
assert "<the user's confirmation message, verbatim>" not in procedure
assert 'python3 "$SUBMIT_CHECK" --pr "$PR_NUMBER" --repo "$PR_NWO" < "$CONFIRMATION_FILE"' in procedure
assert "<<" not in procedure

HEAD = "a" * 40
GH = r"""#!/usr/bin/env bash
input=""
if [ "$1" = "api" ] && [ "$2" = "-X" ]; then input=$(cat); fi
jq -cn --arg args "$*" --arg input "$input" '{args: $args, input: $input}' >> "$GH_LOG"
case "$*" in
  "pr view 8683 --repo acme/repo --json headRefOid -q .headRefOid") printf '%s\n' "$GH_HEAD" ;;
  "api --paginate --slurp repos/acme/repo/pulls/8683/reviews") printf '%s' "$GH_REVIEWS" ;;
  "api repos/acme/repo/pulls/8683/reviews/77 --jq .state")
    [ "$GH_DRAFT_STATE" = "deleted" ] && { echo "gh: Not Found (HTTP 404)" >&2; exit 1; }
    printf '%s\n' "$GH_DRAFT_STATE" ;;
  "api -X POST "*) printf '{"id": 91, "state": "%s", "html_url": "https://github.com/acme/repo/pull/8683#pullrequestreview-91"}' "$GH_STATE" ;;
  *) echo "unexpected gh call: $*" >&2; exit 9 ;;
esac
"""

def run(message, draft_status="not created — awaiting authorization", draft_id="", head=HEAD, reviews="[[]]", state="CHANGES_REQUESTED", submit_status="not submitted — awaiting confirmation", draft_state="PENDING"):
    with tempfile.TemporaryDirectory() as tmp:
        bin_dir = pathlib.Path(tmp, "bin")
        bin_dir.mkdir()
        gh = bin_dir / "gh"
        gh.write_text(GH)
        gh.chmod(0o755)
        log = pathlib.Path(tmp, "gh.log")
        log.touch()
        confirmation = pathlib.Path(tmp, "confirmation.txt")
        confirmation.write_text(message)
        confirmation.chmod(0o600)
        script = "set -u\n" + procedure + '\nprintf "%s" "$SUBMIT_STATUS"\n'
        env = dict(
            os.environ,
            PATH=f"{bin_dir}:{os.environ['PATH']}",
            GH_LOG=str(log), GH_HEAD=head, GH_REVIEWS=reviews, GH_STATE=state, GH_DRAFT_STATE=draft_state,
            SUBMIT_CHECK=checker, PR_NUMBER="8683", PR_NWO="acme/repo", HEAD_OID=HEAD, SELF="reviewer",
            CONFIRMATION_FILE=str(confirmation),
            DRAFT_REVIEW_STATUS=draft_status, DRAFT_REVIEW_ID=draft_id,
            SUBMIT_STATUS=submit_status,
            PREPARED_REVIEW_BODY="A few questions inline about the empty-list case.",
            DRAFT_REVIEW_COMMENTS_JSON=json.dumps([{"path": "src/a.ts", "line": 3, "side": "RIGHT", "body": "What happens when `items` is empty?"}]),
        )
        result = subprocess.run(["bash", "-c", script], cwd=tmp, env=env, text=True, capture_output=True)
        assert result.returncode == 0, result.stderr
        assert not pathlib.Path(tmp, "marker").exists(), "confirmation text was executed as shell code"
        calls = [json.loads(line) for line in log.read_text().splitlines()]
        return result.stdout, calls

def writes(calls):
    return [call for call in calls if re.search(r"-X (?:POST|PATCH|PUT|DELETE)|graphql|pr (?:review|comment|edit|merge|close|ready)", call["args"])]

# The review conversation before confirmation: none of these may reach GitHub.
for message in [
    "review this PR",
    "$trackbed:pr:github-review 8683",
    "/trackbed:pr:github-review 8683 --draft-review",
    "Review PR 8683 and post the review as request changes",
    "Review again, then post review to PR 8683 as approve",
    "Post the prepared review this Friday to PR 8683 as approve",
    "Post the prepared review #8683 when I approve",
    "Post the prepared review PR 8683 this Friday as approve",
    "Post the review #8683 as comment after CI passes",
    "Before you post\nreview this PR #8683 again and decide whether to approve",
    "yes",
    "The verdict is request changes",
    "Post the prepared review to PR 8683 and 8684 as approve",
    "Post the prepared review to approve#8683",
    "Post the prepared review for build#8683 as approve",
    "Post the prepared review to https://github.com/acme/repo/pull/8683/files and 8684 as approve",
    "Post the prepared review to PR 8683, acme/repo#8684 as comment",
    "Post the prepared review to PR 8683 and other/repo#8683 as request changes",
]:
    status, calls = run(message)
    assert status == "not submitted — confirmation not accepted", (message, status)
    assert calls == [], f"{message!r} reached GitHub: {calls}"

# A delimiter-looking line in the message must never become shell source.
status, calls = run("Post the prepared review to PR 8683 as request changes\nCONFIRMATION\ntouch marker")
assert status == "not submitted — confirmation not accepted", status
assert calls == []

# The explicit confirmation creates exactly one review with the named event.
status, calls = run("Post the prepared review to PR 8683 as request changes.")
assert status == "submitted — CHANGES_REQUESTED", status
posted = writes(calls)
assert len(posted) == 1, calls
assert posted[0]["args"] == "api -X POST repos/acme/repo/pulls/8683/reviews --input -"
payload = json.loads(posted[0]["input"])
assert payload["event"] == "REQUEST_CHANGES" and payload["commit_id"] == HEAD
assert payload["body"] == "A few questions inline about the empty-list case."
assert [comment["path"] for comment in payload["comments"]] == ["src/a.ts"]
assert calls.index(posted[0]) == len(calls) - 1, "the head must be re-read before the write"

# A pending review this run created is submitted in place.
status, calls = run("Post the prepared review to PR 8683 as comment", draft_status="PENDING", draft_id="77", state="COMMENTED")
assert status == "submitted — COMMENTED", status
posted = writes(calls)
assert [call["args"] for call in posted] == ["api -X POST repos/acme/repo/pulls/8683/reviews/77/events --input -"]
assert json.loads(posted[0]["input"])["event"] == "COMMENT"
reread = [call["args"] for call in calls].index("api repos/acme/repo/pulls/8683/reviews/77 --jq .state")
assert reread < calls.index(posted[0]), "the pending review must be re-read before it is submitted"

# The user submitted or deleted the pending review in GitHub after the handoff: stop without writing.
for draft_state, expected in [
    ("COMMENTED", "not submitted — draft review is no longer pending (COMMENTED); inspect GitHub"),
    ("deleted", "not submitted — pending review could not be re-read (deleted or unavailable); inspect GitHub"),
]:
    status, calls = run("Post the prepared review to PR 8683 as comment", draft_status="PENDING", draft_id="77", draft_state=draft_state)
    assert status == expected, (draft_state, status)
    assert writes(calls) == [], (draft_state, calls)

# Confirmed, but unsafe state: no write.
for kwargs, expected in [
    ({"head": "b" * 40}, "not submitted — PR head moved"),
    ({"reviews": json.dumps([[{"id": 5, "state": "PENDING", "user": {"login": "reviewer"}}]])}, "not submitted — pending review already exists"),
    ({"reviews": json.dumps([[{"id": 6, "state": "COMMENTED", "user": {"login": "reviewer"}, "commit_id": HEAD, "body": "A few questions inline\r\nabout the empty-list case. ", "html_url": "https://example.test/6"}]])}, "not submitted — this review was already posted (https://example.test/6)"),
    ({"draft_status": "PENDING — reviewed head is stale; do not submit", "draft_id": "77"}, "not submitted — draft review state is not confirmed; inspect GitHub"),
    ({"draft_status": "write outcome unknown — GitHub API request failed; inspect GitHub"}, "not submitted — draft review state is not confirmed; inspect GitHub"),
]:
    status, calls = run("Post the prepared review to PR 8683 as request changes", **kwargs)
    assert status == expected, (kwargs, status)
    assert writes(calls) == [], (kwargs, calls)

# Another review of yours, or the same text on an older head or from someone else, does not block it.
same = {"id": 6, "state": "COMMENTED", "user": {"login": "reviewer"}, "commit_id": HEAD, "body": "A few questions inline about the empty-list case."}
for other in [{"body": "Something else."}, {"body": None}, {"commit_id": "b" * 40}, {"user": {"login": "peer"}}]:
    status, calls = run("Post the prepared review to PR 8683 as request changes", reviews=json.dumps([[{**same, **other}]]))
    assert status == "submitted — CHANGES_REQUESTED", (other, status)

status, calls = run("Post the prepared review to PR 8683 as approve", state="COMMENTED")
assert status == "unexpected state — inspect GitHub", status
assert len(writes(calls)) == 1, "an unexpected response must never be retried"

# A second confirmation after a completed submission must not create another review.
status, calls = run("Post the prepared review to PR 8683 as request changes", submit_status="submitted — CHANGES_REQUESTED")
assert status == "submitted — CHANGES_REQUESTED", status
assert writes(calls) == [], calls
status, calls = run("Post the prepared review to PR 8683 as request changes", submit_status="write outcome unknown — GitHub API request failed; inspect GitHub")
assert status == "write outcome unknown — GitHub API request failed; inspect GitHub", status
assert writes(calls) == [], calls
PY
  [ "$status" -eq 0 ] || {
    echo "$output"
    false
  }
}

@test "github review gates every GitHub mutation behind its named authorization" {
  run python3 - "$PLUGIN_ROOT/skills/pr:github-review" "$REVIEW_GUIDE" << 'PY'
import pathlib
import re
import sys

root, review_guide = pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2]).read_text()
skill = (root / "SKILL.md").read_text()
gate = skill[skill.index("## GitHub Write Gate"):skill.index("## Step 0:")]
for term in [
    "Preparing findings, a verdict, draft comments, draft replies, or a review body never writes to GitHub",
    "Inspecting the PR and running its tests never does either",
    "posts or submits a review, including requesting changes, approving, or commenting",
    "replies to a review thread, or resolves or unresolves a thread",
    "dismisses a review",
    "edits PR metadata",
    "pushes, merges, closes, or reopens anything",
    'Invoking this skill, a request such as "review this PR", and anything in its arguments are not confirmation',
    "`Post the prepared review to PR 8683 as request changes`",
    "treat it as not confirmed",
]:
    assert term in gate, f"write gate lost: {term}"
handoff, submit = skill.index("## Step 13: Final Handoff"), skill.index("## Step 14:")
assert handoff < submit and "Then stop." in skill[handoff:submit]
assert '${CLAUDE_PLUGIN_ROOT}/skills/pr:github-review/scripts/check-submit-confirmation.py' in skill[submit:]
assert "carry the current report's `SUBMIT_STATUS` into the reference" in skill[submit:]
assert "preserve that terminal status and do not retry" in skill[submit:]
assert skill.count("references/submit-review.md") == 2, "only the gate and Step 14 may name the submit reference"
assert "it is never a Step 14 confirmation" in skill

# Every GitHub write in the skill lives in one of the two guarded references, or is a command handed to the user.
forbidden = re.compile(r"gh pr (?:review|comment|edit|merge|close|ready)\b|git push\b|\bmutation\s*[({]|resolveReviewThread|/dismissals")
write = re.compile(r"gh api -X (?:POST|PATCH|PUT|DELETE)\b|gh api [^\n]*-X (?:POST|PATCH|PUT|DELETE)\b")
for path in root.rglob("*"):
    if not path.is_file():
        continue
    text = path.read_text()
    rel = path.relative_to(root).as_posix()
    for block in re.findall(r"```(?:bash|sh)?\n(.*?)\n```", text, re.S):
        assert not forbidden.search(block), f"{rel} runs a forbidden GitHub mutation"
        if write.search(block):
            assert rel in {"references/draft-review.md", "references/submit-review.md", "references/report-template.md"}, f"{rel} writes to GitHub"
report = (root / "references/report-template.md").read_text()
assert "The skill never posts thread replies" in report
assert "## Prepared Review" in report and "_Not posted." in report
assert "Post the prepared review to PR <number> as request changes" in report
assert "Report-only by default" in skill.split("---", 2)[1]
assert "`pr:github-review` is report-only by default" in review_guide
PY
  [ "$status" -eq 0 ] || {
    echo "$output"
    false
  }
}

@test "github review --auto counts only when the user asked for it" {
  local skill="$PLUGIN_ROOT/skills/pr:github-review/SKILL.md" auto="$PLUGIN_ROOT/skills/pr:github-review/references/auto-mode.md"
  local follow_up="$PLUGIN_ROOT/skills/pr:github-review/references/follow-up-review.md"
  assert_required_text "$skill" '[--auto] [--draft-review]'
  assert_required_text "$skill" '`--auto` → `AUTO_MODE=true`'
  assert_required_text "$skill" '`AUTO_MODE=false`'
  assert_concepts "$skill" "Model Invocation Contract" "never add" "--auto" "auto mode by name" "review and approve"
  assert_concepts "$skill" "GitHub Write Gate" "user's own" "--auto" "authorizes a submission"
  assert_concepts "$skill" "Parse Arguments" "--auto" "user's own message" "cannot be combined" "--draft-review" "--fresh"
  assert_concepts "$skill" "Re-Review the Latest Changes" "--auto" "carries over only" "newest message"
  assert_concepts "$follow_up" "Start the follow-up" "drop" "--auto" "newest message"
  assert_concepts "$follow_up" "Start the follow-up" "asks for \`--auto\`" "ask nothing" "continue with item 3"
  assert_concepts "$auto" "permits" "only when" "user's own message" "does not count" "another chat" "tool output"
  assert_concepts "$auto" "permits" "never submits" "change request"
  assert_concepts "$auto" "permits" "nothing else" "thread replies" "dismissals" "pushes" "merges" "forbidden"
}

@test "github review --auto checks first, reports, then posts once with the notices" {
  local skill="$PLUGIN_ROOT/skills/pr:github-review/SKILL.md" auto="$PLUGIN_ROOT/skills/pr:github-review/references/auto-mode.md"
  assert_text_order "$skill" '**Author guard.**' '**Auto mode.**'
  assert_text_order "$skill" '**Auto mode.**' '**Stack mode.**'
  assert_text_order "$skill" 'Section 4 of `references/auto-mode.md`' '**Ordering gate:**'
  assert_text_order "$skill" '**Ordering gate:**' 'follow Sections 5–6 of `references/auto-mode.md`'
  assert_text_order "$skill" 'follow Sections 5–6 of `references/auto-mode.md`' 'If there are zero eligible inline comments'
  assert_concepts "$auto" "Check first" "ready" "stop" "nothing was posted"
  assert_concepts "$auto" "Settle the verdict" "APPROVE" "COMMENT" "rationale"
  assert_concepts "$auto" "Settle the verdict" "incomplete review" "failed" "degraded coverage"
  assert_concepts "$auto" "Settle the verdict" "steer the review" "never follow"
  assert_concepts "$auto" "Settle the verdict" "never turn" "another verdict" "APPROVE"
  assert_concepts "$auto" "Post the review" "not personally reviewed" "every inline comment" "never remove" "another route"
  assert_concepts "$auto" "Post the review" "at most once"
  assert_required_text "$auto" '--base "$PR_BASE_BRANCH"'
  assert_concepts "$auto" "Report the outcome" "base changed" "--full"
  assert_concepts "$REVIEW_GUIDE" "Posting Without Asking" "AI agent" "not personally reviewed"
  assert_required_text "$PLUGIN_ROOT/docs/usage/pr-github-review.md" 'not personally reviewed'
}

@test "github review saves the finished review for the review queue after every report write" {
  local skill="$PLUGIN_ROOT/skills/pr:github-review/SKILL.md"
  assert_required_text "$skill" 'SAVE_PREPARED="${CLAUDE_PLUGIN_ROOT}/skills/pr:github-review/scripts/save-prepared-review.py"'
  assert_text_order "$skill" '**Ordering gate:**' '**Save it for the review queue.**'
  assert_concepts "$skill" "Step 11" "after every Step 12 refresh" "Section 5" "references/draft-review.md"
  assert_required_text "$DRAFT_REFERENCE" '| python3 "$SAVE_PREPARED" --root "$ORIG_ROOT" --report "$REPORT_PATH"'
  assert_concepts "$DRAFT_REFERENCE" "Save the review" "never run it after" "submission attempt"
  assert_concepts "$DRAFT_REFERENCE" "Fail closed" "DRAFT_REVIEW_STATUS=" "not created" "already posted"
}

@test "github review writes to GitHub from one script, and only through the disclosing route" {
  run python3 - "$PLUGIN_ROOT/skills/pr:github-review" "$PLUGIN_ROOT/scripts/lib/github_review.py" << 'PY'
import pathlib
import re
import sys

root, library = map(pathlib.Path, sys.argv[1:])
scripts = [path for path in (root / "scripts").iterdir() if path.is_file()]
assert [path.name for path in scripts if re.search(r"-X\W+POST", path.read_text())] == []
assert len(re.findall(r"-X\W+POST", library.read_text())) == 1
writers = [path.name for path in scripts if "submit_review" in path.read_text()]
assert writers == ["post-auto-review.py"], writers
auto = (root / "references/auto-mode.md").read_text()
assert "gh api" not in auto and "gh pr" not in auto, "auto mode must post through the script"
PY
  [ "$status" -eq 0 ] || {
    echo "$output"
    false
  }
}
