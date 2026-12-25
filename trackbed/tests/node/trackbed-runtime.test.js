"use strict";

const assert = require("node:assert/strict");
const { spawnSync } = require("node:child_process");
const fs = require("node:fs/promises");
const os = require("node:os");
const path = require("node:path");
const test = require("node:test");

const {
  openCodexRollout,
  readSkillFolderResolver,
  stripConductorInstructions,
  trackbedSetting,
  trackbedStatePath,
} = require("../../scripts/lib/trackbed-runtime.js");

const SCRIPT = path.resolve(__dirname, "../../scripts/skill-usage.js");
const MIB = 1024 * 1024;
const CONDUCTOR_BLOCK =
  "<system_instruction>\nRun /kramme:conductor:hidden first\n</system_instruction>\n";

/**
 * Builds a child environment free of host markers inherited from the shell
 * that runs the tests, then applies the case's own values.
 * @param {NodeJS.ProcessEnv} [overrides]
 * @returns {NodeJS.ProcessEnv}
 */
function hostEnv(overrides = {}) {
  const env = { ...process.env };
  delete env.CLAUDECODE;
  delete env.TRACKBED_AGENT_PLATFORM;
  delete env.TRACKBED_SKILL_USAGE_FILE;
  return { ...env, ...overrides };
}

/** @param {string[]} args */
function runUsage(args) {
  return spawnSync(process.execPath, [SCRIPT, ...args], {
    encoding: "utf8",
    env: hostEnv(),
    maxBuffer: 5 * MIB,
  });
}

/** @param {import("node:test").TestContext} t */
async function tempDir(t) {
  const root = await fs.mkdtemp(path.join(os.tmpdir(), "trackbed-runtime-"));
  t.after(() => fs.rm(root, { recursive: true, force: true }));
  return root;
}

/** @param {string} file @param {unknown[]} lines */
async function writeJsonLines(file, lines) {
  const text = lines
    .map((line) => (typeof line === "string" ? line : JSON.stringify(line)))
    .join("\n");
  await fs.writeFile(file, `${text}\n`);
}

/** @param {string} id @param {Record<string, unknown>} [payload] */
function sessionMeta(id, payload = {}) {
  return {
    timestamp: "2026-10-10T09:00:00.000Z",
    type: "session_meta",
    payload: {
      id,
      session_id: id,
      timestamp: "2026-10-10T09:00:00.000Z",
      cwd: "/repo",
      originator: "codex_vscode",
      cli_version: "0.162.1",
      source: "vscode",
      ...payload,
    },
  };
}

/** @param {string} role @param {string} timestamp @param {...string} texts */
function message(role, timestamp, ...texts) {
  return {
    timestamp,
    type: "response_item",
    payload: {
      type: "message",
      role,
      content: texts.map((text) => ({
        type: role === "assistant" ? "output_text" : "input_text",
        text,
      })),
    },
  };
}

/** @param {string} timestamp @param {...string} texts */
function userMessage(timestamp, ...texts) {
  return message("user", timestamp, ...texts);
}

const SUBAGENT_SOURCE = {
  subagent: { thread_spawn: { parent_thread_id: "thread-top", depth: 1 } },
};

/** @param {string} root */
async function writeCodexSessions(root) {
  const day = path.join(root, "2026", "10", "10");
  await fs.mkdir(day, { recursive: true });
  const topFile = path.join(
    day,
    "rollout-2026-10-10T09-00-00-thread-top.jsonl",
  );
  await writeJsonLines(topFile, [
    sessionMeta("thread-top"),
    userMessage(
      "2026-10-10T09:00:01.000Z",
      "# AGENTS.md instructions for /repo\n\nUse /trackbed:skill:create to add skills.",
    ),
    userMessage(
      "2026-10-10T09:00:01.000Z",
      "<environment_context>\n  <cwd>/repo</cwd> /kramme:env:probe\n</environment_context>",
    ),
    {
      timestamp: "2026-10-10T09:59:00.000Z",
      type: "turn_context",
      payload: { cwd: "/repo" },
    },
    userMessage(
      "2026-10-10T10:00:00.000Z",
      CONDUCTOR_BLOCK,
      "$trackbed:pr:create please",
    ),
    message("developer", "2026-10-10T10:00:00.000Z", "Try $kramme:other:dev"),
    message("assistant", "2026-10-10T10:00:01.000Z", "Ran $kramme:other:reply"),
    {
      timestamp: "2026-10-10T10:00:02.000Z",
      type: "event_msg",
      payload: {
        type: "item_completed",
        item: {
          type: "UserMessage",
          content: [{ type: "text", text: "$trackbed:pr:create please" }],
        },
      },
    },
    {
      timestamp: "2026-10-10T10:30:00.000Z",
      type: "compacted",
      payload: {
        message: "",
        replacement_history: [
          {
            type: "message",
            role: "user",
            content: [
              { type: "input_text", text: "$trackbed:pr:create please" },
            ],
          },
        ],
      },
    },
    "{malformed",
    userMessage(
      "2026-10-12T08:00:00.000Z",
      "/trackbed:qa first, then $trackbed:qa again",
    ),
  ]);

  const execFile = path.join(
    day,
    "rollout-2026-10-10T11-00-00-thread-exec.jsonl",
  );
  await writeJsonLines(execFile, [
    sessionMeta("thread-exec", { thread_source: "user", source: "exec" }),
    userMessage(
      "2026-10-15T12:00:00.000Z",
      "$trackbed:pr:create then $trackbed:pr-rebase",
    ),
  ]);

  const subagentFile = path.join(day, "rollout-2026-10-10T10-05-00-sub.jsonl");
  await writeJsonLines(subagentFile, [
    sessionMeta("thread-sub", {
      thread_source: "subagent",
      parent_thread_id: "thread-top",
      source: SUBAGENT_SOURCE,
    }),
    userMessage("2026-10-10T10:05:00.000Z", "$trackbed:pr:create please"),
    "{malformed subagent line",
    "{another malformed subagent line",
  ]);

  // Forked subagents replay the parent's history after a second, top-level
  // looking `session_meta`; only the first record classifies the file.
  const forkedFile = path.join(day, "rollout-2026-10-10T10-06-00-fork.jsonl");
  await writeJsonLines(forkedFile, [
    sessionMeta("thread-fork", { source: SUBAGENT_SOURCE }),
    sessionMeta("thread-top"),
    userMessage("2026-10-10T10:00:00.000Z", "$trackbed:pr:create please"),
  ]);

  return { topFile };
}

test("resolves exact skill folders and unique aliases", async (t) => {
  const root = await tempDir(t);
  for (const name of [
    "pr:create",
    "qa",
    "some-domain:action",
    "some:domain-action",
  ]) {
    await fs.mkdir(path.join(root, name));
  }
  await fs.writeFile(path.join(root, "not-a-folder"), "");

  const resolveSkillFolder = readSkillFolderResolver(root);
  for (const [typed, name] of [
    ["pr:create", "pr:create"],
    ["pr-create", "pr:create"],
    ["qa", "qa"],
  ]) {
    assert.deepEqual(resolveSkillFolder(typed), {
      dir: path.join(root, name),
      name,
    });
  }
  assert.equal(resolveSkillFolder("some-domain-action"), null);
  assert.equal(resolveSkillFolder("not-a-folder"), null);
  assert.equal(resolveSkillFolder("missing"), null);
  await fs.mkdir(path.join(root, "pr-create"));
  assert.equal(readSkillFolderResolver(root)("pr-create")?.name, "pr-create");
});

const PATH_HELPERS = path.resolve(
  __dirname,
  "../../scripts/lib/trackbed-paths.sh",
);

/** @param {string} script @param {NodeJS.ProcessEnv} env */
function runPathHelper(script, env) {
  return spawnSync(
    "bash",
    ["-c", `source "$1"; ${script}`, "_", PATH_HELPERS],
    {
      encoding: "utf8",
      env: { PATH: process.env.PATH, ...env },
    },
  );
}

test("JavaScript and Bash use the same setting precedence", async () => {
  const cases = JSON.parse(
    await fs.readFile(
      path.resolve(__dirname, "../fixtures/trackbed-setting-cases.json"),
      "utf8",
    ),
  );
  for (const { label, current, legacy, expected } of cases) {
    const env = {
      TRACKBED_TEST_SETTING: current,
      KRAMME_TEST_SETTING: legacy,
    };
    assert.equal(
      trackbedSetting(env, "TRACKBED_TEST_SETTING", "default"),
      expected,
      label,
    );
    const shell = runPathHelper(
      "trackbed_setting TRACKBED_TEST_SETTING default",
      env,
    );
    assert.equal(shell.status, 0, shell.stderr);
    assert.equal(shell.stdout, `${expected}\n`, label);
    const assigned = runPathHelper(
      'trackbed_setting TRACKBED_TEST_SETTING default result && printf "%s" "$result"',
      env,
    );
    assert.equal(assigned.status, 0, assigned.stderr);
    assert.equal(assigned.stdout, expected, label);
  }
});

test("JavaScript and Bash resolve the same state paths", async (t) => {
  const root = await tempDir(t);
  const file = "skill-usage.jsonl";
  const shellPath =
    "resolve_trackbed_path TRACKBED_SKILL_USAGE_FILE XDG_STATE_HOME .local/state skill-usage.jsonl";
  const missing = runPathHelper(shellPath, {});
  assert.equal(missing.status, 1, missing.stderr);
  assert.equal(missing.stdout, "");
  assert.equal(trackbedStatePath(file, {}), null);

  const env = { XDG_STATE_HOME: root, HOME: path.join(root, "home") };
  const current = path.join(root, "trackbed", file);
  const previous = path.join(root, "kramme-cc-workflow", file);
  const checkPath = (/** @type {string} */ expected) => {
    const shell = runPathHelper(shellPath, env);
    assert.equal(shell.status, 0, shell.stderr);
    assert.equal(shell.stdout, `${expected}\n`);
    assert.equal(trackbedStatePath(file, env), expected);
  };
  checkPath(current);
  await fs.mkdir(path.dirname(previous));
  await fs.writeFile(previous, "");
  checkPath(current);
  env.XDG_STATE_HOME = "";
  checkPath(path.join(env.HOME, ".local", "state", "trackbed", file));
});

test("stripConductorInstructions keeps only text after the last block", () => {
  assert.equal(stripConductorInstructions("$trackbed:qa"), "$trackbed:qa");
  assert.equal(
    stripConductorInstructions(`${CONDUCTOR_BLOCK}$trackbed:qa`),
    "\n$trackbed:qa",
  );
  assert.equal(
    stripConductorInstructions(
      "<system_instruction>a</system_instruction> b </system_instruction>tail",
    ),
    "tail",
  );
});

test("openCodexRollout classifies threads by their first session_meta", () => {
  assert.equal(openCodexRollout(null), null);
  assert.equal(openCodexRollout({ type: "user", message: {} }), null);
  assert.equal(openCodexRollout({ type: "session_meta", payload: [] }), null);

  const topLevel = openCodexRollout(sessionMeta("thread-top"));
  assert.ok(topLevel);
  assert.equal(topLevel.skipFile, false);
  assert.equal(topLevel.sessionId, "thread-top");

  const exec = openCodexRollout(
    sessionMeta("", {
      session_id: "thread-exec",
      thread_source: "user",
      source: "exec",
    }),
  );
  assert.ok(exec);
  assert.equal(exec.skipFile, false);
  assert.equal(exec.sessionId, "thread-exec");

  const subagent = openCodexRollout(
    sessionMeta("thread-sub", { thread_source: "subagent", source: "vscode" }),
  );
  assert.equal(subagent?.skipFile, true);
  const forked = openCodexRollout(
    sessionMeta("thread-fork", { source: SUBAGENT_SOURCE }),
  );
  assert.equal(forked?.skipFile, true);
});

test("Codex rollout prompts include only the user's own message text", () => {
  const rollout = openCodexRollout(sessionMeta("thread-top"));
  assert.ok(rollout);
  assert.deepEqual(
    rollout.prompts(
      userMessage("2026-10-10T10:00:00.000Z", CONDUCTOR_BLOCK, "$trackbed:qa"),
    ),
    [{ text: "\n\n$trackbed:qa", recordedAt: "2026-10-10T10:00:00.000Z" }],
  );
  assert.deepEqual(
    rollout.prompts(userMessage("t", "  # AGENTS.md instructions for /repo")),
    [],
  );
  assert.deepEqual(
    rollout.prompts(userMessage("t", "<environment_context>")),
    [],
  );
  assert.deepEqual(
    rollout.prompts(message("developer", "t", "$trackbed:qa")),
    [],
  );
  assert.deepEqual(
    rollout.prompts({
      type: "response_item",
      payload: { type: "message", role: "user" },
    }),
    [],
  );
  assert.deepEqual(
    rollout.prompts({
      type: "response_item",
      payload: {
        type: "message",
        role: "user",
        content: [
          { type: "input_image" },
          { type: "input_text", text: "$trackbed:qa" },
        ],
      },
    }),
    [{ text: "$trackbed:qa", recordedAt: "" }],
  );
});

test("scan counts explicit invocations in top-level Codex threads only", async (t) => {
  const root = await tempDir(t);
  const { topFile } = await writeCodexSessions(root);

  const result = runUsage(["scan", root, "--json"]);

  assert.equal(result.status, 0, result.stderr);
  assert.deepEqual(JSON.parse(result.stdout), {
    summary: [
      {
        skill: "trackbed:pr:create",
        total: 2,
        explicit: 2,
        tool: 0,
        firstUsedAt: "2026-10-10T10:00:00.000Z",
        lastUsedAt: "2026-10-15T12:00:00.000Z",
        sessions: 2,
      },
      {
        skill: "trackbed:pr:rebase",
        total: 1,
        explicit: 1,
        tool: 0,
        firstUsedAt: "2026-10-15T12:00:00.000Z",
        lastUsedAt: "2026-10-15T12:00:00.000Z",
        sessions: 1,
      },
      {
        skill: "trackbed:qa",
        total: 1,
        explicit: 1,
        tool: 0,
        firstUsedAt: "2026-10-12T08:00:00.000Z",
        lastUsedAt: "2026-10-12T08:00:00.000Z",
        sessions: 1,
      },
    ],
    diagnostics: { skippedLines: 1, readFailures: 0 },
  });
  assert.equal(
    result.stderr,
    `skill-usage: skipped 1 malformed JSONL line file=${topFile}\n`,
  );

  const strict = runUsage(["scan", root, "--json", "--strict"]);
  assert.equal(strict.status, 1);
});

test("scan filters Codex invocations by message timestamp", async (t) => {
  const root = await tempDir(t);
  await writeCodexSessions(root);

  const result = runUsage(["scan", root, "--since", "2026-10-11", "--json"]);

  assert.equal(result.status, 0, result.stderr);
  const { summary } = JSON.parse(result.stdout);
  assert.deepEqual(
    summary.map((/** @type {{ skill: string, total: number }} */ row) => [
      row.skill,
      row.total,
    ]),
    [
      ["trackbed:pr:create", 1],
      ["trackbed:pr:rebase", 1],
      ["trackbed:qa", 1],
    ],
  );
});

test("scan reports overlong Codex lines and keeps counting", async (t) => {
  const root = await tempDir(t);
  const file = path.join(root, "rollout-2026-10-10T09-00-00-big.jsonl");
  await writeJsonLines(file, [
    sessionMeta("thread-big"),
    JSON.stringify({
      type: "event_msg",
      payload: { output: "x".repeat(MIB + 1) },
    }),
    userMessage("2026-10-10T10:00:00.000Z", "$trackbed:qa"),
  ]);

  const result = runUsage(["scan", file, "--json"]);

  assert.equal(result.status, 0, result.stderr);
  const parsed = JSON.parse(result.stdout);
  assert.equal(parsed.summary[0].skill, "trackbed:qa");
  assert.deepEqual(parsed.diagnostics, { skippedLines: 1, readFailures: 0 });
  assert.equal(
    result.stderr,
    `skill-usage: skipped 1 overlong JSONL line file=${file}\n`,
  );
});

test("report filters usage records by platform", async (t) => {
  const root = await tempDir(t);
  const usageFile = path.join(root, "usage.jsonl");
  await writeJsonLines(
    usageFile,
    [
      ["trackbed:pr:create", "codex"],
      ["trackbed:qa", "claude-code"],
      ["trackbed:verify:run", ""],
    ].map(([skill, platform], index) => ({
      schemaVersion: 1,
      recordedAt: `2026-10-1${index}T10:00:00.000Z`,
      sessionId: `session-${index}`,
      platform,
      skill,
      kind: "explicit",
    })),
  );

  /** @param {string[]} args */
  const skills = (...args) => {
    const result = runUsage(["report", "--file", usageFile, "--json", ...args]);
    assert.equal(result.status, 0, result.stderr);
    return JSON.parse(result.stdout).map(
      (/** @type {{ skill: string }} */ row) => row.skill,
    );
  };

  assert.deepEqual(skills("--platform", "codex"), ["trackbed:pr:create"]);
  assert.deepEqual(skills("--platform=claude-code"), ["trackbed:qa"]);
  assert.deepEqual(skills("--platform", "unknown"), ["trackbed:verify:run"]);
  assert.deepEqual(skills("--platform", "all"), [
    "trackbed:pr:create",
    "trackbed:qa",
    "trackbed:verify:run",
  ]);
  assert.deepEqual(skills(), skills("--platform", "all"));

  const table = runUsage([
    "report",
    "--file",
    usageFile,
    "--platform",
    "codex",
  ]);
  assert.equal(table.status, 0, table.stderr);
  assert.match(table.stdout.split("\n")[0], / platform=codex$/);
  const unfiltered = runUsage(["report", "--file", usageFile]);
  assert.doesNotMatch(unfiltered.stdout, /platform=/);
});
