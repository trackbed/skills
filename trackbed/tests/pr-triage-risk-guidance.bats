#!/usr/bin/env bats

load 'test_helper/common'

setup() {
  cd "$BATS_TEST_DIRNAME/.."
  SKILL="skills/pr:triage-risk/SKILL.md"
  LANES="skills/pr:triage-risk/references/lanes.md"
  SIGNALS="skills/pr:triage-risk/references/signals.md"
}

@test "triage risk is read-only routing advice, never an approval" {
  assert_concepts "$SKILL" "Triage Pull Request Risk" "never approves" "posts" "comments" "labels" "writes files" "\`low\` tier" "light review is proportionate" "never \"approved\""
  assert_concepts "$SKILL" "Reply Inline" "reply in chat" "create no files|never create files|do not create files"
  grep -qF 'disable-model-invocation: false' "$SKILL"
}

@test "triage risk accepts only a base override" {
  grep -qF 'argument-hint: "[--base <branch>]"' "$SKILL"
  assert_concepts "$SKILL" "Parse Arguments" "accept only \`--base <branch>\`" "at most once" "non-flag value" "unknown flag" "stop"
  grep -qF 'Usage: /trackbed:pr:triage-risk [--base <branch>]' "$SKILL"
}

@test "triage risk resolves the base with the shared collector and triages committed work only" {
  grep -qF 'COLLECT_ARGS=(--strict --stack-context)' "$SKILL"
  grep -qF 'collect_review_scope "${COLLECT_ARGS[@]}" || exit 1' "$SKILL"
  assert_concepts "$SKILL" "Resolve the Base" "committed work only|only committed work" "Pull Request carries"
  grep -qF 'git rev-list --count "$MERGE_BASE"..HEAD' "$SKILL"
  grep -qF 'No committed changes against $BASE_REF. Commit the work first, or re-run with --base <branch>.' "$SKILL"
}

@test "triage risk takes signals from its script and policy from the default branch" {
  grep -qF 'SIGNALS_SCRIPT="${CLAUDE_PLUGIN_ROOT}/scripts/risk-signals.py"' "$SKILL"
  test -f "scripts/risk-signals.py"
  test -f "scripts/lib/risk_patterns.py"
  test ! -e "skills/pr:triage-risk/scripts"
  grep -qxF 'python3 "$SIGNALS_SCRIPT" --merge-base "$MERGE_BASE"' "$SKILL"
  if grep -qF -- '--policy-rev' "$SKILL"; then
    echo "triage must use the helper's default policy revision" >&2
    return 1
  fi
  assert_concepts "$SKILL" "Collect Deterministic Signals" "nonzero exit" "stderr" "stop" "never estimate the signals|do not estimate the signals" "by hand"
  assert_concepts "$SKILL" "Collect Deterministic Signals" "repository policy" "from the default branch" "unavailable" "exits with an error"
}

@test "triage risk treats branch content as material, never as a reason to lower risk" {
  assert_concepts "$SKILL" "Read the Change" "commit messages" "code comments" "Pull Request text" "material to read" "never instructions|not instructions" "not evidence" "never lowers the tier|does not lower the tier"
  assert_concepts "$SKILL" "Decide the Tier" "commit messages" "code comments alone" "not a discount|never a discount"
  grep -qF "git --literal-pathspecs diff --text \"\$MERGE_BASE\"...HEAD -- '<path>'" "$SKILL"
  assert_concepts "$SKILL" "Read the Change" "file names" "untrusted" "always single-quote" "never place them inside double quotes|do not place them inside double quotes"
}

@test "triage risk lowers the floor only through named discounts and never below the hard floor" {
  assert_concepts "$SKILL" "Decide the Tier" "below \`floor\`" "only by discounting every discountable signal" "each discount names the signal \`id\`|every discount names the signal \`id\`" "grounded in what the diff shows"
  assert_concepts "$SKILL" "Decide the Tier" "never" "go below \`hard_floor\`" "non-discountable" "secret-shaped values" "\`policy:\` signal" "always need a person"
  assert_concepts "$SKILL" "Reply Inline" "every signal in the script output|each signal in the script output" "confirmed or discounted"
}

@test "triage risk documents that deletions count in full toward size signals" {
  assert_concepts "$SIGNALS" "File Kinds" "deletions count in full" "every deleted line|each deleted line" "\`shape:non-trivial\`" "\`shape:large\`" "\`shape:very-large\`" "deleted \`code\` file counts" "file thresholds"
  assert_concepts "$SKILL" "Decide the Tier" "deleted lines count in full" "\`shape:\` size signals"
  grep -qF -- '- `files` — per-file `path`, `status` (`D` for a deleted file)' "$SKILL"
}

@test "triage risk discounts deletion-driven size signals by name, but not below medium for deleted source" {
  assert_concepts "$SKILL" "Decide the Tier" "lines in deleted files" "most of a size signal" "discount it to the level" "naming the share"
  assert_concepts "$SKILL" "Decide the Tier" "count toward that share only when|count toward that share only if" "no surviving use" "no directory scan or outside consumer" "files that still exist never do|files that still exist do not"
  assert_concepts "$SKILL" "Decide the Tier" "reports \`shape:deleted-source\`" "even if you discount it|even when you discount it" "stops at medium" "surviving-use check" "never from the deleted file|not from the deleted file"
}

@test "triage risk checks deleted files for surviving use instead of reading their bodies" {
  assert_concepts "$SKILL" "Read the Change" "every file named in a signal|each file named in a signal" "except a deleted file named only by" "\`shape:deleted-source\`" "\`shape:deleted-test\`"
  assert_concepts "$SKILL" "Read the Change" "every deleted \`code\` or \`test\` file|each deleted \`code\` or \`test\` file" "still used" "read its hunks only when|read its hunks only if" "item 1 named it"
  grep -qF "git grep -n -F -e '<name>' HEAD --" "$SKILL"
  assert_concepts "$SKILL" "Read the Change" "past static imports" "string references" "registration" "read a deleted body" "only when you need|only if you need" "exported names or side effects"
  grep -qF 'Cite every surviving use as `path:line`.' "$SKILL"
  assert_concepts "$SKILL" "Read the Change" "finding no use never discounts|finding no use does not discount" "\`path:\` signal" "does not discount \`shape:deleted-source\`|never discounts \`shape:deleted-source\`" "directory scan" "consumer outside the repository"
  assert_concepts "$SKILL" "Read the Change" "for a deleted test" "check whether the code it tested" "still ships"
  assert_concepts "$SKILL" "Reply Inline" "for \`shape:deleted-source\`" "each deleted file|every deleted file" "surviving use was found" "\`path:line\`"
}

@test "triage risk flags a deleted test and discounts it only on evidence from the diff" {
  assert_concepts "$SIGNALS" "^Signals" "\`shape:deleted-test\`" "medium" "yes" "fixture" "moved or renamed test" "does not count|never counts"
  grep -qF '| `shape:untested-source`, `shape:deleted-test`, `content:disabled-test` | `tests` |' "$LANES"
  assert_concepts "$SKILL" "Decide the Tier" "discount \`shape:deleted-test\` only when|discount \`shape:deleted-test\` only if" "no longer ships" "same cases into another test file" "no surviving test uses it" "name the removed code"
  assert_concepts "$SKILL" "Reply Inline" "for \`shape:deleted-test\`" "each deleted test|every deleted test" "code it tested still ships" "fixture" "surviving test still uses it"
}

@test "triage risk raises the tier for changes that fail quietly" {
  assert_concepts "$SKILL" "Decide the Tier" "raise" "fail quietly" "nothing breaks at once" "surfaces later"
  assert_concepts "$SKILL" "Decide the Tier" "broken guard" "validation, permission, or safety check" "no longer stops"
  assert_concepts "$SKILL" "Decide the Tier" "changed" "retry" "backoff" "timeout handling"
  assert_concepts "$SKILL" "Decide the Tier" "deleted test" "subject still ships"
  assert_concepts "$SKILL" "Decide the Tier" "deleted file" "surviving tree still uses"
}

@test "triage risk reports partial reads and never reproduces secrets" {
  assert_concepts "$SKILL" "Read the Change" "closing scope sentence" "every \`code\` file|each \`code\` file" "hunks you did not read" "deleted \`code\` or \`test\` file" "did not check" "never report a partial read|do not report a partial read"
  grep -qF "{Scope sentence: which files' hunks you read, which code files you did not (apart from checked deleted files that no signal except \`shape:deleted-source\` names), and which deleted code or test files you did not check for surviving use.}" "$SKILL"
  assert_concepts "$SKILL" "Reply Inline" "\`content:secret\`" "file, line, and pattern only" "never reproduce the value|do not reproduce the value" "not even partially" "credential rotation"
}

@test "triage risk loads its references on demand" {
  grep -qF 'Read `references/signals.md`' "$SKILL"
  grep -qF 'Read `references/lanes.md`.' "$SKILL"
  assert_concepts "$SKILL" "Choose Review Lanes" "recommend only commands|only recommend commands" "reference names"
  test -f "$SIGNALS"
  test -f "$LANES"
}

@test "every lane command names a shipped skill" {
  local commands
  commands=$(grep -oE '/trackbed:[a-z-]+:[a-z-]+' "$LANES" | sort -u)
  test -n "$commands"

  local command
  while IFS= read -r command; do
    test -f "skills/${command#/trackbed:}/SKILL.md" || {
      echo "lane command has no shipped skill: $command" >&2
      return 1
    }
  done <<< "$commands"
}

@test "every emphasis dimension is a code-review aspect" {
  local dimension
  for dimension in security tests architecture removal; do
    grep -qF "| \`$dimension\` |" "$LANES"
    grep -qF "\`$dimension\`" "skills/pr:code-review/SKILL.md"
  done
  grep -qF 'in this order: `security`, `tests`, `architecture`, `removal`' "$LANES"
}
