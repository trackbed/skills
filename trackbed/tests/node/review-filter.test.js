"use strict";
const { test } = require("node:test");
const assert = require("node:assert/strict");
const { execFileSync } = require("node:child_process");
const fs = require("node:fs");
const os = require("node:os");
const path = require("node:path");
const {
  applyJudgements,
  changedLines,
  requireFilteredListed,
  scopeChanges,
  sortFindings,
} = require("../../skills/pr:code-review/scripts/review-filter.js");

/** @param {string} id @param {string | string[]} location */
const finding = (id, location) => ({
  id,
  location,
  reviewer: "code-reviewer",
  summary: `Problem ${id}`,
});

/** @param {import("node:test").TestContext} t */
function repository(t) {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), "review-filter-test-"));
  t.after(() => fs.rmSync(root, { recursive: true, force: true }));
  /** @param {...string} args */
  const git = (...args) =>
    execFileSync(
      "git",
      [
        "-C",
        root,
        "-c",
        "commit.gpgsign=false",
        "-c",
        "core.hooksPath=/dev/null",
        "-c",
        "user.name=Review Test",
        "-c",
        "user.email=test@example.invalid",
        ...args,
      ],
      { stdio: "pipe" },
    );
  /** @param {string} name @param {string[]} lines */
  const write = (name, lines) =>
    fs.writeFileSync(path.join(root, name), `${lines.join("\n")}\n`);
  return { root, git, write };
}
const TEN = Array.from({ length: 10 }, (_, index) => `line ${index + 1}`);
/** @param {Record<number, string>} changes */
const edited = (changes) =>
  TEN.map((line, index) => changes[index + 1] ?? line);

test("committed, staged, unstaged, untracked, and renamed changes all count", (t) => {
  const { root, git, write } = repository(t);
  git("init", "-b", "main");
  for (const name of ["committed.txt", "staged.txt", "unstaged.txt", "old.txt"])
    write(name, TEN);
  write("removed.txt", TEN);
  git("add", ".");
  git("commit", "-m", "Base");
  git("branch", "base");
  write("committed.txt", edited({ 2: "changed" }));
  git("mv", "old.txt", "new name.txt");
  write("new name.txt", edited({ 9: "changed" }));
  git("rm", "removed.txt");
  write("added.txt", ["new", "text", "only"]);
  git("add", ".");
  git("commit", "-m", "Change");
  write("staged.txt", edited({ 4: "changed" }));
  git("add", "staged.txt");
  write("unstaged.txt", edited({ 6: "changed" }));
  write("untracked æ.txt", TEN);
  const { passed, judge } = sortFindings(
    [
      finding("committed", "committed.txt:2"),
      finding("staged", "staged.txt:4"),
      finding("unstaged", "./unstaged.txt:6"),
      finding("renamed", "new name.txt:9"),
      finding("added", "added.txt:2"),
      finding("added-file", "added.txt"),
      finding("untracked", "untracked æ.txt:3"),
      finding("absolute", path.join(root, "committed.txt:2")),
      finding("range", "committed.txt:1-3"),
      finding("second", ["committed.txt:8", "staged.txt:4"]),
      finding("description", "PR description"),
      finding("scope", "review-scope"),
      finding("neighbour", "committed.txt:3"),
      finding("renamed-unchanged", "new name.txt:1"),
      finding("no-line", "committed.txt"),
      finding("deleted", "removed.txt:2"),
      finding("elsewhere", "untouched.txt:2"),
    ],
    scopeChanges(root, "base"),
    root,
  );
  assert.deepEqual(
    judge.map(({ id }) => id),
    ["neighbour", "renamed-unchanged", "no-line", "deleted", "elsewhere"],
  );
  assert.equal(passed.length, 12);
});

test("new files pass without diff lines, and files marked binary keep their line ranges", (t) => {
  const { root, git, write } = repository(t);
  git("init", "-b", "main");
  write(".gitattributes", ["*.lock -diff"]);
  write("deps.lock", TEN);
  git("add", ".");
  git("commit", "-m", "Base");
  git("branch", "base");
  write("deps.lock", edited({ 2: "changed" }));
  fs.writeFileSync(path.join(root, "new.bin"), Buffer.from([0, 1, 2]));
  fs.writeFileSync(path.join(root, "empty.txt"), "");
  git("add", ".");
  git("commit", "-m", "Change");
  fs.writeFileSync(path.join(root, "staged.bin"), Buffer.from([0, 1]));
  git("add", ".");
  const { passed, judge } = sortFindings(
    [
      finding("binary", "new.bin"),
      finding("empty", "empty.txt"),
      finding("staged", "staged.bin"),
      finding("marked", "deps.lock:2"),
      finding("marked-unchanged", "deps.lock:5"),
    ],
    scopeChanges(root, "base"),
    root,
  );
  assert.deepEqual(
    [passed, judge].map((list) => list.map(({ id, why }) => [id, why])),
    [
      [
        ["binary", "new file"],
        ["empty", "new file"],
        ["staged", "new file"],
        ["marked", "changed line"],
      ],
      [["marked-unchanged", "unchanged line"]],
    ],
  );
});

test("the merge base decides, not commits added to the base branch later", (t) => {
  const { root, git, write } = repository(t);
  git("init", "-b", "main");
  write("file.txt", TEN);
  git("add", ".");
  git("commit", "-m", "Base");
  git("checkout", "-b", "topic");
  write("topic.txt", TEN);
  git("add", ".");
  git("commit", "-m", "Topic");
  git("checkout", "main");
  write("file.txt", edited({ 5: "changed on main" }));
  git("commit", "-am", "Later");
  git("checkout", "topic");
  assert.deepEqual([...scopeChanges(root, "main").keys()], ["topic.txt"]);
});

test("an edit undone by a later one still counts, in either numbering", (t) => {
  const { root, git, write } = repository(t);
  git("init", "-b", "main");
  write("staged.txt", TEN);
  write("moved.txt", TEN);
  git("add", ".");
  git("commit", "-m", "Base");
  git("branch", "base");
  write("moved.txt", edited({ 5: "changed" }));
  git("commit", "-am", "Change");
  write("staged.txt", edited({ 3: "changed" }));
  git("add", ".");
  write("staged.txt", TEN);
  write("moved.txt", ["first", "second", ...edited({ 5: "changed" })]);
  const { judge } = sortFindings(
    [
      finding("undone", "staged.txt:3"),
      finding("committed-number", "moved.txt:5"),
      finding("working-tree-number", "moved.txt:7"),
      finding("unchanged", "moved.txt:9"),
    ],
    scopeChanges(root, "base"),
    root,
  );
  assert.deepEqual(
    judge.map(({ id }) => id),
    ["unchanged"],
  );
});

test("submodule changes count whatever the diff settings say", (t) => {
  const { root, git, write } = repository(t);
  git("init", "-b", "main");
  write("file.txt", TEN);
  git("add", ".");
  git("commit", "-m", "Base");
  /** @param {string} name @param {string} digit */
  const link = (name, digit) =>
    git(
      "update-index",
      "--add",
      "--cacheinfo",
      `160000,${digit.repeat(40)},${name}`,
    );
  link("moved", "1");
  git("commit", "-m", "Submodule");
  git("branch", "base");
  link("moved", "2");
  link("added", "3");
  git("commit", "-m", "Change");
  git("config", "diff.ignoreSubmodules", "all");
  git("config", "diff.submodule", "log");
  const { passed } = sortFindings(
    [finding("moved", "moved:1"), finding("added", "added")],
    scopeChanges(root, "base"),
    root,
  );
  assert.deepEqual(
    passed.map(({ id }) => id),
    ["moved", "added"],
  );
});

test("changed text that looks like a diff header is not read as one", () => {
  const files = changedLines(
    [
      "diff --git a/a.txt b/a.txt",
      "--- a/a.txt",
      "+++ b/a.txt",
      "@@ -1 +1,2 @@",
      "--- a/fake.txt",
      "+++ b/fake.txt",
      "+@@ -1 +50,9 @@",
      "\\ No newline at end of file",
      "@@ -7,2 +8,0 @@",
      "-gone",
      "-gone",
      'diff --git "a/tab\\there.txt" "b/tab\\there.txt"',
      "new file mode 100644",
      "--- /dev/null",
      '+++ "b/tab\\there.txt"',
      "@@ -0,0 +1 @@",
      "+text",
      "",
    ].join("\n"),
  );
  assert.deepEqual(
    [...files],
    [
      ["a.txt", { all: false, ranges: [[1, 2]] }],
      ["tab\there.txt", { all: false, ranges: [[1, 1]] }],
    ],
  );
});

const SORTING = {
  passed: [{ ...finding("P", "a.txt:1"), why: "changed line" }],
  judge: [{ ...finding("J", "b.txt:1"), why: "unchanged line" }],
};
const FILTERED = {
  verdict: "filter",
  category: "out-of-scope",
  reason: "Nothing in the change calls it",
  evidence: "b.txt:1 is identical at the merge base",
};

test("a finding leaves only with a category, a reason, and evidence", () => {
  const { kept, filtered } = applyJudgements(SORTING, {
    relevance: { J: FILTERED },
    slop: { P: "none" },
  });
  assert.deepEqual(
    [kept, filtered].map((list) => list.map(({ id }) => id)),
    [["P"], ["J"]],
  );
  for (const field of ["category", "reason", "evidence"])
    assert.throws(
      () =>
        applyJudgements(SORTING, {
          relevance: { J: { ...FILTERED, [field]: " " } },
          slop: { P: "none" },
        }),
      /keep it when unsure/,
    );
  assert.throws(
    () =>
      applyJudgements(SORTING, {
        relevance: { J: { verdict: "unsure" } },
        slop: { P: "none" },
      }),
    /keep or filter/,
  );
});

test("a passed finding cannot be filtered and no judgement may be missing", () => {
  assert.throws(
    () =>
      applyJudgements(SORTING, {
        relevance: { J: { verdict: "keep" }, P: FILTERED },
        slop: { P: "none", J: "none" },
      }),
    /Unexpected relevance judgement: P/,
  );
  assert.throws(
    () => applyJudgements(SORTING, { relevance: {}, slop: { P: "none" } }),
    /Missing relevance judgement: J/,
  );
  assert.throws(
    () =>
      applyJudgements(SORTING, {
        relevance: { J: { verdict: "keep" } },
        slop: { P: "none" },
      }),
    /Missing slop judgement: J/,
  );
});

test("an unchanged caller can expose a regression while an old defect on a touched line passes", () => {
  const files = changedLines(
    [
      "--- a/cart.js",
      "+++ b/cart.js",
      "@@ -1,2 +1,2 @@",
      "-const restore = saved => saved.qty;",
      "-const price = cents => cents | 0;",
      "+const restore = saved => 1;",
      "+const price = cents => (cents | 0);",
    ].join("\n"),
  );
  const caller = {
    ...finding("C01A", "cart.js:3"),
    summary: "display(restore(saved)) shows one mug after saving three",
    suggestion: "Add a quantity adapter just for this display",
  };
  const overflow = {
    ...finding("C01C", "cart.js:2"),
    summary: "Prices at 2^31 cents still wrap to a negative value",
    marker: "NOTICED BUT NOT TOUCHING",
  };
  const sorting = sortFindings([caller, overflow], files, "/");
  assert.deepEqual(sorting, {
    passed: [{ ...overflow, why: "changed line" }],
    judge: [{ ...caller, why: "unchanged line" }],
  });

  const reason = "cart.js:1 now discards saved.qty before display reads it";
  for (const warning of [undefined, "A single-use adapter adds indirection"]) {
    const { kept, filtered } = applyJudgements(sorting, {
      relevance: { C01A: { verdict: "keep", reason } },
      slop: { C01A: warning ?? "none", C01C: "none" },
    });
    assert.deepEqual(filtered, []);
    assert.deepEqual(
      kept.map(({ id, why, slop }) => [id, why, slop]),
      [
        ["C01C", "changed line", undefined],
        ["C01A", reason, warning],
      ],
    );
  }
});

test("a slop warning annotates a finding and never removes it", () => {
  const { kept, counts } = applyJudgements(SORTING, {
    relevance: { J: { verdict: "keep", reason: "The change calls it" } },
    slop: { P: "Over-engineering: one caller", J: "none" },
  });
  assert.deepEqual(
    kept.map(({ id, slop, why }) => [id, slop, why]),
    [
      ["P", "Over-engineering: one caller", "changed line"],
      ["J", undefined, "The change calls it"],
    ],
  );
  assert.deepEqual(counts, {
    passed: 1,
    judged: 1,
    filtered: 0,
    slopWarnings: 1,
  });
});

test("every filtered finding needs its own report line with its exact location", () => {
  /** @param {string} id @param {string | string[]} location */
  const removed = (id, location) => ({
    ...finding(id, location),
    why: "old",
    category: "pre-existing",
    evidence: "base line",
  });
  /** @param {string[]} entries */
  const report = (...entries) =>
    `## Filtered (Pre-existing/Out-of-scope)\n\n${entries
      .map((entry) => `- NOTICED BUT NOT TOUCHING: ${entry}\n`)
      .join("")}\n## Strengths\n`;
  const near = {
    filtered: [removed("A", "src/a.js:4"), removed("B", "src/a.js:40")],
  };
  assert.throws(
    () => requireFilteredListed(report("src/a.js:40: older [B]"), near),
    /filtered finding at src\/a\.js:4 \(A\)/,
  );
  // Another entry's evidence does not list the finding.
  assert.throws(
    () =>
      requireFilteredListed(
        report("src/a.js:40: older - unchanged; see src/a.js:4: same [A]"),
        near,
      ),
    /\(A\)/,
  );
  requireFilteredListed(
    report("`src/a.js:40`: older `[B]`", "src/a.js:4: older [A]"),
    near,
  );
  const same = {
    filtered: [removed("A", "src/a.js:4"), removed("B", "src/a.js:4")],
  };
  // Repeating one finding does not stand in for the other.
  assert.throws(
    () =>
      requireFilteredListed(
        report("src/a.js:4: first [A]", "src/a.js:4: first [A]"),
        same,
      ),
    /\(A\) once/,
  );
  assert.throws(
    () => requireFilteredListed(report("src/a.js:4: first [A]"), same),
    /\(B\) once/,
  );
  requireFilteredListed(
    report("src/a.js:4: first [A]", "src/a.js:4: second [B]"),
    same,
  );
  requireFilteredListed(report("src/a.js:4, src/b.js:2: older [A]"), {
    filtered: [removed("A", ["src/a.js:4", "src/b.js:2"])],
  });
});

test("malformed findings are rejected by name", () => {
  const files = new Map();
  assert.throws(() => sortFindings({}, files, "/"), /use \[\]/);
  assert.throws(
    () => sortFindings([{ id: "A", location: "a.txt:1" }], files, "/"),
    /Finding 0 needs/,
  );
  assert.throws(
    () =>
      sortFindings(
        [finding("A", "a.txt:1"), finding("A", "b.txt:1")],
        files,
        "/",
      ),
    /Duplicate finding: A/,
  );
  assert.throws(
    () => sortFindings([finding("A", [])], files, "/"),
    /Finding 0 needs/,
  );
});
