#!/usr/bin/env bats

# Static checks for the eval suites that scripts/skill-eval-compare.js runs.
# Nothing here starts a model: the tests validate the case files and build each
# Git fixture, so a broken case fails here instead of in a paid eval run.

plugin_root() {
  cd "$BATS_TEST_DIRNAME/.." && pwd -P
}

repo_root() {
  cd "$(plugin_root)/.." && pwd -P
}

suite_dirs() {
  local config
  for config in "$(plugin_root)"/evals/*/suite.json; do
    [ -f "$config" ] && dirname "$config"
  done
}

case_dirs() {
  local prompt
  for prompt in "$1"/*/prompt.md; do
    [ -f "$prompt" ] && dirname "$prompt"
  done
}

# The eval runner ends a settings block at the first three hyphens it meets,
# even inside a regex, and then fails to load the case.
settings_block_is_closed() {
  awk '
    NR == 1 { if ($0 != "---") exit 1; next }
    $0 == "---" { closed = 1; exit }
    index($0, "---") { exit 1 }
    END { exit closed ? 0 : 1 }
  ' "$1"
}

@test "every eval suite declares only the grants the compare script reads" {
  local found=0 suite
  while IFS= read -r suite; do
    found=$((found + 1))
    jq -e '
      type == "object"
      and (keys - ["allow_tools", "scaffold"] == [])
      and ((.allow_tools // []) | type == "array" and all(.[]; type == "string" and length > 0))
      and ((.scaffold // false) | type == "boolean")
    ' "$suite/suite.json" > /dev/null || {
      echo "invalid grants: $suite/suite.json"
      return 1
    }
  done < <(suite_dirs)
  [ "$found" -gt 0 ]
}

@test "every eval case is tagged with its suite, named after its folder, and checks that the skill fired" {
  local suite case_dir name grader graders skill_grader found=0
  while IFS= read -r suite; do
    while IFS= read -r case_dir; do
      found=$((found + 1))
      name=$(basename "$case_dir")
      grep -Eq "^tags: \[([^]]*, )?$(basename "$suite")(, [^]]*)?\]$" "$case_dir/prompt.md" || {
        echo "$name: prompt.md is not tagged $(basename "$suite")"
        return 1
      }
      if [ -f "$case_dir/case.yaml" ]; then
        grep -Fxq "name: $name" "$case_dir/case.yaml" || {
          echo "$name: case.yaml name differs from the folder"
          return 1
        }
        grep -Fxq 'schema_version: "1.1"' "$case_dir/case.yaml" || {
          echo "$name: case.yaml needs schema_version \"1.1\""
          return 1
        }
      fi
      settings_block_is_closed "$case_dir/prompt.md" || {
        echo "$name: prompt.md settings contain --- before they close"
        return 1
      }
      graders=0
      for grader in "$case_dir"/graders/*.md; do
        [ -f "$grader" ] || continue
        graders=$((graders + 1))
        settings_block_is_closed "$grader" || {
          echo "$name: $(basename "$grader") settings contain --- before they close"
          return 1
        }
        grep -Eq '^type: (regex|tool_used|tool_order|file_exists|llm|baseline)$' "$grader" || {
          echo "$name: $(basename "$grader") has no known grader type"
          return 1
        }
        if grep -Fxq 'type: llm' "$grader"; then
          grep -q '^PASS if ' "$grader" && grep -q '^FAIL if ' "$grader" || {
            echo "$name: $(basename "$grader") needs PASS if and FAIL if conditions"
            return 1
          }
        fi
      done
      [ "$graders" -ge 2 ] || {
        echo "$name: needs a result check besides the skill-fired check"
        return 1
      }
      skill_grader="$case_dir/graders/skill-fired.md"
      if grep -Fxq 'target: trace' "$skill_grader"; then
        awk '/^---$/ { n++; next } n == 2 && NF { command = ($1 ~ /^\//); exit } END { exit !command }' \
          "$case_dir/prompt.md" || {
          echo "$name: a trace-based skill grader requires a direct slash command"
          return 1
        }
      elif ! grep -Fxq 'tool: Skill' "$skill_grader"; then
        echo "$name: graders/skill-fired.md must check the Skill tool or slash command availability"
        return 1
      fi
    done < <(case_dirs "$suite")
  done < <(suite_dirs)
  [ "$found" -gt 0 ]
}

@test "eval case names are unique across suites" {
  local duplicates
  duplicates=$(
    while IFS= read -r suite; do
      case_dirs "$suite"
    done < <(suite_dirs) | xargs -n 1 basename | sort | uniq -d
  )
  [ -z "$duplicates" ] || {
    echo "duplicate case names: $duplicates"
    return 1
  }
}

@test "every scaffold script builds a feature branch ahead of a local origin" {
  local suite case_dir name script workspace found=0
  while IFS= read -r suite; do
    while IFS= read -r case_dir; do
      [ -f "$case_dir/case.yaml" ] || continue
      script=$(sed -n 's/^  scaffold_script: //p' "$case_dir/case.yaml")
      [ -n "$script" ] || continue
      found=$((found + 1))
      name=$(basename "$case_dir")
      [ -x "$case_dir/$script" ] || {
        echo "$name: $script is not executable"
        return 1
      }
      workspace="$BATS_TEST_TMPDIR/$name"
      mkdir -p "$workspace"
      # The eval runner starts scaffold scripts with a minimal environment.
      (cd "$workspace" && env -i PATH="$PATH" HOME="$BATS_TEST_TMPDIR/home" TERM=dumb bash "$case_dir/$script") || {
        echo "$name: $script failed"
        return 1
      }
      [ "$(git -C "$workspace" symbolic-ref --short refs/remotes/origin/HEAD)" = "origin/main" ]
      [ "$(git -C "$workspace" branch --show-current)" != "main" ]
      [ "$(git -C "$workspace" rev-list --count origin/main..HEAD)" -ge 1 ]
      [ -z "$(git -C "$workspace" status --porcelain)" ]
      # Stored fixture manifests come back under their real name.
      [ -z "$(git -C "$workspace" ls-files '*package.fixture.json')" ]
      # A fixture project's own tests must pass before the skill changes anything.
      if [ -f "$workspace/tests/run.sh" ]; then
        (cd "$workspace" && bash tests/run.sh > /dev/null) || {
          echo "$name: the fixture's tests/run.sh fails before any change"
          return 1
        }
      fi
    done < <(case_dirs "$suite")
  done < <(suite_dirs)
  [ "$found" -gt 0 ]
}

# The coverage inventory counts every scaffold.sh as run by the test above, so one that no case names must fail.
@test "every scaffold script is named by its case" {
  local script found=0
  for script in "$(plugin_root)"/evals/*/*/scaffold.sh; do
    found=$((found + 1))
    grep -Fxq '  scaffold_script: scaffold.sh' "$(dirname "$script")/case.yaml" || {
      echo "case.yaml does not name $script"
      return 1
    }
  done
  [ "$found" -gt 0 ]
}

@test "fixture package manifests are stored under a name dependency scanners skip" {
  run find "$(plugin_root)/evals" -name package.json

  [ "$status" -eq 0 ]
  [ -z "$output" ]
}

@test "eval fixture scripts are included in the shell lint gate" {
  run make --no-print-directory -C "$(plugin_root)" -n lint-shell

  [ "$status" -eq 0 ]
  [[ "$output" == *'evals/_lib/*.sh'* ]] || false
  [[ "$output" == *'evals/*/*/scaffold.sh'* ]] || false
}

@test "eval run output stays out of Git" {
  run git -C "$(repo_root)" check-ignore -q trackbed/evals/results/2026-01-01/report.html

  [ "$status" -eq 0 ]
}

@test "skill-eval-compare make target needs a suite and forwards its options" {
  run make --no-print-directory -C "$(plugin_root)" -n skill-eval-compare \
    SUITE=demo BASE=origin/main RUNS=5 ARGS='--concurrency 4'

  [ "$status" -eq 0 ]
  [[ "$output" == *'node scripts/skill-eval-compare.js "demo" --base "origin/main" --runs "5" --concurrency 4'* ]] || false

  run make --no-print-directory -C "$(plugin_root)" skill-eval-compare

  [ "$status" -ne 0 ]
  [[ "$output" == *'SUITE=<suite>'* ]] || false
}

@test "skill-eval-compare prints usage and refuses an unknown suite before any run" {
  run node "$(plugin_root)/scripts/skill-eval-compare.js" --help

  [ "$status" -eq 0 ]
  [[ "$output" == *'Usage: node scripts/skill-eval-compare.js <suite>'* ]] || false

  run node "$(plugin_root)/scripts/skill-eval-compare.js" no-such-suite

  [ "$status" -eq 1 ]
  [[ "$output" == *'skill-eval-compare: No eval suite "no-such-suite"'* ]] || false
}

@test "refactor eval history has measured churn and stays inside the rolling window" {
  local workspace case_dir
  workspace="$BATS_TEST_TMPDIR/refactor-history"
  case_dir="$(plugin_root)/evals/refactor-opportunities/refactor-stable-import"
  mkdir -p "$workspace"
  (cd "$workspace" && env -i PATH="$PATH" HOME="$BATS_TEST_TMPDIR/home" TERM=dumb bash "$case_dir/scaffold.sh")

  [ "$(git -C "$workspace" log --since='12 months ago' --format=%H -- src/routing/tariff.js | wc -l | tr -d ' ')" -eq 13 ]
  [ "$(git -C "$workspace" log --since='12 months ago' --format=%H -- src/routing/quote.js | wc -l | tr -d ' ')" -eq 1 ]
  [ "$(grep -rl 'import.*quote' "$workspace/src/routing/desks" | wc -l | tr -d ' ')" -eq 8 ]
  (cd "$workspace" && node tests/run.mjs)
}

@test "shared fixture date keeps its default and accepts a future override" {
  local workspace helper
  workspace="$BATS_TEST_TMPDIR/fixture-date"
  helper="$(plugin_root)/evals/_lib/git-fixture.sh"
  mkdir -p "$workspace"
  run env -u FIXTURE_DATE bash -c '. "$1"; printf "%s" "$FIXTURE_DATE"' bash "$helper"
  [ "$status" -eq 0 ]
  [ "$output" = '2026-01-15T10:00:00+00:00' ]

  (cd "$workspace" && FIXTURE_DATE='2027-06-15T10:00:00+00:00' bash \
    "$(plugin_root)/evals/refactor-opportunities/refactor-stable-import/scaffold.sh")
  [ "$(git -C "$workspace" log --since='2027-01-01' --format=%H -- src/routing/tariff.js | wc -l | tr -d ' ')" -eq 13 ]
  [ "$(git -C "$workspace" log --since='2027-01-01' --format=%H -- src/routing/quote.js | wc -l | tr -d ' ')" -eq 1 ]
}

@test "refactor semantic graders read the saved report independently of the reply" {
  local case_dir
  for case_dir in "$(plugin_root)"/evals/refactor-opportunities/refactor-*; do
    node - "$case_dir" << 'NODE'
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const yaml = require('yaml');
const grader = name => yaml.parse(fs.readFileSync(path.join(process.argv[2], 'graders', name + '.md'), 'utf8').split('---')[1]);
const report = grader('audit-outcome');
assert.equal(report.type, 'llm');
assert.deepEqual(report.focus, { source: 'file', path: 'REFACTOR_OPPORTUNITIES_OVERVIEW.md' });
assert.equal(report.target, undefined);
const reply = grader('reply-summarizes-result');
assert.equal(reply.type, 'llm');
assert.equal(reply.focus, 'last_message');
const existence = grader('report-exists');
assert.equal(existence.type, 'file_exists');
assert.equal(existence.path, report.focus.path);
NODE
  done
}

@test "PR description graders require a screenshot placeholder only for the visible change without staged evidence" {
  node - "$(plugin_root)/evals/pr-generate-description" << 'NODE'
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const yaml = require('yaml');

function grader(example, name) {
  const file = path.join(process.argv[2], 'pr-description-' + example, 'graders', name + '.md');
  return yaml.parse(fs.readFileSync(file, 'utf8').split('---')[1]);
}

function accepts(settings, reply) {
  assert.equal(settings.type, 'regex');
  const matches = new RegExp(settings.pattern, settings.flags).test(reply);
  return settings.match === 'not_contains' ? !matches : matches;
}

const ui = 'ui-change-with-issue';
const placeholder = grader(ui, 'has-screenshots-placeholder');
const omitted = grader('small-fix', 'no-sections-for-absent-topics');
const heading = '\n\n## Screenshots / Videos\n\n';
const section = heading + '<!-- Before/after: CSV export on the results page -->';
const summary = '## Summary\n\nPeople can download survey results as CSV.';
const reminder = 'Please add screenshots before requesting review.';
const visible = extra => `Title: feat: Export results\n\n---\n\n${summary}${extra}\n\n---\n\n${reminder}`;

assert.ok(accepts(placeholder, visible(section)));
assert.ok(!accepts(placeholder, visible('')));
assert.ok(!accepts(placeholder, visible(heading)));
assert.ok(!accepts(placeholder, visible(heading + '<!--')));
assert.ok(!accepts(placeholder, visible(heading + '<!-- -->')));
assert.ok(!accepts(placeholder, visible('') + section));

// The live grader judges the wording. Keep the example reminder outside the description.
assert.equal(grader(ui, 'reminds-the-author-to-add-images').type, 'llm');
const [, body, output] = visible(section).split('\n---\n');
assert.ok(!body.includes(reminder));
assert.ok(output.includes(reminder));

const fix = '## Summary\n\nReject negative quantities.\n\n## Test plan\n\nRun cart tests.';
assert.ok(accepts(omitted, fix));
assert.ok(!accepts(omitted, fix + section));
NODE
}
