#!/usr/bin/env bats

load 'test_helper/common'

@test "Linear next accepts a natural-language state and agent-readiness query" {
  run bash -c '
    set -e
    cd "'"$BATS_TEST_DIRNAME"'/.."
    skill="skills/linear:next/SKILL.md"

    test -f "$skill"
    pin "name: linear:next" "$skill"
    pin "[team or selection query]" "$skill"
    pin "Accept either structured flags, a bare team name/key/ID, a free-form selection query, or a combination of them." "$skill"
    pin "Please identify Linear issues that are in Backlog or To-do state that are ready for autonomous agent-driven implementation" "$skill"
    pin "do not interpret the sentence as a team name" "$skill"
    pin "enable agent-ready filtering" "$skill"
    pin "Explicit flags override constraints inferred from free-form text." "$skill"
    pin "when it begins with a selection request such as \`find\`, \`identify\`, \`list\`, \`show\`, \`recommend\`, or \`select\`" "$skill"
    pin "otherwise ask one short clarification question" "$skill"
    pin "Reject unknown flags" "$skill"
    pin "Allow repeated \`--state\`; reject other repeated singleton flags." "$skill"
  '

  [ "$status" -eq 0 ] || {
    echo "$output"
    false
  }
}

@test "Linear next defaults to unstarted work and resolves explicit states without broadening them" {
  run bash -c '
    set -e
    cd "'"$BATS_TEST_DIRNAME"'/.."
    skill="skills/linear:next/SKILL.md"

    pin "When no states were requested, use only states with type \`backlog\` or \`unstarted\`." "$skill"
    pin "State type takes precedence over the name" "$skill"
    pin "Exclude all started issues by default, including those assigned to the logged-in user." "$skill"
    pin "Include started issues only when their state was explicitly requested" "$skill"
    pin "Exclude completed, canceled, duplicate, archived, blocked, waiting, review, and started-by-someone-else issues." "$skill"
    pin "blocked, waiting, or review state does not make those issues eligible" "$skill"
    pin "Without explicit states, apply the default type/name eligibility rules locally" "$skill"
    pin "omit issues whose state cannot be established" "$skill"
    pin "\`--state <name>\`: include only a named workflow state" "$skill"
    pin "The flag is repeatable" "$skill"
    pin "case-insensitively after removing spaces and hyphens" "$skill"
    pin "Use exactly the resolved states as the candidate state set." "$skill"
    pin "never silently broaden an explicit state filter" "$skill"
    pin "does not make those issues eligible" "$skill"
    pin "at least one record establishes each requested normalized state name" "$skill"
    pin "MISSING REQUIREMENT: Linear status metadata is required to validate explicit state filters" "$skill"
    pin "never guess that the requested state exists" "$skill"
  '

  [ "$status" -eq 0 ] || {
    echo "$output"
    false
  }
}

@test "Linear next treats autonomous agent-readiness as a hard eligibility gate" {
  run bash -c '
    set -e
    cd "'"$BATS_TEST_DIRNAME"'/.."
    skill="skills/linear:next/SKILL.md"
    rubric="skills/linear:next/references/scoring-rubric.md"

    test -f "$rubric"
    pin "\`--agent-ready\`: return only issues" "$skill"
    pin "Never classify an issue as agent-ready from title keywords alone." "$skill"
    pin "Ordinary \`ready\` means work can begin; \`agent-ready\` is stricter" "$skill"
    pin "If no issue passes, say so; do not weaken the filter." "$skill"
    pin "| Problem is stated |" "$rubric"
    pin "| Outcome is observable |" "$rubric"
    pin "| Acceptance criteria are verifiable by running something |" "$rubric"
    pin "| Scope is bounded |" "$rubric"
    pin "| Decisions are made |" "$rubric"
    pin "| Inputs are reachable |" "$rubric"
    pin "| Dependencies are clear |" "$rubric"
    pin "| Done is detectable |" "$rubric"
    pin "every applicable checklist item has concrete evidence" "$skill"
    pin "If required evidence is still unavailable, classify the issue as `needs-refinement`" "$skill"
    pin "these classes are a hard eligibility gate rather than a score adjustment" "$rubric"
  '

  [ "$status" -eq 0 ] || {
    echo "$output"
    false
  }
}

@test "Linear next keeps its own workspace read-only" {
  run bash -c '
    set -e
    cd "'"$BATS_TEST_DIRNAME"'/.."
    skill="skills/linear:next/SKILL.md"

    pin "disable-model-invocation: true" "$skill"
    pin "user-invocable: true" "$skill"
    pin "MISSING REQUIREMENT: Linear MCP is required to select the next issue" "$skill"
    pin "Keep the analysis read-only" "$skill"
    pin "create branches, change assignees, move statuses, add comments, create issues, or start implementation in this workspace." "$skill"
    pin "only Step 10 may start work, and only by creating new Conductor workspaces, in the cloud or on this Mac, for issues the user confirms in this run." "$skill"
    pin "trackbed:linear:issue-implement" "$skill"
  '

  [ "$status" -eq 0 ] || {
    echo "$output"
    false
  }
}

@test "Linear next actively searches for good parallel candidates" {
  run bash -c '
    set -e
    cd "'"$BATS_TEST_DIRNAME"'/.."
    skill="skills/linear:next/SKILL.md"

    pin "recommends the best one, and actively searches for 2-4 additional good issues that can be implemented in parallel with it" "$skill"
    pin "and the best recommendation has four good parallel candidates, or every candidate collected in Step 4 has been enriched and assessed" "$skill"
    pin "Reaching the collection cap bounds the candidate set but is not by itself a reason to stop enriching it." "$skill"
    pin "independent of both the recommendation and every other issue in the proposed parallel set" "$skill"
    pin "Finding up to \`--count\` ready issues and a defensible parallel set is part of the required result." "$skill"
    pin "do not use low-value filler merely to reach four" "$skill"
    pin "Never present uncertain or dependent issues as good parallel candidates." "$skill"
  '

  [ "$status" -eq 0 ] || {
    echo "$output"
    false
  }
}

@test "Linear next tries to find ten ready issues by default" {
  run bash -c '
    set -e
    cd "'"$BATS_TEST_DIRNAME"'/.."
    skill="skills/linear:next/SKILL.md"

    pin "[--count <n>]" "$skill"
    pin "\`--count <n>\`: number of ready issues to try to find and rank. Default 10, maximum 25." "$skill"
    pin "The skill tries to find 10 ready issues by default" "$skill"
    pin "Map a requested number of issues, such as \`find 5 issues\`, to \`--count\`." "$skill"
    pin "a \`--count\` outside 1-25" "$skill"
    pin "Continue through further batches until \`--count\` issues pass every readiness and hard-filter requirement" "$skill"
    pin "keep the top \`--count\` as the ranked shortlist, starting with the recommendation" "$skill"
    pin "state how many were found against the requested count" "$skill"
    pin "Never pad the ranked shortlist with issues that fail readiness or a hard filter." "$skill"
    pin "Ranked shortlist ({found} of {count} ready issues):" "$skill"
  '

  [ "$status" -eq 0 ] || {
    echo "$output"
    false
  }
}

@test "Linear next estimates UI/UX work for every shortlisted issue" {
  run bash -c '
    set -e
    cd "'"$BATS_TEST_DIRNAME"'/.."
    skill="skills/linear:next/SKILL.md"
    rubric="skills/linear:next/references/scoring-rubric.md"

    pin "| Rank | Issue | Plain-language summary | State | Pool | UI/UX work |" "$skill"
    pin "Estimate \`UI/UX work\` as \`None\`, \`Low\`, \`Medium\` or \`High\` for every issue in the ranked shortlist" "$skill"
    pin "## UI/UX Work" "$rubric"
    pin "| \`None\` | No user-facing change" "$rubric"
    pin "| \`Low\` |" "$rubric"
    pin "| \`Medium\` |" "$rubric"
    pin "| \`High\` |" "$rubric"
    pin "Do not judge from labels or title keywords alone." "$rubric"
    pin "The estimate describes the work; it does not change value, readiness or rank." "$rubric"
  '

  [ "$status" -eq 0 ] || {
    echo "$output"
    false
  }
}

@test "Linear next offers new Conductor workspaces only when it can start them and only on an explicit yes" {
  run bash -c '
    set -e
    cd "'"$BATS_TEST_DIRNAME"'/.."
    skill="skills/linear:next/SKILL.md"
    launch="skills/linear:next/references/cloud-launch.md"

    test -f "$launch"
    test -f "skills/linear:next/scripts/cloud-launch.py"
    pin "10. **Offer to start the work in new Conductor workspaces.**" "$skill"
    pin "scripts/cloud-launch.py\" detect" "$skill"
    pin "A cloud workspace is one where \`CONDUCTOR_IS_LOCAL\` is \`0\`, and a local workspace one where it is \`1\`." "$skill"
    pin "On \`not_cloud\`, end without mentioning Conductor." "$skill"
    pin "On \`local\`, continue only when Conductor'"'"'s \`CreateWorkspace\` tool (\`mcp__conductor__CreateWorkspace\`) is already present in the current tool set. Detect it by presence; never call it to probe." "$skill"
    pin "On \`ok\`, or on \`local\` with \`CreateWorkspace\` present, read \`references/cloud-launch.md\` and follow it" "$skill"
    pin "Nothing here runs without the user'"'"'s explicit yes in this run." "$launch"
    pin "Only an explicit yes to this question in this session enables it" "$launch"
    pin "Pass \`--adversarial-review\` only after that separate explicit yes" "$launch"
    pin "never compose or edit a launch message yourself" "$launch"
    pin "Offer an issue only when it is \`agent-ready\` with startability \`ready-to-start\`" "$launch"
    pin "whose first message runs \`trackbed:linear:issue-to-pr {ISSUE-ID} --ship\`" "$launch"
    pin "Name every offered issue whose state type is \`unstarted\`" "$launch"
    pin "a yes here also confirms moving it to its started status" "$launch"
    pin "Name every other offered issue whose state type is not \`backlog\`, such as a \`started\` issue: issue-to-pr still asks once in that workspace" "$launch"
    pin "Pass \`--unstarted '"'"'{ISSUE-ID}'"'"'\` for every confirmed issue whose state type, as fetched in this run, is exactly \`unstarted\`" "$launch"
    pin "Never pass it for any other state type." "$launch"
    pin -- "[--unstarted '"'"'{ISSUE-ID}'"'"' [--unstarted ...]]" "$launch"
    pin "For an issue whose state type is \`unstarted\`, such as To-do, the launch message also carries the user'"'"'s confirmation" "$skill"
    pin "whether those issues should use a different model than the None and Low ones" "$launch"
    pin "Treat anything other than a clear yes with a selection as no, and start nothing." "$launch"
    pin "Accept only the \`claude\` and \`codex\` agents" "$launch"
    pin "Never run \`launch\` again for the same issues in this run, and never create workspaces with \`conductor\` directly." "$launch"
    pin "The helper retries only an HTTP 429 rate limit, which creates nothing" "$launch"
    pin "python3 \"{cloud-launch-helper}\" messages [--adversarial-review]" "$launch"
    pin "Generate three new UUIDs for the issue, a workspace ID, a session ID, and a message ID, and keep them for every retry of this issue." "$launch"
    pin "and its \`message\` exactly as the helper returned it." "$launch"
    pin "Never compose, edit, or append to a message." "$launch"
    pin "call it once more with the same three IDs" "$launch"
    pin "Stop at the first issue that is not \`created\`" "$launch"
    pin "never use the \`conductor\` CLI on this route, and never message, cancel, or archive the workspaces you created." "$launch"
    pin "runs can proceed in parallel on this Mac after each workspace finishes setup" "$launch"
    pin "Run it in the foreground with the longest command timeout the host allows, at least 10 minutes" "$launch"
  '

  [ "$status" -eq 0 ] || {
    echo "$output"
    false
  }
}

@test "Linear next checks local refs and reports the actual startup state" {
  local launch="$BATS_TEST_DIRNAME/../skills/linear:next/references/cloud-launch.md"
  grep -qF "git show-ref --verify --quiet 'refs/heads/{branchName}'" "$launch"
  grep -qF 'Offer the issue only on exit 1' "$launch"
  grep -qF 'Repeat the local branch check for the confirmed issues' "$launch"
  grep -qF 'startup failed and Conductor cleaned up the workspace for an ID in `missingIds`' "$launch"
  grep -qF 'Count `created` on the cloud route and `ready` on the local route' "$launch"
}

@test "Linear next summarizes every reported issue in plain language" {
  run bash -c '
    set -e
    cd "'"$BATS_TEST_DIRNAME"'/.."
    skill="skills/linear:next/SKILL.md"

    pin "Use one or two concise sentences that explain the problem to solve or the outcome that will change and why it matters." "$skill"
    pin "Prefer familiar words and direct phrasing." "$skill"
    pin "Plain-language summary: {one or two concise sentences explaining the problem or outcome and why it matters}" "$skill"
    pin "| Issue | Plain-language summary | Why independent | Caveat |" "$skill"
    pin "Every issue shown anywhere in the report must include its plain-language summary." "$skill"
    pin "internal jargon, unexplained acronyms, implementation details, or a restatement of its title" "$skill"
  '

  [ "$status" -eq 0 ] || {
    echo "$output"
    false
  }
}

@test "Linear next parses a leading team deterministically and reports agent-readiness only on request" {
  run bash -c '
    set -e
    cd "'"$BATS_TEST_DIRNAME"'/.."
    skill="skills/linear:next/SKILL.md"

    pin "match the longest exact leading substring against available Linear team names, keys, and IDs" "$skill"
    pin "If one matches, consume it as the team and parse the remainder as the query" "$skill"
    pin "Do not invent quoting or delimiter syntax." "$skill"
    pin "Otherwise do not perform or report the stricter autonomous classification." "$skill"
    pin "Omit the Agent-readiness field and columns when autonomous readiness was not requested." "$skill"
  '

  [ "$status" -eq 0 ] || {
    echo "$output"
    false
  }
}

@test "Linear workflows share one autonomous readiness contract" {
  run python3 - "$BATS_TEST_DIRNAME/../scripts/synced-contracts.yaml" "$BATS_TEST_DIRNAME/../.." << 'PY'
import json
import pathlib
import re
import sys

registry_path, repo_root = map(pathlib.Path, sys.argv[1:])
registry = json.loads(registry_path.read_text())
contract = next(
    item for item in registry["text_contracts"]
    if item["name"] == "linear-agent-readiness-rubric"
)
assert len(contract["paths"]) == 2
blocks = []
for relative_path in contract["paths"]:
    text = (repo_root / relative_path).read_text()
    match = re.search(contract["extract_regex"], text)
    assert match is not None, relative_path
    blocks.append(match.group(1))
assert blocks[0] == blocks[1]
PY

  [ "$status" -eq 0 ] || {
    echo "$output"
    false
  }
}

@test "Linear next checks the full backlog with --all" {
  run bash -c '
    set -e
    cd "'"$BATS_TEST_DIRNAME"'/.."
    skill="skills/linear:next/SKILL.md"

    pin "[--limit <n>|--all]" "$skill"
    pin "\`--all\`: check the full backlog. Collect every candidate that matches the other filters, with no per-pool cap" "$skill"
    pin "instead of stopping once \`--count\` ready issues and a parallel set are found" "$skill"
    pin "It widens coverage only" "$skill"
    pin "Cannot be combined with \`--limit\`." "$skill"
    pin "If \`--all\` and \`--limit\` are combined, stop and ask the user to choose one." "$skill"
    pin "to \`--all\`." "$skill"
    pin "With \`--all\`, the pool has no cap" "$skill"
    pin "Never stop paging early or sample the backlog." "$skill"
    pin "With \`--all\`, skip the early stop: enrich and assess every candidate collected in Step 4" "$skill"
    pin "\`full backlog ({assessed} of {collected} candidates assessed)\`" "$skill"
  '

  [ "$status" -eq 0 ] || {
    echo "$output"
    false
  }
}
