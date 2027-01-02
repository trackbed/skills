"use strict";
const { test } = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const {
  fixture,
  saveOutput,
  status,
} = require("./review-execution-fixture.js");

test("direct finish binds both success and failure to the running reviewer", (t) => {
  const f = fixture(t, ["code"]);
  const job = "code-reviewer";
  f.ok("start", "--job", job, "--agent-id", "old");
  f.resume();
  f.ok("requeue", "--job", job, "--reason", "restart");
  f.ok("start", "--job", job, "--agent-id", "replacement");
  const args = [
    "--job",
    job,
    "--output",
    saveOutput(f, "result", "Zero findings"),
  ];
  const before = f.ledger();
  for (const outcome of ["succeeded", "failed"]) {
    for (const flags of [[], ["--agent-id", "old"], ["--agent-id", "other"]]) {
      assert.match(
        f.command("finish", ...args, "--status", outcome, ...flags).stderr,
        /running invocation/,
      );
      assert.deepEqual(f.ledger(), before);
      assert.equal(f.outputFor(job), undefined);
    }
  }
  f.ok("finish", ...args, "--status", "succeeded", "--agent-id", "replacement");
  assert.equal(f.outputFor(job), "Zero findings");
});

test("resume validates age, inputs, failed state and saved bytes before changing the ledger", (t) => {
  const f = fixture(t, ["code"]);
  f.finish("code-reviewer");
  const plan = JSON.parse(fs.readFileSync(f.planFile, "utf8"));
  const before = f.ledger();
  const attempt = () =>
    f.command("resume", "--base", "base", "--plan", f.planFile);
  for (const changes of [
    { resume: { ...plan.resume, requirements: "changed" } },
    { resume: {} },
    { aspects: ["all"] },
    { depth: "full" },
    { noCleanup: true },
    { emphasizedDimensions: ["code"] },
  ]) {
    fs.writeFileSync(f.planFile, JSON.stringify({ ...plan, ...changes }));
    assert.match(attempt().stderr, /resume inputs/i);
    assert.deepEqual(f.ledger(), before);
  }
  fs.writeFileSync(f.planFile, JSON.stringify(plan));
  f.database(
    "UPDATE run SET ledger = ?",
    JSON.stringify({
      ...before,
      created: new Date(Date.now() - 86400000).toISOString(),
    }),
  );
  assert.match(attempt().stderr, /24 hours/);
  f.database("UPDATE run SET ledger = ?", JSON.stringify(before));
  f.database("DELETE FROM outputs");
  assert.match(attempt().stderr, /Missing or changed output/);
  assert.deepEqual(f.ledger(), before);
  const failed = fixture(t, ["code"]);
  failed.finish("code-reviewer", "failed");
  assert.match(
    failed.command("resume", "--base", "base", "--plan", failed.planFile)
      .stderr,
    /Failed job/,
  );
});

test("repeated interruptions count only this invocation and refuse the interrupted result before requeue", (t) => {
  const f = fixture(t, ["code", "errors"]);
  f.finish("code-reviewer");
  const job = "silent-failure-hunter";
  const requeue = ["--job", job, "--reason", "interruption"];
  for (const id of ["a", "b"]) {
    f.ok("start", "--job", job, "--agent-id", id);
    assert.match(f.command("requeue", ...requeue).stderr, /resume/);
    f.resume();
    assert.match(
      f.command(
        "finish",
        "--job",
        job,
        "--status",
        "succeeded",
        "--agent-id",
        id,
        "--output",
        saveOutput(f, "late", "zero"),
      ).stderr,
      /interrupted job/,
    );
    f.ok("requeue", ...requeue);
  }
  for (const [id, job] of Object.entries(f.ledger().jobs))
    if (job.status === "pending") f.finish(id);
  const proof = status(f).receipt;
  assert.equal(proof.launched, 1);
  assert.equal(proof.reused, 1);
  assert.equal(proof.required, 2);
  assert.match(
    proof.lines[1],
    /code,errors .*1 launched, 1 reused .*2\/2 results, 5\/5 stages/,
  );
  f.ok("seal", "--report", f.draft());
  assert.deepEqual(
    JSON.parse(
      f.ok(
        "check",
        "--report",
        f.report,
        "--aspects",
        "code,errors",
        "--launched",
        "1",
        "--reused",
        "1",
      ).stdout,
    ).receipt,
    proof,
  );
});

test("all-reused seal requires truthful visible proof, including zero launches", (t) => {
  const f = fixture(t, ["code"]);
  f.complete();
  f.resume();
  const proof = status(f).receipt;
  assert.equal(proof.launched, 0);
  assert.equal(proof.reused, 1);
  const report = fs.readFileSync(f.draft(), "utf8");
  for (const draft of [
    report.replace(proof.lines[0], ""),
    report.replace(proof.lines[1], "<!--\n" + proof.lines[1] + "\n-->"),
    report.replace("0 launched", "1 launched"),
    report.replace(proof.lines[2], ""),
    report.replace(proof.lines[2], proof.lines[2] + "\n" + proof.lines[2]),
    report.replace("1 of 1", "0 of 1"),
  ]) {
    fs.writeFileSync(f.report, draft);
    assert.match(
      f.command("seal", "--report", f.report).stderr,
      /Coverage Status/,
    );
  }
  fs.writeFileSync(f.report, report);
  f.ok("seal", "--report", f.report);
  const args = ["--report", f.report, "--aspects", "code"];
  for (const flags of [
    ["--launched", "0"],
    ["--launched", "1", "--reused", "1"],
    ["--launched", "0", "--reused", "0"],
  ])
    assert.match(f.command("check", ...args, ...flags).stderr, /summary/);
  f.ok("check", ...args, "--launched", "0", "--reused", "1");
  assert.match(
    f.command("resume", "--base", "base", "--plan", f.planFile).stderr,
    /Sealed/,
  );
});

test("multiple kept IDs can merge or receive an explicit disposition", (t) => {
  const f = fixture(t, ["code"]);
  f.finish("code-reviewer");
  f.finish("integrity");
  f.filter(
    ["A", "B", "C"].map((id) => ({
      id,
      location: "source.txt:1",
      reviewer: "code-reviewer",
      summary: "Finding " + id,
    })),
    { relevance: {}, slop: { A: "none", B: "none", C: "none" } },
  );
  for (const id of ["previous-context", "aggregation", "final-check"])
    f.finish(id);
  const draft = fs
    .readFileSync(f.draft(), "utf8")
    .replace(
      "## Important Issues",
      "## Important Issues\n- Combined issue\n  - Finding ID: CR-008",
    )
    .replace(
      "## Relevance Filter",
      "## Relevance Filter\n- Filter disposition: A -> CR-008\n- Filter disposition: B -> CR-008\n- Filter disposition: C -> policy: excluded by REVIEW.md",
    );
  for (const change of [
    draft
      .replace("Combined issue", "Example `")
      .replace("Finding ID: CR-008", "Finding ID: CR-008\n  `"),
    draft.replace("B ->", "A ->"),
    draft.replace("B ->", "X ->"),
    draft.replace("policy: excluded by REVIEW.md", "settled:"),
    draft.replace("  - Finding ID: CR-008", "~~~\n  - Finding ID: CR-008\n~~~"),
    draft.replace("- Combined issue\n  ", ""),
    draft.replace("- Combined issue\n", ""),
    draft.replace("- Combined issue\n  ", "(0 found)\n\n    "),
    draft.replace("  - Finding ID:", "    - Finding ID:"),
    draft.replace("- Combined issue", "<!--\n- Combined issue\n-->"),
    draft.replace(
      "- Combined issue",
      "- Combined issue\n  - Finding ID: CR-009",
    ),
  ]) {
    fs.writeFileSync(f.report, change);
    assert.notEqual(f.command("seal", "--report", f.report).status, 0);
  }
  fs.writeFileSync(
    f.report,
    draft.replace(
      "Combined issue",
      "Parser <!-- note --> treats `<!--` as a comment <!-- internal -->",
    ),
  );
  f.ok("seal", "--report", f.report);
  f.ok("check", "--report", f.report, "--launched", "1");
});

test("only matched inline code spans protect comment markers", (t) => {
  const f = fixture(t, ["code"]);
  f.complete();
  const draft = fs.readFileSync(f.draft(), "utf8");
  const proof = status(f).receipt.lines[1];
  for (const opener of [
    "`unmatched <!--",
    "- Example `\\` <!--",
    "\\` <!-- `",
    "`<!--` <!--",
    "`` ` <!-- ` `` <!--",
  ]) {
    fs.writeFileSync(
      f.report,
      draft.replace(proof, opener + "\n" + proof + "\n-->"),
    );
    assert.match(
      f.command("seal", "--report", f.report).stderr,
      /Review coverage/,
    );
  }
  for (const ticks of ["`", "``"]) {
    fs.writeFileSync(
      f.report,
      draft.replace(proof, ticks + "\n" + proof + "\n" + ticks),
    );
    assert.match(
      f.command("seal", "--report", f.report).stderr,
      /Review coverage/,
    );
  }
  fs.writeFileSync(
    f.report,
    draft.replace(
      "## Strengths",
      "## Strengths\n- Handles `` ` <!-- ` `` and `<!--`",
    ),
  );
  f.ok("seal", "--report", f.report);
  f.ok("check", "--report", f.report);
});

test("a Cloud receipt carries its narrower scope through an all-reused check", (t) => {
  const reports = require("../../skills/pr:code-review/scripts/review-receipt.js");
  const f = fixture(
    t,
    ["security"],
    ["security"],
    { noCleanup: true },
    { ...process.env, CONDUCTOR_IS_LOCAL: "0" },
  );
  const plan = JSON.parse(fs.readFileSync(f.planFile, "utf8"));
  assert.deepEqual(
    reports.statusSummary(plan, f.ledger(), true).receipt.lines,
    [],
  );
  assert.deepEqual(reports.resumeInputs(plan).resume, plan.resume);
  f.complete();
  const original = fs.readFileSync(f.draft(), "utf8");
  f.resume();
  const ledger = f.ledger();
  const transaction = {
    ledger,
    plan,
    requestedDirectory: f.run,
    root: f.root,
    outputs: {},
    options: {},
  };
  const filter = JSON.parse(f.outputFor("filter"));
  const report = fs.readFileSync(f.draft(), "utf8");
  assert.throws(
    () => reports.checkReport(original, transaction, filter),
    /Review coverage/,
  );
  reports.checkReport(report, transaction, filter);
  const proof = JSON.parse(reports.complete(transaction)).receipt;
  assert.match(
    proof.lines[1],
    /security --no-cleanup .*requirements only .*no security assessment.*0 launched, 1 reused/,
  );
  assert.match(
    proof.lines[2],
    /^Security aspect: documented requirements only/,
  );
  assert.throws(
    () => reports.checkConsumer(plan, ledger, { aspects: "all" }),
    /aspect scope/,
  );
  assert.throws(
    () => reports.checkConsumer(plan, ledger, { launched: "1" }),
    /summary/,
  );
  reports.checkConsumer(plan, ledger, {
    aspects: "security",
    launched: "0",
    reused: "1",
  });
  f.ok("seal", "--report", f.report);
  const checked = JSON.parse(
    f.ok(
      "check",
      "--report",
      f.report,
      "--aspects",
      "security",
      "--launched",
      "0",
      "--reused",
      "1",
    ).stdout,
  );
  assert.deepEqual(checked.receipt, proof);
  assert.equal(checked.noCleanup, true);
  assert.equal(checked.base, "base");
});
