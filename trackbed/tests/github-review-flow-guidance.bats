#!/usr/bin/env bats
# trackbed:pr:github-review run order: linked issues, delegated reviewers, worktree, report, and resume.

load 'test_helper/common'

setup() {
  PLUGIN_ROOT="$BATS_TEST_DIRNAME/.."
  SKILL="$PLUGIN_ROOT/skills/pr:github-review/SKILL.md"
  COMMENT_REFERENCE="$PLUGIN_ROOT/skills/pr:github-review/references/comment-drafting.md"
  REPORT_TEMPLATE="$PLUGIN_ROOT/skills/pr:github-review/references/report-template.md"
  CLARITY_REFERENCE="$PLUGIN_ROOT/skills/pr:github-review/references/clarity-check.md"
  RESUME_REFERENCE="$PLUGIN_ROOT/skills/pr:github-review/references/resume.md"
  UI_REFERENCE="$PLUGIN_ROOT/skills/pr:github-review/references/ui-relevance.md"
  LINEAR_REFERENCE="$PLUGIN_ROOT/skills/pr:github-review/references/linear-review.md"
  LINEAR_AUDIT_REPORT_TEMPLATE="$PLUGIN_ROOT/skills/linear:review-pr/references/report-template.md"
  README="$PLUGIN_ROOT/../README.md"
  REVIEW_GUIDE="$PLUGIN_ROOT/docs/review.md"
}

@test "github review discovers linked issues from both PR lookup paths before inspection" {
  run python3 - "$SKILL" "$LINEAR_REFERENCE" << 'PY'
import pathlib
import sys

skill, reference = [pathlib.Path(path).read_text() for path in sys.argv[1:]]
lookups = [line for line in skill.splitlines() if 'pr-review-feedback.py" --context-only' in line]
assert len(lookups) == 2, "current-branch and explicit PR lookups must both use the shared context reader"
assert all("--include-base-oid" in line for line in lookups), "both lookups need the base commit for anchors"
assert 'BRANCH_PR_JSON=' in lookups[0] and 'PR_SELECTOR' not in lookups[0]
assert 'PR_JSON=' in lookups[1] and '-- "$PR_SELECTOR"' in lookups[1]
discovery = skill.index("## Step 2a: Discover Linked Linear Issues")
assert skill.index("**Author guard.**") < discovery < skill.index("## Step 3:")
assert "Section 1 of `references/linear-review.md`" in skill[discovery:]
for term in ["PR_TITLE", "PR_BODY", "HEAD_REF", "case-insensitively", "deduplicate", "comment URL"]:
    assert term in reference, f"discovery must preserve {term}"
assert "independently of `--fresh`, `--include-bots`, and `--code-only`" in skill
assert "without requiring Linear MCP" in reference
PY
  [ "$status" -eq 0 ] || {
    echo "$output"
    false
  }
}

@test "Linear link discovery preserves paginated bot comments and reports lookup failure" {
  run python3 - "$LINEAR_REFERENCE" << 'PY'
import json
import os
import pathlib
import re
import subprocess
import sys

reference = pathlib.Path(sys.argv[1]).read_text()
block = re.findall(r"```bash\n(.*?)\n```", reference, re.S)[0]
pages = [[], [{"user": {"type": "Bot"}, "body": "[ENG-217](https://linear.app/acme/issue/ENG-217/export)"}]]
script = '''set -eu
gh() {
  test "$*" = "api --paginate --slurp repos/acme/repo/issues/42/comments" || exit 3
  printf '%s' "$COMMENTS_FIXTURE"
  return "$GH_RESULT"
}
''' + block + '''
printf '%s\\n%s\\n' "$LINEAR_DISCOVERY_STATUS" "$LINEAR_LINK_COMMENTS_JSON"
'''
for result in [0, 1]:
    env = dict(os.environ, PR_NWO="acme/repo", PR_NUMBER="42", GH_RESULT=str(result),
               COMMENTS_FIXTURE=json.dumps(pages), SKIP_THREADS="true", CODE_ONLY="true", INCLUDE_BOTS="false")
    probe = subprocess.run(["bash", "-c", script], env=env, text=True, capture_output=True)
    assert probe.returncode == 0, probe.stderr
    status, comments = probe.stdout.split("\n", 1)
    if result == 0:
        assert status == "complete"
        assert json.loads(comments) == pages, "link discovery must retain bot comments from later pages"
    else:
        assert status.startswith("partial"), "failed discovery cannot mean no linked issues"
        assert json.loads(comments) == []
PY
  [ "$status" -eq 0 ] || {
    echo "$output"
    false
  }
}

@test "github review audits each linked issue on the same snapshot and reconciles shared scope" {
  run python3 - "$SKILL" "$LINEAR_REFERENCE" "$LINEAR_AUDIT_REPORT_TEMPLATE" << 'PY'
import pathlib
import sys

skill, reference, audit_report = [pathlib.Path(path).read_text() for path in sys.argv[1:]]
review = skill[skill.index("## Step 6:"):skill.index("## Step 7:")]
assert '/trackbed:linear:review-pr "$PR_URL" "<ISSUE-ID>"' in review
assert "separately for each in-scope issue" in review
assert "before Step 7" in review, "issue findings must participate in conversation deduplication"
for term in ["record the coverage gap rather than inventing a replacement audit", "never updates Linear", "Never run PR-head code",
             "head and base OIDs match `HEAD_OID` and `PR_BASE_OID`", "discard that result's findings",
             "`BASE_REF` commit to equal `PR_BASE_OID`", "another reviewed in-scope issue",
             "do not suppress contradictions", "ENG-217/LREQ-001", "`review-scope`"]:
    assert term in reference, f"linked-issue audit lost its {term} contract"
assert "read the sibling skill" not in skill and "read the sibling skill" not in reference
assert "**Reviewed head:**" in audit_report and "**Reviewed base:**" in audit_report, "child output must expose both snapshot OIDs for aggregation"
PY
  [ "$status" -eq 0 ] || {
    echo "$output"
    false
  }
}

@test "github review delegates only to read-only children that name it as a parent" {
  run python3 - "$SKILL" "$PLUGIN_ROOT/skills/pr:product-review/SKILL.md" "$PLUGIN_ROOT/skills/linear:review-pr/SKILL.md" << 'PY'
import pathlib
import re
import sys

skill, product, linear = [pathlib.Path(path).read_text() for path in sys.argv[1:]]
review = skill[skill.index("## Step 6:"):skill.index("## Step 7:")]
assert '/trackbed:pr:code-review --base "$REVIEW_BASE" --inline --no-diff-comments' in review
assert '/trackbed:pr:product-review --base "$REVIEW_BASE" --inline --no-diff-comments' in review
assert '/trackbed:linear:review-pr "$PR_URL" "<ISSUE-ID>"' in review
assert "never reconstruct it by reading another skill's files" in review
contract = re.compile(r"(?ms)^### Model Invocation Contract\s*$(.*?)(?=^#{1,3} |\Z)")
for child in [product, linear]:
    frontmatter = child.split("---", 2)[1]
    assert "disable-model-invocation: false" in frontmatter
    section = contract.search(child).group(1)
    assert "`trackbed:pr:github-review`" in section
    assert "No other parent workflow may delegate to this skill" in section
    assert set(re.findall(r"`(trackbed:[^`\s]+)`", section)) == {"trackbed:pr:github-review"}
product_section = contract.search(product).group(1)
assert '--base "$REVIEW_BASE" --inline --no-diff-comments' in product_section
assert "never adds `--team`, an app URL, or `auto`" in product_section
assert "exactly two arguments" in contract.search(linear).group(1)
PY
  [ "$status" -eq 0 ] || {
    echo "$output"
    false
  }
}

@test "github review continues past delegated skill output instead of ending the turn" {
  run python3 - "$SKILL" << 'PY'
import pathlib
import sys

skill = pathlib.Path(sys.argv[1]).read_text()
assert skill.index("## GitHub Write Gate") < skill.index("## Workflow Contract") < skill.index("## Step 0: Parse Arguments")
contract = skill[skill.index("## Workflow Contract"):skill.index("## Step 0: Parse Arguments")]
for term in [
    "Continue from each delegated skill to the next step without ending the turn or waiting for acknowledgement",
    "is input to this review, not your reply to the user, even when that skill says to present it. Never end the turn on it.",
    "End the turn only to wait for agents you launched, or where this skill stops or asks the user",
    "the Step 12 offer",
    "A message without a tool call ends the turn, so put a one-line status note in the same message as the next tool call.",
]:
    assert term in contract, f"workflow contract lost: {term}"
assert "a one-line status note between steps is fine" not in contract
humanize = skill[skill.index("## Step 10: Humanize the Draft Comments"):skill.index("## Step 10a:")]
assert "The clarify output is this step's input, not the end of the review." in humanize
assert "In the same response, map it back, save the result as below, and continue to Step 10a without ending the turn." in humanize
PY
  [ "$status" -eq 0 ] || {
    echo "$output"
    false
  }
}

@test "github review reports issue traceability and withholds approval for missing coverage" {
  run python3 - "$LINEAR_REFERENCE" "$REPORT_TEMPLATE" "$COMMENT_REFERENCE" "$REVIEW_GUIDE" << 'PY'
import pathlib
import sys

reference, report, comments, review_guide = [pathlib.Path(path).read_text() for path in sys.argv[1:]]
for term in ["## Linked Linear Issues", "Reviewed snapshot", "Linear requirement and citation",
             "Test evidence or gap", "Scope decisions", "Context and verification gaps"]:
    assert term in report, f"report must retain {term}"
assert "not covered — Linear MCP unavailable" in reference
assert "Missing runtime evidence alone does not prove an implementation defect" in reference
assert "Withhold `APPROVE`" in reference
assert "prevents `APPROVE`" in comments
assert "no changed-line anchor" in reference
assert "ineligible for pending inline comments" in report
assert "per-issue requirement evidence and coverage gaps" in review_guide
PY
  [ "$status" -eq 0 ] || {
    echo "$output"
    false
  }
}

@test "github review materializes the report before offering the pending-review write" {
  run bash -c '
    set -e
    pin "[--draft-review]" "$1"
    pin -- "--draft-review\` → \`CREATE_DRAFT_REVIEW=true" "$1"
    pin "without asking again" "$1"
    pin "Defaults: \`CREATE_DRAFT_REVIEW=false\`" "$1"
    pin "## Step 11: Materialize the Markdown Report" "$1"
    pin "## Step 12: Offer or Create a Pending Draft Review" "$1"
    assert_concepts "$1" "Materialize the Markdown Report" "ordering gate" "successfully written" "before showing the pending-review offer|before offering the pending review" "any GitHub mutation" "do not offer or attempt|never offer or attempt"
    pin "not created — awaiting authorization" "$1"
    pin "not created — authorized; creation not attempted yet" "$1"
    assert_concepts "$1" "Offer or Create a Pending Draft Review" "pre-write sentinel" "DRAFT_REVIEW_STATUS=\"\"" "references/draft-review.md" "never enter them|do not enter them"
    pin "Draft comments are ready:" "$1"
    pin "$2" "$1"
    assert_concepts "$1" "Offer or Create a Pending Draft Review" "silence" "ambiguous answer is not authorization|ambiguous answer is never authorization|ambiguous answer does not authorize"
    pin "If the user declines" "$1"
    assert_concepts "$1" "Parse Arguments" "--draft-review" "only that pending-review write|only the pending-review write" "never authorizes submitting|does not authorize submitting" "approving" "Step 14"
    pin "Never call the submit-review endpoint" "$1"
    python3 - "$1" <<'PY'
import pathlib
import sys

text = pathlib.Path(sys.argv[1]).read_text()
materialize = text.index("## Step 11: Materialize the Markdown Report")
offer = text.index("## Step 12: Offer or Create a Pending Draft Review")
create = text.index("follow Sections 2–4")
if not materialize < offer < create:
    raise SystemExit("report materialization must precede the offer and GitHub creation flow")
PY
  ' _ "$SKILL" "Stop and wait for the user's answer"

  [ "$status" -eq 0 ] || {
    echo "$output"
    false
  }
}

@test "empty review-request list says team requests are not listed" {
  run python3 - "$SKILL" << 'PY'
import pathlib
import sys

skill = pathlib.Path(sys.argv[1]).read_text()
assert 'say that no open PRs directly request your review and that requests to your teams are not listed' in skill
assert 'no PRs are currently requesting your review' not in skill
PY
  [ "$status" -eq 0 ] || {
    echo "$output"
    false
  }
}

@test "github review progressively loads UI classification and cleans temporary parents" {
  run bash -c '
    set -e
    pin "references/ui-relevance.md" "$1"
    pin "references/comment-drafting.md" "$1"
    pin_absent "is_ui_relevant_path() {" "$1"
    pin_absent "Sound like a person, not a report" "$1"
    pin "UI relevance path contract: \`ui-relevance-path-contract-v1\`" "$2"
    pin "is_ui_relevant_path() {" "$2"
    pin "rmdir \"\$TMP_PARENT\"" "$1"
    pin "Temporary parent retained for inspection" "$1"
  ' _ "$SKILL" "$UI_REFERENCE"
  [ "$status" -eq 0 ] || {
    echo "$output"
    false
  }

  run bash -c '
    set -e
    pin "Sound like a person, not a report" "$1"
    assert_concepts "$1" "Draft findings" "Strengths" "never post|do not post" "anchored question" "own \`Draft comment\`"
    pin "Send only the prose bodies" "$1"
  ' _ "$COMMENT_REFERENCE"

  [ "$status" -eq 0 ] || {
    echo "$output"
    false
  }
}

@test "github review description stays below the burndown threshold" {
  run python3 - "$SKILL" << 'PY'
import pathlib
import sys

line = pathlib.Path(sys.argv[1]).read_text().splitlines()[2]
prefix = 'description: "'
if not line.startswith(prefix) or not line.endswith('"'):
    raise SystemExit("expected a quoted one-line description")
description = line[len(prefix):-1]
if len(description) >= 500:
    raise SystemExit(f"description has {len(description)} characters; expected fewer than 500")
required = ["assigned reviewer", "GitHub PR", "inline comments", "pending review", "--draft-review", "trackbed:pr:code-review", "trackbed:pr:github-review-reply", "trackbed:pr:resolve-review"]
missing = [term for term in required if term not in description]
if missing:
    raise SystemExit("description lost trigger terms: " + ", ".join(missing))
PY

  [ "$status" -eq 0 ] || {
    echo "$output"
    false
  }
}

@test "review worktree is created only at the verified PR head" {
  run python3 - "$SKILL" << 'PY'
import sys

text = open(sys.argv[1], encoding="utf-8").read()
fetch = text.index('git fetch --quiet origin "pull/${PR_NUMBER}/head"')
verify = text.index('FETCHED_OID=$(git rev-parse FETCH_HEAD)')
guard = text.index('if [ "$FETCHED_OID" != "$HEAD_OID" ]; then')
worktree = text.index('git worktree add --quiet --detach "$WORKTREE_DIR" "$HEAD_OID"')
if not fetch < verify < guard < worktree:
    sys.exit("head verification must sit between the fetch and the worktree creation")
if 'git worktree add --quiet --detach "$WORKTREE_DIR" FETCH_HEAD' in text:
    sys.exit("worktree must be created at the verified HEAD_OID, not FETCH_HEAD")
PY

  [ "$status" -eq 0 ] || {
    echo "$output"
    false
  }
}

@test "report and public docs make the draft handoff explicit" {
  run python3 - "$REPORT_TEMPLATE" "$REVIEW_GUIDE" "$SKILL" << 'PY'
import pathlib
import sys

report = pathlib.Path(sys.argv[1]).read_text()
review_guide = pathlib.Path(sys.argv[2]).read_text()
skill = pathlib.Path(sys.argv[3]).read_text()

required_report = [
    "## Draft Review",
    "Included in pending review",
    "unknown (<N> attempted)",
    "each proposed-item identifier",
    "Status: <exact DRAFT_REVIEW_STATUS>",
    "If this run created a pending review",
    "do not retry with a raw API command",
]
missing = [item for item in required_report if item not in report]
if missing:
    raise SystemExit("missing report safeguards: " + ", ".join(missing))
if 'pulls/<number>/reviews" --input' in report:
    raise SystemExit("report must not offer an unguarded create-review fallback")
if "GitHub was not changed only for statuses that confirm no write occurred" not in skill:
    raise SystemExit("skill must distinguish confirmed no-write outcomes")
if "write outcome unknown" not in skill:
    raise SystemExit("skill must report unknown write outcomes")
if "--draft-review" not in review_guide or "creates one unsubmitted pending review containing only eligible inline comments" not in review_guide:
    raise SystemExit("public docs must describe the draft-review flow")
if "containing only eligible inline comments" not in review_guide:
    raise SystemExit("public docs must state that pending reviews contain only inline comments")
if "The skill does not post a review summary" not in report:
    raise SystemExit("report instructions must keep review summaries off GitHub")
if "with those comments and the summary" in skill:
    raise SystemExit("skill must not offer to post a GitHub review summary")
PY

  [ "$status" -eq 0 ] || {
    echo "$output"
    false
  }
}

@test "github review runs delegated reviewers in parallel unless --sequential" {
  run bash -c '
    set -e
    pin "[--code-only] [--sequential] [--fresh]" "$1"
    pin -- "- \`--sequential\` → \`PARALLEL_REVIEWERS=false\`" "$1"
    pin -- "- \`--parallel\` → \`PARALLEL_REVIEWERS=true\`, the default." "$1"
    assert_concepts "$1" "Parse Arguments" "both \`--sequential\` and \`--parallel\`|both \`--parallel\` and \`--sequential\`" "ask the user to pick|ask the user to choose" "stop"
    pin "\`CODE_ONLY=false\`, \`PARALLEL_REVIEWERS=true\`," "$1"
    assert_concepts "$1" "Run the Reviews" "PARALLEL_REVIEWERS=true" "default" "\`--parallel\` to both" "With \`--sequential\`, omit|\`--sequential\` omits"
    pin "With \`--sequential\`, omit it" "$1"
    pin_absent "[--parallel]" "$1" || exit 1
    pin "[--code-only] [--sequential] [--fresh]" "$2"
    assert_concepts "$3" "Linked Linear Issues" "in parallel" "--sequential" "one at a time"
  ' _ "$SKILL" "$README" "$REVIEW_GUIDE"
  [ "$status" -eq 0 ] || {
    echo "$output"
    false
  }
}

@test "github review reads the model policy only when an override or level is set" {
  run python3 - "$SKILL" << 'PY'
import pathlib
import sys

body = pathlib.Path(sys.argv[1]).read_text().split("---", 2)[2]
step0 = body[body.index("## Step 0: Parse Arguments"):body.index("```bash")]
for phrase in [
    "If `$ARGUMENTS` contains `--subagent-model`, or `printenv TRACKBED_REVIEW_SUBAGENT_LEVEL` prints a non-empty value, first read and apply",
    "Otherwise do not read it:",
    "Keep `SUBAGENT_MODEL_OVERRIDE`, empty when the file was not read,",
]:
    assert phrase in step0, phrase
PY

  [ "$status" -eq 0 ] || {
    echo "$output"
    false
  }
}

@test "github review resumes an interrupted run from saved step results" {
  run python3 - "$SKILL" "$RESUME_REFERENCE" "$CLARITY_REFERENCE" << 'PY'
import pathlib
import re
import sys

skill, resume, clarity = [pathlib.Path(path).read_text() for path in sys.argv[1:]]
assert "${CLAUDE_PLUGIN_ROOT}/shared/agents/references/resumable-fanout.md" in skill
entry = skill.index("## Step 2b: Resume an Interrupted Run")
assert skill.index("## Step 2a:") < entry < skill.index("## Step 3:"), "resume must be decided before the worktree exists"
assert "references/resume.md" in skill[entry:skill.index("## Step 3:")]
for step, following in [("## Step 6:", "## Step 7:"), ("## Step 7:", "## Step 8:"), ("## Step 9:", "## Step 10:"),
                        ("## Step 10:", "## Step 10a:"), ("## Step 10a:", "## Step 11:")]:
    body = skill[skill.index(step):skill.index(following)]
    assert re.search(r"Save (this step's result|each pass's result|each completed stage)", body), f"{step} must save its result"
assert "retire its directory per `references/resume.md`" in skill[skill.index("## Step 13:"):]
assert ".context/pr-github-review/<run-id>/" in skill[skill.index("## Artifact Lifecycle"):]

for phrase in ["git -C \"$ORIG_ROOT\" check-ignore -q -- .context/pr-github-review/", "resume is off for this run",
               "`head` (`HEAD_OID`)", "`base` (`PR_BASE_OID`)", "`base_ref` (`BASE_REF_ARG`)",
               "`skip_threads` (the normalized `--fresh` behavior)", "`pr_context` (a SHA-256 of canonical `{title,body}` JSON)",
               "`linked_issues` (the sorted issue IDs discovered in Step 2a)", "SUBAGENT_MODEL_LEVEL", "active orchestrator model identity",
               "Leave out `--draft-review`, `--inline`, `--keep-worktree`, `--sequential`, and `--parallel`",
               "ensure the head object exists locally", "git cat-file -e \"$HEAD_OID^{commit}\"", "git fetch --quiet origin \"pull/${PR_NUMBER}/head\"",
               "The title/body hash and linked-issue IDs prevent a resume from reusing passes after those inputs change.",
               "Step 7 always runs on resume", "a saved `conversation` result is audit evidence only, never a reusable result",
               "A moved PR head changes `head`, which makes the old run stale.",
               "`clarity-v2`", "`clarity-author`, `clarity-teammate`", "`clarity-v3`", "`clarity-confirm-<n>`", "`clarity-outcome`",
               "never pass the run directory or any result file to a clarity reader",
               "detached at `HEAD_OID`", "in a new worktree it starts fresh",
               "existing-pending-review guard keeps a resumed run from creating a second pending review",
               "consider only runs for the same `repo` and `pr`",
               "After Step 13, set the manifest `status` to `complete`", "Never use `rm -rf`.",
               "`Agents reused: <M> (run <run-id>)`", "`--fresh` is a separate normalized run input (`skip_threads=true`)"]:
    assert phrase in resume, f"resume reference must state: {phrase}"

assert resume.index('git cat-file -e "$HEAD_OID^{commit}"') < resume.index("Build the key JSON"), "head fetch must precede key computation"

for phrase in ["run the stage 1 gate first, then start at the first stage without a saved result",
               "relaunched as a new reader with the saved filled prompt",
               "a confirmation read always uses a new reader",
               "Readers never receive the run directory or any saved result"]:
    assert phrase in clarity, f"clarity check must state: {phrase}"
PY
  [ "$status" -eq 0 ] || {
    echo "$output"
    false
  }
}
