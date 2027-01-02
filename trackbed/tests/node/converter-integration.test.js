"use strict";

const assert = require("node:assert/strict");
const { spawnSync } = require("node:child_process");
const { access, constants, lstat, stat } = require("node:fs/promises");
const path = require("path");
const test = require("node:test");

const {
  buildCodexMarketplace,
} = require("../../scripts/convert-plugin/codex-plugin-builder");
const {
  CODEX_PHRASE_REPAIRS,
  CODEX_TOOL_NAME_SUBSTITUTIONS,
  convertClaudeToCodex,
  transformContentForCodex,
} = require("../../scripts/convert-plugin/codex-transformer");
const { loadClaudePlugin } = require("../../scripts/convert-plugin/loader");
const runtimeManifest = require("../../scripts/convert-plugin/codex-runtime.json");

const {
  createFixturePlugin,
  listRelativeFiles,
  parseGeneratedSkill,
  pathExists,
  readMarkdownTree,
  readText,
  withTempDir,
  writeFile,
  writeSourceSkill,
} = require("./converter-test-helpers");

test("converted skill roots contain no executable Claude controls and honor instruction files", async () => {
  await withTempDir(async (root) => {
    const outputRoot = path.join(root, "marketplace");
    const sourceDir = path.join(root, "plugin", "skills", "fixture-skill");
    const canonicalResource = [
      "Message teammates using SendMessage.",
      "Use the Read tool, Edit/MultiEdit, and Question tool.",
      "Invoke via Skill tool with subagent_type=Explore.",
      "",
    ].join("\n");
    await writeSourceSkill(sourceDir, {
      "SKILL.md": "Canonical skill source.\n",
      "references/team-mode.md": canonicalResource,
    });

    const plugin = {
      agents: [
        {
          body: [
            "Read AGENTS.md first. Follow CLAUDE.md conventions.",
            "Read repo-root `AGENTS.md` and `CLAUDE.md` when present.",
            "Treat an explicit CLAUDE.md violation as a high-confidence finding.",
            "Project rules are typically in CLAUDE.md or equivalent.",
            "Flag each specific CLAUDE.md rule that the change violates.",
            "Monitor TaskList for completed tasks.",
            "Coordinate using SendMessage.",
          ].join("\n"),
          description:
            "Review against CLAUDE.md conventions using the Task tool.",
          name: "Fixture Reviewer",
          sourcePath: "/plugin/agents/fixture-reviewer.md",
        },
      ],
      commands: [
        {
          body: "Use AskUserQuestion to ask, then use TodoWrite/TodoRead.",
          description: "Run the fixture workflow.",
          name: "Fixture Command",
          sourcePath: "/plugin/commands/fixture-command.md",
        },
      ],
      manifest: { name: "fixture-plugin", version: "1.0.0" },
      root: path.join(root, "plugin"),
      skills: [
        {
          body: "Monitor task progress via TaskList using the Task tool.",
          description: "Fixture skill.",
          name: "Fixture Skill",
          sourceDir,
        },
      ],
    };
    const bundle = convertClaudeToCodex(plugin, {
      sharedRuntime: { directories: [], files: [] },
    });

    const built = await buildCodexMarketplace(outputRoot, bundle);
    const skillsRoot = path.join(built.pluginRoot, "skills");
    assert.equal(
      await pathExists(path.join(skillsRoot, "fixture-reviewer", "SKILL.md")),
      true,
      "agent skills are packaged beside converted skills",
    );

    const forbiddenControls = [
      /AskUserQuestion/,
      /\bTask tool\b/,
      /\bSkill tool\b/,
      /\bTodoWrite\b/,
      /\bTodoRead\b/,
      /\bQuestion tool\b/,
      /\bRead tool\b/,
      /\bEdit\/MultiEdit\b/,
      /\bMultiEdit\b/,
      /\bsubagent_type\s*[=:]\s*Explore\b/,
      /\bSendMessage\b/,
      /\bMonitor (?:task progress via )?TaskList\b/,
    ];
    for (const { file, text } of await readMarkdownTree(skillsRoot)) {
      for (const pattern of forbiddenControls) {
        assert.doesNotMatch(text, pattern, `${file} retained ${pattern}`);
      }
      assert.equal(
        transformContentForCodex(text),
        text,
        `${file} is not idempotent`,
      );
    }

    const agentContent = bundle.agentSkills[0].content;
    const agentFrontmatter = parseGeneratedSkill(agentContent);
    assert.match(
      /** @type {string} */ (agentFrontmatter.data.description),
      /AGENTS\.md/,
    );
    assert.match(
      /** @type {string} */ (agentFrontmatter.data.description),
      /CLAUDE\.md/,
    );
    assert.match(
      /** @type {string} */ (agentFrontmatter.data.description),
      /conventions from/,
    );
    assert.match(agentFrontmatter.body, /AGENTS\.md/);
    assert.match(agentFrontmatter.body, /CLAUDE\.md/);
    assert.match(
      agentFrontmatter.body,
      /Read repo-root `AGENTS\.md` and `CLAUDE\.md` when present\./,
    );
    assert.match(agentFrontmatter.body, /closest nested equivalents/);
    assert.match(agentFrontmatter.body, /conventions from/);
    assert.match(agentFrontmatter.body, /violation of/);
    assert.match(agentFrontmatter.body, /or closest nested equivalent/);
    assert.match(agentFrontmatter.body, /rule from/);
    assert.doesNotMatch(
      agentContent,
      /closest nested equivalents (?:conventions|violation|or equivalent)/,
    );
    assert.equal(
      await readText(path.join(sourceDir, "references", "team-mode.md")),
      canonicalResource,
    );
  });
});

/** @param {string} root */
async function runtimeDirectoryFiles(root) {
  return (await listRelativeFiles(root)).filter(
    (file) => !file.split("/").includes("__pycache__"),
  );
}

/** @param {string} sourceRoot @param {string} builtRoot */
function missingRiskImports(sourceRoot, builtRoot) {
  const result = spawnSync(
    "python3",
    [
      "-I",
      path.resolve(__dirname, "../test_helper/risk_signal_imports.py"),
      sourceRoot,
      builtRoot,
    ],
    { encoding: "utf8" },
  );
  if (result.error) throw result.error;
  assert.equal(result.status, 0, result.stderr);
  return result.stdout.split(/\r?\n/).filter(Boolean);
}

test("risk signal imports distinguish required local files from optional or ambiguous names", async () => {
  await withTempDir(async (root) => {
    const source = path.join(root, "plugin source");
    const built = path.join(root, "built plugin");
    const script = "scripts/risk-signals.py";
    const body = [
      "import json, new_rules as rules",
      "from changelog import CommitParser",
      "import missing_lib",
      "from lib.packaging_probe import VALUE",
      "from shipped import Policy",
      "import ambiguous",
      "# import optional",
      "if enabled:",
      "    import optional",
      "raise RuntimeError('never execute the script')",
    ].join("\n");
    for (const dir of [source, built]) {
      await writeFile(path.join(dir, script), body);
      await writeFile(path.join(dir, "scripts/lib/shipped.py"), "");
    }
    for (const name of [
      "new_rules",
      "changelog",
      "lib/missing_lib",
      "lib/packaging_probe",
      "packaging_probe",
      "optional",
      "ambiguous",
      "lib/ambiguous",
    ]) {
      await writeFile(path.join(source, "scripts", `${name}.py`), "");
    }
    assert.deepEqual(missingRiskImports(source, built), [
      "scripts/changelog.py",
      "scripts/lib/packaging_probe.py",
      "scripts/lib/missing_lib.py",
      "scripts/new_rules.py",
    ]);
  });
});

for (const hooks of [true, false]) {
  test(`Codex skill dependencies resolve ${hooks ? "with" : "without"} hook controls`, async () => {
    await withTempDir(async (root) => {
      const plugin = await loadClaudePlugin(path.resolve(__dirname, "../.."));
      const bundle = convertClaudeToCodex({
        ...plugin,
        skills: plugin.skills.filter(
          (skill) => hooks || skill.name !== "hooks:toggle",
        ),
      });
      const { pluginRoot } = await buildCodexMarketplace(
        path.join(root, "scratch marketplace"),
        bundle,
      );
      assert.equal(
        await pathExists(path.join(pluginRoot, "hooks/hooks.json")),
        hooks,
      );

      const cache = `\${CODEX_HOME:-$HOME/.codex}/plugins/cache/trackbed/trackbed/${plugin.manifest.version}`;
      for (const [consumer, target] of [
        ["skills/pr:triage-risk/SKILL.md", "scripts/risk-signals.py"],
        [
          "shared/visual/references/visual-report.md",
          "scripts/visual-report.py",
        ],
        [
          "skills/verify:run/SKILL.md",
          "skills/verify:run/scripts/discovery-cache.sh",
        ],
      ]) {
        const markdown = await readText(path.join(pluginRoot, consumer));
        assert.ok(
          markdown.includes(`"${cache}/${target}"`),
          `${consumer} must reference ${cache}/${target}`,
        );
        const targetPath = path.join(pluginRoot, target);
        const file = await lstat(targetPath);
        assert.ok(
          file.isFile(),
          `${consumer} needs a regular file at ${target}`,
        );
        if (target.endsWith(".sh")) {
          await access(targetPath, constants.X_OK);
        }
      }
      assert.deepEqual(
        missingRiskImports(plugin.root, pluginRoot),
        [],
        "pr:triage-risk → scripts/risk-signals.py is missing packaged imports",
      );
    });
  });
}

test("setup retry commands use the host prefix and preserve review arguments", async () => {
  const plugin = await loadClaudePlugin(path.resolve(__dirname, "../.."));
  const bundle = convertClaudeToCodex(plugin);
  const setup = bundle.skillDirs.find((skill) => skill.name === "setup");
  assert.ok(setup);

  const codex = bundle.rewriteMarkdown(setup);
  for (const command of [
    "trackbed:setup",
    "trackbed:pr:code-review --no-diff-comments",
    "trackbed:pr:product-review <app-url>",
  ]) {
    assert.ok(setup.body.includes("`/" + command + "`"), command);
    assert.ok(codex.includes("`$" + command + "`"), command);
  }
});

test("canonical plugin build preserves runtime path dependency closure", async () => {
  await withTempDir(async (root) => {
    const pluginRoot = path.resolve(__dirname, "../..");
    const plugin = await loadClaudePlugin(pluginRoot);
    const bundle = convertClaudeToCodex(plugin);
    const built = await buildCodexMarketplace(
      path.join(root, "marketplace"),
      bundle,
    );

    assert.equal(
      await pathExists(path.join(built.pluginRoot, "hooks", "hooks.json")),
      true,
      "canonical plugin ships its hook controls, so hooks are packaged",
    );
    assert.equal(
      built.skillCount,
      bundle.skillDirs.length +
        bundle.generatedSkills.length +
        bundle.agentSkills.length,
    );

    const scriptFiles = [];
    for (const { path: file, executable } of runtimeManifest.files) {
      if (file.startsWith("scripts/"))
        scriptFiles.push(file.slice("scripts/".length));
      const builtFile = await stat(path.join(built.pluginRoot, file));
      assert.ok(builtFile.isFile(), `${file} must be packaged as a file`);
      if (executable) {
        assert.equal(
          builtFile.mode & 0o111,
          0o111,
          `${file} must be executable`,
        );
      }
    }
    for (const {
      path: directory,
      dereferenceFiles = [],
      executableFiles = [],
    } of runtimeManifest.directories) {
      const builtDir = path.join(built.pluginRoot, directory);
      assert.ok(
        (await stat(builtDir)).isDirectory(),
        `${directory} must be packaged as a directory`,
      );
      const sourceFiles = [
        ...new Set([
          ...(await runtimeDirectoryFiles(path.join(pluginRoot, directory))),
          ...dereferenceFiles,
        ]),
      ].sort();
      assert.deepEqual(
        (await runtimeDirectoryFiles(builtDir)).sort(),
        sourceFiles,
        `${directory} must preserve its runtime files`,
      );
      if (directory.startsWith("scripts/")) {
        scriptFiles.push(
          ...sourceFiles.map(
            (file) => `${directory.slice("scripts/".length)}/${file}`,
          ),
        );
      }
      for (const file of executableFiles) {
        assert.equal(
          (await stat(path.join(builtDir, file))).mode & 0o111,
          0o111,
          `${directory}/${file} must be executable`,
        );
      }
    }

    assert.deepEqual(
      (
        await runtimeDirectoryFiles(path.join(built.pluginRoot, "scripts"))
      ).sort(),
      scriptFiles.sort(),
      "packaged scripts must match the runtime manifest",
    );

    const newOwner = spawnSync(
      "sh",
      [
        path.join(built.pluginRoot, "scripts", "siw-issue-reservation.sh"),
        "new-owner",
      ],
      { cwd: root, encoding: "utf8", env: { PATH: process.env.PATH } },
    );
    assert.equal(newOwner.status, 0, newOwner.stderr);
    assert.match(newOwner.stdout, /^[a-z0-9-]+\n$/);

    for (const scriptDir of [
      path.join(built.pluginRoot, "scripts"),
      "~/scripts",
    ]) {
      const newOwnerFromPath = spawnSync(
        "bash",
        ["siw-issue-reservation.sh", "new-owner"],
        {
          cwd: root,
          encoding: "utf8",
          env: {
            HOME: built.pluginRoot,
            PATH: [scriptDir, "/usr/bin", "/bin"].join(path.delimiter),
          },
        },
      );
      assert.equal(newOwnerFromPath.status, 0, newOwnerFromPath.stderr);
      assert.match(newOwnerFromPath.stdout, /^[a-z0-9-]+\n$/);
    }

    // A one-line hook script starts the packaged Python hook runtime, even
    // without CLAUDE_PLUGIN_ROOT; an update notice proves the runtime ran.
    const stateHome = path.join(root, "state");
    await writeFile(
      path.join(stateHome, "trackbed", "update-check.json"),
      '{"checkedAt":0,"latestVersion":"","seenVersion":"0.0.1"}\n',
    );
    const updateCheck = spawnSync(
      "bash",
      [path.join(built.pluginRoot, "hooks", "update-check.sh")],
      {
        cwd: root,
        encoding: "utf8",
        env: {
          PATH: process.env.PATH,
          XDG_STATE_HOME: stateHome,
          TRACKBED_HOOK_STATE_FILE: path.join(root, "hook-state.json"),
          CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC: "1",
        },
        input: '{"hook_event_name":"SessionStart","source":"startup"}',
      },
    );
    assert.equal(updateCheck.status, 0, updateCheck.stderr);
    assert.match(
      JSON.parse(updateCheck.stdout).systemMessage,
      new RegExp(
        `^trackbed updated from 0\\.0\\.1 to ${bundle.codexPlugin.version.replaceAll(".", "\\.")}\\.`,
      ),
    );

    const autoFormat = spawnSync(
      "bash",
      [path.join(built.pluginRoot, "hooks", "auto-format.sh")],
      {
        cwd: root,
        encoding: "utf8",
        env: {
          PATH: process.env.PATH,
          TRACKBED_HOOK_STATE_FILE: path.join(root, "hook-state.json"),
        },
        input: '{"tool_input":{"file_path":"test.xyz"}}',
      },
    );
    assert.equal(autoFormat.status, 0, autoFormat.stderr);
    assert.deepEqual(JSON.parse(autoFormat.stdout), {
      systemMessage: "No formatter configured for .xyz files",
    });

    const policy = await readText(
      path.join(
        built.pluginRoot,
        "shared",
        "pr-review",
        "references",
        "model-selection.md",
      ),
    );
    for (const [orchestrator, reviewer] of [
      ["Astra", "Sol"],
      ["Sol", "Luna"],
      ["Luna", "Luna"],
    ]) {
      assert.match(
        policy,
        new RegExp(
          String.raw`\| Codex\s*\| ${orchestrator}\s*\| ${reviewer}\s*\|`,
        ),
      );
    }
    assert.match(policy, /pass the selected model to `spawn_agent`/);
    assert.match(policy, /fork_turns="none"/);
    assert.match(policy, /Set the actual agent-launch `model` parameter/);
    assert.match(policy, /parse `--subagent-model <model>` at most once/);
    assert.match(policy, /`--subagent-model inherit` uses the orchestrator/);
    assert.match(policy, /Insert it before `--requirements`/);

    const coldReaderContract = await readText(
      path.join(
        built.pluginRoot,
        "shared",
        "agents",
        "references",
        "cold-reader.md",
      ),
    );
    assert.match(coldReaderContract, /fork_context: false/);
    assert.match(
      coldReaderContract,
      /have it use \$trackbed:cold-reader skill/,
    );

    const skillsRoot = path.join(built.pluginRoot, "skills");
    const coldReaderSkill = await readText(
      path.join(skillsRoot, "cold-reader", "SKILL.md"),
    );
    const { data: coldReader } = parseGeneratedSkill(coldReaderSkill);
    assert.equal(coldReader.name, "cold-reader");
    assert.equal(
      coldReader.omitClaudeMd,
      undefined,
      "Codex has no such field, so the converter must not pass it through",
    );
    assert.equal(
      coldReader.tools,
      undefined,
      "the Claude tool allowlist must not reach the Codex agent skill",
    );
    assert.match(
      coldReaderSkill,
      /\*\*Do all reading yourself\.\*\* Never launch, delegate to/,
      "on Codex the written rule is the only guard against delegation",
    );
    assert.match(
      coldReaderSkill,
      /If your host loaded instruction files for you anyway, such as `AGENTS\.md` or `CLAUDE\.md` files from a project or from user settings, ignore them\./,
      "on Codex the written rule is the only guard against instruction files the host loads",
    );
    for (const name of [
      "code-review",
      "convention-review",
      "github-review",
      "overengineering-review",
      "product-review",
      "review-convergence",
    ]) {
      const skillDir = path.join(skillsRoot, `pr:${name}`);
      assert.match(
        await readText(path.join(skillDir, "SKILL.md")),
        /read and apply `\$\{CODEX_HOME:-\$HOME\/\.codex\}\/plugins\/cache\/[^`]+\/shared\/pr-review\/references\/model-selection\.md`/,
      );
      const { data: frontmatter } = parseGeneratedSkill(
        await readText(path.join(skillDir, "SKILL.md")),
      );
      const argumentHint = frontmatter["argument-hint"];
      assert.ok(typeof argumentHint === "string");
      assert.ok(argumentHint.includes("[--subagent-model <model>]"));
    }
    const convertedMarkdown = [
      ...(await readMarkdownTree(skillsRoot)),
      ...(await readMarkdownTree(path.join(built.pluginRoot, "shared"))),
    ];
    const unresolvedRuntimePaths = convertedMarkdown
      .filter(({ text }) => /\$\{?CLAUDE_PLUGIN_ROOT\b/.test(text))
      .map(({ file }) => path.relative(built.pluginRoot, file));
    assert.deepEqual(
      unresolvedRuntimePaths,
      [],
      "converted skills must not retain Claude-only plugin root references",
    );
    const missingRuntimeDependencies = [];
    for (const { file, text } of convertedMarkdown) {
      for (const [, dependency] of text.matchAll(
        /\$\{CODEX_HOME:-\$HOME\/\.codex\}\/plugins\/cache\/[^/\s]+\/[^/\s]+\/[^/\s]+\/((?:scripts|shared)\/[A-Za-z0-9._/:-]+\.(?:md|sh|js|py|html|json|txt))(?![A-Za-z0-9._/:-])/g,
      )) {
        if (!(await pathExists(path.join(built.pluginRoot, dependency)))) {
          missingRuntimeDependencies.push(
            `${path.relative(built.pluginRoot, file)}: ${dependency}`,
          );
        }
      }
    }
    assert.deepEqual(
      missingRuntimeDependencies,
      [],
      "every plugin-level path a converted skill uses must be packaged",
    );
    const codeReview = await readText(
      path.join(skillsRoot, "pr:code-review", "SKILL.md"),
    );
    assert.match(
      codeReview,
      /"\$\{CODEX_HOME:-\$HOME\/\.codex\}\/plugins\/cache\/trackbed\/trackbed\/[^/]+\/scripts\/lib\/review-scope\.sh"/,
      "shared helpers resolve through the Codex plugin cache directory",
    );
    assert.ok(
      await pathExists(
        path.join(built.pluginRoot, "scripts/collect-review-diff.sh"),
      ),
      "the collector used by the scope helper must be packaged",
    );
  });
});

// Ordinary ways to name a Claude tool or parameter that the converter supports
// for any plugin. Trackbed's own skills need not use these phrases.
const GENERIC_PHRASES = [
  [
    "Use AskUserQuestion with multiSelect to collect the scopes.",
    "Ask the user directly in chat and explicitly allow multiple selections to collect the scopes.",
  ],
  [
    "Then use AskUserQuestion with multiSelect to collect the scopes.",
    "Then ask the user directly in chat and explicitly allow multiple selections to collect the scopes.",
  ],
  [
    "Prepare AskUserQuestion with multiSelect.",
    "Prepare a direct chat question that explicitly allows multiple selections.",
  ],
  ["Then use the AskUserQuestion tool.", "Then ask the user directly in chat."],
  [
    "Using the AskUserQuestion tool, confirm the scope.",
    "By asking the user directly in chat, confirm the scope.",
  ],
  [
    "Confirm the scope using the AskUserQuestion tool.",
    "Confirm the scope by asking the user directly in chat.",
  ],
  [
    "Use the AskUserQuestion tool to ask the user about scope.",
    "Ask the user directly in chat about scope.",
  ],
  [
    "Use the AskUserQuestion tool to ask which scope applies.",
    "Ask the user directly in chat which scope applies.",
  ],
  [
    "Then use the AskUserQuestion tool to ask which scope applies.",
    "Then ask the user directly in chat which scope applies.",
  ],
  [
    "Use AskUserQuestion; then continue.",
    "Ask the user directly in chat; then continue.",
  ],
  [
    "Confirm using AskUserQuestion; then continue.",
    "Confirm by asking the user directly in chat; then continue.",
  ],
  [
    "Confirm via AskUserQuestion; then continue.",
    "Confirm by asking the user directly in chat; then continue.",
  ],
  [
    "Review via the Task tool with this prompt.",
    "Review using a subagent when available; otherwise in the main thread, with this prompt.",
  ],
  [
    "Monitor TaskList for completed tasks.",
    "Monitor agent progress with list_agents for completed tasks.",
  ],
  ["Reply via SendMessage.", "Reply with send_message."],
  ["SendMessage tool", "send_message"],
  ["TaskList tool", "list_agents"],
  [
    "Review using the Skill tool.",
    "Review using the corresponding Codex skill.",
  ],
  [
    "Invoke via Skill tool: review.",
    "Invoke using the corresponding Codex skill: review.",
  ],
  ["TodoWrite/TodoRead", "update_plan"],
  ["TodoRead", "update_plan"],
  ["Question tool", "direct chat questions"],
  ["Edit/MultiEdit", "apply_patch"],
  ["MultiEdit", "apply_patch"],
];

test("every Codex rewrite rule changes shipped text or a generic phrase", async (t) => {
  const patterns = [
    ...CODEX_TOOL_NAME_SUBSTITUTIONS,
    ...CODEX_PHRASE_REPAIRS,
  ].map(([pattern]) => pattern);
  const replacements = patterns.map((pattern) =>
    t.mock.method(pattern, Symbol.replace),
  );

  await withTempDir(async (root) => {
    const plugin = await loadClaudePlugin(path.resolve(__dirname, "../.."));
    await buildCodexMarketplace(
      path.join(root, "marketplace"),
      convertClaudeToCodex(plugin),
    );
  });
  for (const [phrase, expected] of GENERIC_PHRASES) {
    assert.equal(transformContentForCodex(phrase), expected);
  }

  const unused = patterns.filter((_pattern, index) =>
    replacements[index].mock.calls.every(
      ({ arguments: [text], result }) => result === text,
    ),
  );
  assert.deepEqual(
    unused.map(String),
    [],
    "delete each rule, or add a phrase to GENERIC_PHRASES if other plugins need it",
  );
});

test("CLI build refuses a non-empty output directory without reporting success", async () => {
  await withTempDir(async (root) => {
    const pluginRoot = path.join(root, "plugin");
    const outputRoot = path.join(root, "output");
    await writeFile(
      path.join(pluginRoot, ".claude-plugin", "plugin.json"),
      JSON.stringify({ name: "cli-plugin", version: "1.0.0" }),
    );
    await writeFile(path.join(outputRoot, "keep.txt"), "user file\n");

    const result = spawnSync(
      process.execPath,
      [
        path.resolve(__dirname, "../../scripts/convert-plugin.js"),
        "build",
        pluginRoot,
        "--out",
        outputRoot,
      ],
      { encoding: "utf8" },
    );

    assert.notEqual(result.status, 0);
    assert.match(result.stderr, /is not empty/);
    assert.doesNotMatch(result.stdout, /^Built /m);
    assert.equal(
      await readText(path.join(outputRoot, "keep.txt")),
      "user file\n",
    );
    assert.equal(await pathExists(path.join(outputRoot, "plugins")), false);
  });
});

for (const failure of ["invalid-json", "missing", "access"]) {
  test(`install preserves ownership refusal cause: ${failure}`, async () => {
    await withTempDir(async (root) => {
      const pluginRoot = path.join(root, "source");
      await createFixturePlugin(pluginRoot);
      const marketplace = path.join(root, "marketplace");
      const marker = path.join(
        marketplace,
        ".trackbed-plugin-marketplace.json",
      );
      const manifest = path.join(
        marketplace,
        ".agents/plugins/marketplace.json",
      );
      await writeFile(manifest, '{"name":"fixture-plugin"}');
      await writeFile(path.join(marketplace, "keep.txt"), "preserve me");
      const nodeArgs = [];
      if (failure === "invalid-json") await writeFile(marker, "{invalid");
      if (failure === "access") {
        // Inject EACCES so this check also works when run as root.
        const preload = path.join(root, "deny-read.cjs");
        await writeFile(
          preload,
          `
          const fs = require("node:fs/promises");
          const readFile = fs.readFile;
          fs.readFile = async function(file, ...args) {
            if (file === ${JSON.stringify(marker)}) {
              throw Object.assign(new Error("EACCES: permission denied, open " + file), {code: "EACCES"});
            }
            return readFile.call(this, file, ...args);
          };
        `,
        );
        nodeArgs.push("--require", preload);
        await writeFile(marker, "{}");
        await writeFile(
          path.join(marketplace, ".kramme-plugin-marketplace.json"),
          JSON.stringify({
            generatedBy: "kramme-cc-workflow",
            markerVersion: 1,
            marketplaceName: "fixture-plugin",
            pluginName: "fixture-plugin",
            pluginVersion: "1.0.0",
          }),
        );
      }
      const result = spawnSync(
        process.execPath,
        [
          ...nodeArgs,
          path.join(__dirname, "../../scripts/convert-plugin.js"),
          "install",
          pluginRoot,
          "--marketplace-dir",
          marketplace,
          "--codex-home",
          path.join(root, "codex"),
        ],
        { encoding: "utf8", env: { ...process.env, PATH: root } },
      );
      assert.equal(result.status, 1, result.stderr);
      assert.match(result.stderr, /ownership could not be verified/);
      assert.match(
        result.stderr,
        failure === "invalid-json"
          ? /JSON|Unexpected/
          : failure === "missing"
            ? /ENOENT/
            : /EACCES/,
      );
      assert.ok(
        result.stderr.includes(`Could not read ${marker}: `),
        result.stderr,
      );
      assert.equal(
        await readText(path.join(marketplace, "keep.txt")),
        "preserve me",
      );
      assert.equal(await readText(manifest), '{"name":"fixture-plugin"}');
    });
  });
}
