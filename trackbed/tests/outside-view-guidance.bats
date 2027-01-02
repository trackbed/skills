#!/usr/bin/env bats

load 'test_helper/common'

setup() {
  PLUGIN_ROOT="$BATS_TEST_DIRNAME/.."
  SKILL="$PLUGIN_ROOT/skills/code:outside-view/SKILL.md"
  PERSONAS="$PLUGIN_ROOT/skills/code:outside-view/references/personas.md"
  TEMPLATE="$PLUGIN_ROOT/skills/code:outside-view/assets/report-template.md"
  # The report headings live inside the template's Markdown example.
  REPORT="$BATS_TEST_TMPDIR/report.md"
  sed -n '/^```markdown$/,/^```$/{ /^```/!p; }' "$TEMPLATE" > "$REPORT"
}

@test "outside-view cross-model rating is opt-in, different-family, and fail-closed" {
  run python3 - "$SKILL" "$PERSONAS" << 'PY'
import pathlib
import sys

skill = pathlib.Path(sys.argv[1]).read_text()
personas = pathlib.Path(sys.argv[2]).read_text()

required = {
    "opt-in argument": "--cross-model",
    "repository consent": "explicit repository-scoped opt-in",
    "host-family gate": "different from `HOST_MODEL_FAMILY`",
    "isolation profile": "verified isolation profile",
    "no raw CLI": "A raw `codex exec`, `gemini`, or equivalent command",
}
combined = skill + "\n" + personas
missing = [name for name, phrase in required.items() if phrase not in combined]
if "--no-cross-model" in combined:
    missing.append("legacy default-on flag still present")
raise SystemExit("missing cross-model contracts: " + ", ".join(missing) if missing else 0)
PY
  [ "$status" -eq 0 ] || {
    echo "$output"
    false
  }
}

@test "outside-view enforces supported rater bounds and a successful quorum" {
  run python3 - "$SKILL" << 'PY'
import pathlib
import sys

text = pathlib.Path(sys.argv[1]).read_text()
required = {
    "hard bounds": "RATER_COUNT < 3` or `RATER_COUNT > 6",
    "success quorum": "at least 3 successful, parseable in-repo raters",
    "preserve report": "stop without overwriting `OUTPUT_PATH`",
    "successful denominators": "successful, parseable in-repo raters only",
}
missing = [name for name, phrase in required.items() if phrase not in text]
raise SystemExit("missing rater contracts: " + ", ".join(missing) if missing else 0)
PY
  [ "$status" -eq 0 ] || {
    echo "$output"
    false
  }
}

@test "outside-view closes a below-quorum run only after all slots are terminal" {
  assert_concepts "$SKILL" "Elicit" "interrupted" "missing" "running" "resume"
  assert_concepts "$SKILL" "Elicit" "below quorum" "every slot" "manifest" "status" "complete" "fresh run" "without overwriting"
}

@test "outside-view keeps the optional extra outside quorum and aggregates" {
  assert_concepts "$SKILL" "Elicit" "in-repo raters only" "quorum" "mean" "support" "majority" "cross-model" "separate" "two in-repo successes" "fall short"
  assert_concepts "$SKILL" "Cluster" "cross-model only" "out of" "recurrence"
  assert_concepts "$REPORT" "Scorecard" "qualified quorum" "documented" "reduced" "reasons"
}

@test "outside-view rejects late attempts and keeps original isolation evidence" {
  assert_concepts "$SKILL" "Elicit" "run ID and key" "slot ID" "exact launch" "attempt ID" "discard late" "never replace" "terminal result"
  assert_concepts "$SKILL" "Elicit" "interrupted" "new reader" "original isolation" "freshness" "exclude" "missing" "reduced"
}

@test "outside-view breaks trends and promotion streaks at qualified or legacy rows" {
  assert_concepts "$SKILL" "Comparison with Earlier Runs" "all" "documented controls" "version" "resolved model" "tool settings" "protocol" "successful in-repo count"
  assert_concepts "$SKILL" "Comparison with Earlier Runs" "immediately previous" "qualified or mixed" "missing" "changed group" "breaks" "never bridge"
  assert_concepts "$SKILL" "Delta Against" "matching consecutive runs" "missing audit" "without a streak or promotion"
  assert_concepts "$SKILL" "Write Report" "prior" "comparison records verbatim" "append" "external-only"
  assert_concepts "$REPORT" "Comparison records" "v1" "row" "run ID" "revision" "group" "audit"
  assert_concepts "$REPORT" "Comparison records" "slot ID" "history basis" "instruction exposure" "tool limits" "reason"
}

@test "outside-view publishes history and comparison records together and resumes after replacement" {
  assert_concepts "$SKILL" "Write Report" "history row" "comparison record" "run ID" "exactly one"
  assert_concepts "$SKILL" "Write Report" "atomic_write" "temporary" "replace" "only after" "complete" "failure" "running"
  assert_concepts "$SKILL" "Select Raters" "resume" "run ID" "history row" "comparison record" "complete" "without rewriting"
}

@test "outside-view history persists every blind-spot fingerprint" {
  run python3 - "$SKILL" "$TEMPLATE" << 'PY'
import pathlib
import sys

skill = pathlib.Path(sys.argv[1]).read_text()
template = pathlib.Path(sys.argv[2]).read_text()
required_skill = [
    "durable fingerprint",
    "complete blind-spot fingerprint list",
    "every blind-spot `fingerprint: title`",
]
missing = [phrase for phrase in required_skill if phrase not in skill]
if "| Blind spots |" not in template:
    missing.append("Blind spots history column")
if "source for recurrence counting" not in template:
    missing.append("recurrence source contract")
raise SystemExit("missing history contracts: " + ", ".join(missing) if missing else 0)
PY
  [ "$status" -eq 0 ] || {
    echo "$output"
    false
  }
}

@test "outside-view template tables keep one cell count per table" {
  run python3 - "$TEMPLATE" << 'PY'
import pathlib
import re
import sys

lines = pathlib.Path(sys.argv[1]).read_text().splitlines()
tables, current = [], []
for number, line in enumerate(lines, 1):
    if line.startswith("|"):
        current.append((number, line))
    elif current:
        tables.append(current)
        current = []
if current:
    tables.append(current)

problems = []
for table in tables:
    header_cells = len(re.split(r"(?<!\\)\|", table[0][1].strip().strip("|")))
    for number, line in table:
        cells = len(re.split(r"(?<!\\)\|", line.strip().strip("|")))
        if cells != header_cells:
            problems.append(f"line {number}: {cells} cells, header has {header_cells}")
if not any("| Model diversity |" in line for table in tables for _, line in table):
    problems.append("Run History table not found")
raise SystemExit("\n".join(problems) if problems else 0)
PY
  [ "$status" -eq 0 ] || {
    echo "$output"
    false
  }
}

@test "outside-view clustering covers semantic paraphrases and minority support" {
  run python3 - "$SKILL" << 'PY'
import pathlib
import sys

text = pathlib.Path(sys.argv[1]).read_text()
required = {
    "semantic grouping": "even when raters use different wording",
    "split definition": "any non-majority multi-rater cluster",
    "single voice": "exactly one supporting rater",
}
missing = [name for name, phrase in required.items() if phrase not in text]
if "Merge only near-verbatim duplicates" in text:
    missing.append("contradictory near-verbatim rule still present")
raise SystemExit("missing clustering contracts: " + ", ".join(missing) if missing else 0)
PY
  [ "$status" -eq 0 ] || {
    echo "$output"
    false
  }
}

@test "outside-view revalidates canonical output containment before overwrite" {
  run python3 - "$SKILL" << 'PY'
import pathlib
import sys

text = pathlib.Path(sys.argv[1]).read_text()
required = {
    "canonical root": "canonical working-tree root",
    "leaf symlink": "existing output that is a symlink",
    "parent symlink": "existing symlink in its parent path",
    "pre-write recheck": "Repeat the canonical containment",
}
missing = [name for name, phrase in required.items() if phrase not in text]
raise SystemExit("missing output-boundary contracts: " + ", ".join(missing) if missing else 0)
PY
  [ "$status" -eq 0 ] || {
    echo "$output"
    false
  }
}
