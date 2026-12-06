#!/usr/bin/env bats

#
# The Pull Request review loop shares one finding lifecycle. Producers read
# their previous report under it, and pr:resolve-review writes its statuses.

load 'test_helper/common'

setup() {
  cd "$BATS_TEST_DIRNAME/.."
  REFERENCE="shared/findings/references/finding-lifecycle.md"
  REFERENCE_PATH='${CLAUDE_PLUGIN_ROOT}/shared/findings/references/finding-lifecycle.md'
  CODE_REVIEW="skills/pr:code-review/SKILL.md"
  CONVENTION="skills/pr:convention-review/SKILL.md"
  OVERENGINEERING="skills/pr:overengineering-review/SKILL.md"
  PRODUCT_REVIEW="skills/pr:product-review/SKILL.md"
  PRODUCT_TEAM="skills/pr:product-review/references/team-mode.md"
  COPY_REVIEW="skills/code:copy-review/SKILL.md"
  RESOLVE_REVIEW="skills/pr:resolve-review/SKILL.md"
}

@test "the shared lifecycle defines the five statuses and nothing else" {
  local status
  for status in open addressed deferred acknowledged skipped; do
    grep -qF "| \`$status\` |" "$REFERENCE"
  done
  grep -qF "No other values." "$REFERENCE"
  grep -qF "Only \`addressed\` counts as previously addressed." "$REFERENCE"
}

@test "a finding the user chooses to defer is deferred, not open" {
  grep -qF "waiting on an owner, or the user chose to defer it." "$REFERENCE"
  run grep -qF "the user deferred the decision" "$REFERENCE"
  [ "$status" -eq 1 ]
}

@test "a carried-forward open or deferred finding stays active as open" {
  grep -qF "**Carry forward as active** a previous \`open\` or \`deferred\` finding that still applies." "$REFERENCE"
  grep -qF "set \`Resolution status: open\`, and note that it was carried forward from the previous review" "$REFERENCE"
}

@test "a settled acknowledged or skipped finding is not raised again" {
  grep -qF "**Treat as settled** a previous finding with \`Resolution status: acknowledged\` or \`skipped\` when the same root cause is still present and nothing new has turned up" "$REFERENCE"
  grep -qF "Do not raise a settled finding again as active, even when a reviewer still prefers a different approach." "$REFERENCE"
  grep -qF "acknowledged or skipped findings settled, not raised again" "$REFERENCE"
}

@test "an acknowledged finding with new evidence is raised again" {
  grep -qF "**Raise again** an \`acknowledged\` or \`skipped\` finding when there is new evidence." "$REFERENCE"
  grep -qF "It is active again with \`Resolution status: open\`, its previous ID, and the new evidence." "$REFERENCE"
}

@test "review-loop producers and resolver name the shared lifecycle" {
  local skill
  for skill in "$CODE_REVIEW" "$CONVENTION" "$OVERENGINEERING" "$PRODUCT_REVIEW" "$COPY_REVIEW" "$RESOLVE_REVIEW"; do
    grep -qF "$REFERENCE_PATH" "$skill" || {
      echo "missing shared lifecycle path: $skill"
      false
    }
  done
}

@test "product and copy diff reruns apply the shared rules and keep decision history" {
  local skill step="$BATS_TEST_TMPDIR/previous-review-step.md"
  local notes="$BATS_TEST_TMPDIR/producer-notes.md"
  for skill in "$PRODUCT_REVIEW" "$COPY_REVIEW"; do
    sed -n -E '/^### Step [89]: Apply Previous Review Context/,/^### Step (10: Apply|11: Write)/p' "$skill" > "$step"
    assert_required_text "$step" 'the shared Previous-review rules' || return 1
    assert_required_text "$step" 'Keep settled findings out of the active sections.' || return 1
    assert_required_text "$step" 'only when their IDs are absent from the active and previously addressed sections' || return 1
    assert_required_text "$skill" 'Infer missing statuses using the shared Statuses section' || return 1
    assert_required_text "$skill" 'matching finding IDs.' || return 1
    assert_required_text "$skill" 'above all IDs from Step 4 and the last number recorded' || return 1
  done
  sed -n '/^Then aggregate:/,/^### Step 6:/p' "$PRODUCT_TEAM" > "$step"
  sed -n '/^## What each producer adds/,/^## Previous Review Context counts/p' "$REFERENCE" > "$notes"
  run grep -inE 'previous action was .*no action.*or .*defer|keep .*no action.*active' "$PRODUCT_REVIEW" "$COPY_REVIEW" "$PRODUCT_TEAM" "$notes"
  if [ "$status" -ne 1 ]; then
    echo "$output"
    return 1
  fi
  assert_required_text "$REFERENCE" '`trackbed:pr:product-review`'
  assert_required_text "$REFERENCE" '`trackbed:code:copy-review` in PR/local diff mode'
  assert_required_text "$REFERENCE" '`pr:product-review` uses the same matching and history in standard and Team Mode.'
  assert_required_text "$REFERENCE" '`code:copy-review` uses this lifecycle in PR/local diff mode.'
  assert_required_text "$REFERENCE" 'Match one current finding to one earlier ID.'
  assert_required_text "$REFERENCE" 'Write each ID only once, in its final section after matching and revalidation.'
  assert_required_text "$REFERENCE" '`No action …` → `acknowledged`'
  assert_required_text "$COPY_REVIEW" 'In codebase scan mode, skip this step.'
  assert_required_text "$PRODUCT_TEAM" 'Read the previous review context using Step 4'
  assert_required_text "$step" 'Apply previous review context using Step 9'
  assert_required_text "$step" 'Preserve and assign finding IDs and statuses using Step 10'
}

@test "product and copy diff reviews verify prior history and reopen legacy severity exclusions" {
  assert_required_text "$REFERENCE" 'Before reading prior findings or revert decisions, verify that the selected report is a regular, untracked local file.'
  assert_required_text "$REFERENCE" 'successful empty output from `git ls-files -- <relative report path>`'
  assert_required_text "$REFERENCE" '`git diff --quiet --cached -- <relative report path>`'
  assert_required_text "$REFERENCE" '`git diff --quiet <base-ref>...HEAD -- <relative report path>`'
  assert_required_text "$REFERENCE" 'continue the review with no prior records from it.'
  assert_required_text "$REFERENCE" 'check the Markdown destination by the same rules'
  assert_required_text "$REFERENCE" 'report its path and the failed check and stop before review or edits.'
  assert_required_text "$REFERENCE" 'explicitly gives the severity filter as the sole reason'
  assert_required_text "$REFERENCE" 'treat the finding as `open` before matching. Keep the earlier ID.'
  assert_required_text "$PRODUCT_REVIEW" 'apply the local report check under **Product review and copy diff review** before reading it.'
  assert_required_text "$PRODUCT_REVIEW" 'apply the same check to the Markdown destination.'
  assert_required_text "$PRODUCT_REVIEW" 'apply the legacy severity-filter exception in the producer notes.'
  assert_required_text "$COPY_REVIEW" 'apply the local report check under **Product review and copy diff review** before reading prior findings or revert decisions.'
  assert_required_text "$COPY_REVIEW" 'apply the same check to the Markdown destination.'
  assert_required_text "$COPY_REVIEW" 'parse the report verified in Step 2'
  assert_required_text "$COPY_REVIEW" 'apply the legacy severity-filter exception in the producer notes.'
}

@test "product and copy report formats preserve the information needed by the next rerun" {
  local format
  for format in skills/pr:product-review/assets/product-review-report-format.md skills/code:copy-review/assets/copy-review-report-format.md; do
    assert_required_text "$format" '## Previous Review Context' || return 1
    assert_required_text "$format" 'Last assigned finding number:' || return 1
    assert_required_text "$format" 'acknowledged or skipped findings settled, not raised again' || return 1
    assert_required_text "$format" 'location, enclosing block' || return 1
    assert_required_text "$format" 'resolution status, action taken, and earlier evidence' || return 1
    assert_required_text "$format" 'specific source or observed behavior' || return 1
  done
  assert_required_text "$RESOLVE_REVIEW" 'Exclude finding records in `Previous Review Context` from ordinary resolution.'
  assert_required_text "$RESOLVE_REVIEW" 'only when the user requests a reopening'
  assert_required_text "$RESOLVE_REVIEW" 'Revalidate the same occurrence and root cause in the current scope'
  assert_required_text "$RESOLVE_REVIEW" 'keep any user-revert approval requirement.'
}

@test "reopened findings awaiting action move out of history with their retry state" {
  local output="skills/pr:resolve-review/references/resolution-output.md"
  assert_required_text "$RESOLVE_REVIEW" 'Record a reopened finding still awaiting action in the active section'
  assert_required_text "$output" 'is processed and ends `open` or `deferred`, move its updated entry to the active section for its severity.'
  assert_required_text "$output" 'Keep the same ID and lifecycle fields, update the section counts, and leave one copy of the entry.'
  assert_required_text "$output" 'Leave completed outcomes in history and preserve unprocessed entries in their original sections.'
  assert_required_text "$REFERENCE" 'retain its `Action class: manual`, `Selected resolution`, and failed attempt in `Action taken` in the active entry.'
  assert_required_text "$RESOLVE_REVIEW" 'Apply **Copy revert matching**'
}

@test "breakdown intake takes eligible findings from product and copy severity sections" {
  local intake="shared/findings/references/findings-intake.md"
  local section
  for section in 'Critical Product Issues' 'Important Product Issues' 'Product Suggestions' 'Critical Copy Issues' 'Important Copy Issues' 'Copy Suggestions'; do
    assert_required_text "$intake" "$section" || return 1
  done
  assert_required_text "$intake" 'including inline reports and Product Team Mode'
  assert_required_text "$intake" 'Exclude entries under `Previous Review Context`, `Reverted by Request`, and the filtered sections'
  assert_required_text "$intake" 'Include `open` and `deferred` findings. Exclude `addressed`, `acknowledged`, and `skipped` findings.'
  assert_required_text "$intake" 'the legacy severity-filter exception in **Product review and copy diff review**'
  assert_required_text "$intake" 'summary tables and breakdown-ready data cannot reintroduce excluded findings'
  assert_required_text "$intake" 'A report with no eligible findings contributes zero findings'
}

@test "convention and overengineering reviews apply the settled rule" {
  grep -qF "**Treat as settled** a previous \`acknowledged\` or \`skipped\` finding under the shared settled rule" "$CONVENTION"
  grep -qF -- "- X acknowledged or skipped findings settled, not raised again" "$CONVENTION"
  grep -qF "an unchanged region means the decision is settled" "$OVERENGINEERING"
  grep -qF "how many acknowledged or skipped findings were settled and not raised again" "$OVERENGINEERING"
  grep -qF "uses each finding's \`Region fingerprint\` as the evidence" "$REFERENCE"
}

@test "overengineering review needs new evidence, not a changed file, to reopen a decision" {
  grep -qF "A changed \`Region fingerprint\` alone is not new evidence, because it records whole files" "$OVERENGINEERING"
  grep -qF "Without new evidence the decision stays settled" "$OVERENGINEERING"
  grep -qF "becomes \`Resolution status: open\` only when the supplemental batch cites new evidence" "$OVERENGINEERING"
  run grep -qF "raised again because its region changed" "$OVERENGINEERING"
  [ "$status" -eq 1 ]
  grep -qF "a changed fingerprint alone is not new evidence" "$REFERENCE"
}

@test "review-loop skills write no status outside the shared five" {
  run python3 - <<'PY'
import pathlib
import re

allowed = {"open", "addressed", "deferred", "acknowledged", "skipped"}
roots = [
    "skills/pr:code-review",
    "skills/pr:convention-review",
    "skills/pr:overengineering-review",
    "skills/pr:product-review",
    "skills/code:copy-review",
    "skills/pr:resolve-review",
    "shared/findings/references/finding-lifecycle.md",
]
problems = []
seen = 0
for root in roots:
    path = pathlib.Path(root)
    for file in [path] if path.is_file() else sorted(path.rglob("*.md")):
        for number, line in enumerate(file.read_text().splitlines(), 1):
            for match in re.finditer(r"Resolution status:\**\s*`?([a-z]+(?:\s*[|/]\s*[a-z]+)*)", line):
                seen += 1
                for value in re.split(r"\s*[|/]\s*", match.group(1)):
                    if value and value not in allowed:
                        problems.append(f"{file}:{number}: {value}")
if seen < 20:
    problems.append(f"only {seen} status values found; the scan is not reading them")
raise SystemExit("\n".join(problems) if problems else 0)
PY
  [ "$status" -eq 0 ] || {
    echo "$output"
    false
  }
}
