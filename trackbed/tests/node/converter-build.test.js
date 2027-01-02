"use strict";

const assert = require("node:assert/strict");
const { execFileSync } = require("node:child_process");
const fs = require("fs/promises");
const path = require("path");
const test = require("node:test");

const {
  buildCodexMarketplace,
} = require("../../scripts/convert-plugin/codex-plugin-builder");
const {
  codexPluginRootExpression,
  rewriteCodexPluginRootReferences,
} = require("../../scripts/convert-plugin/codex-shared-scripts");
const {
  convertClaudeToCodex,
} = require("../../scripts/convert-plugin/codex-transformer");
const { loadClaudePlugin } = require("../../scripts/convert-plugin/loader");

const {
  hasClaudePluginRootReference,
  emptyCodexBundle,
  fixtureCodexPluginPackage,
  pathExists,
  readText,
  withTempDir,
  writeFile,
  writeJson,
} = require("./converter-test-helpers");

/** @param {string} name */
function hookControlSkill(name) {
  return {
    body: "Hook control.",
    description: "Hook control.",
    name,
    sourceDir: `/plugin/skills/${name}`,
  };
}

test("plugin root rewriting replaces every Claude plugin root form with the cache expression", () => {
  const rootExpression = codexPluginRootExpression(
    "plugins/cache/demo/demo/1.2.3",
  );
  assert.equal(
    rootExpression,
    "${CODEX_HOME:-$HOME/.codex}/plugins/cache/demo/demo/1.2.3",
  );

  const source = [
    'RESOLVED=$("${CLAUDE_PLUGIN_ROOT}/scripts/collect-review-diff.sh" --strict)',
    '[ -x "${CLAUDE_PLUGIN_ROOT:-}/scripts/collect-review-diff.sh" ]',
    'export PLUGIN_ROOT="${CLAUDE_PLUGIN_ROOT:-$CODEX_HOME}"',
    "$CLAUDE_PLUGIN_ROOT/skills/demo/scripts/run.sh",
    "not found under CLAUDE_PLUGIN_ROOT",
    "$CLAUDE_PLUGIN_ROOT_OTHER stays",
  ].join("\n");

  assert.equal(
    rewriteCodexPluginRootReferences(source, rootExpression),
    [
      `RESOLVED=$("${rootExpression}/scripts/collect-review-diff.sh" --strict)`,
      `[ -x "${rootExpression}/scripts/collect-review-diff.sh" ]`,
      `export PLUGIN_ROOT="${rootExpression}"`,
      `${rootExpression}/skills/demo/scripts/run.sh`,
      "not found under CLAUDE_PLUGIN_ROOT",
      "$CLAUDE_PLUGIN_ROOT_OTHER stays",
    ].join("\n"),
  );
  assert.equal(hasClaudePluginRootReference(source), true);
  assert.equal(
    hasClaudePluginRootReference(
      rewriteCodexPluginRootReferences(source, rootExpression),
    ),
    false,
  );
});

test("the cache expression resolves through CODEX_HOME and falls back to the home directory", () => {
  const rootExpression = codexPluginRootExpression(
    "plugins/cache/demo/demo/1.0.0",
  );
  const command = `printf '%s' "${rootExpression}/scripts/x.sh"`;
  const baseEnv = { PATH: process.env.PATH ?? "", HOME: "/tmp/fixture home" };

  assert.equal(
    execFileSync("bash", ["-c", command], {
      encoding: "utf8",
      env: { ...baseEnv, CODEX_HOME: "/tmp/custom codex" },
    }),
    "/tmp/custom codex/plugins/cache/demo/demo/1.0.0/scripts/x.sh",
  );
  assert.equal(
    execFileSync("bash", ["-c", command], { encoding: "utf8", env: baseEnv }),
    "/tmp/fixture home/.codex/plugins/cache/demo/demo/1.0.0/scripts/x.sh",
  );
});

test("plugin package describes the native Codex plugin manifest", () => {
  const mcpServers = { "demo-server": { command: "demo", args: ["--serve"] } };
  const plugin = {
    agents: [],
    commands: [],
    hooks: { hooks: { PreToolUse: [] } },
    manifest: {
      author: { name: "Fixture" },
      description: `First line\nsecond line ${"x".repeat(1100)}`,
      name: "Demo Plugin",
      version: "1.0.0",
    },
    mcpServers,
    root: "/plugin",
    skills: [hookControlSkill("hooks:toggle")],
  };

  const { codexPlugin, rewriteMarkdown } = convertClaudeToCodex(plugin);
  assert.equal(codexPlugin.name, "demo-plugin");
  assert.equal(codexPlugin.marketplaceName, "demo-plugin");
  assert.equal(codexPlugin.version, "1.0.0");
  assert.equal(
    codexPlugin.cacheRelativePath,
    "plugins/cache/demo-plugin/demo-plugin/1.0.0",
  );
  assert.equal(
    rewriteMarkdown("${CLAUDE_PLUGIN_ROOT}"),
    "${CODEX_HOME:-$HOME/.codex}/plugins/cache/demo-plugin/demo-plugin/1.0.0",
  );
  assert.equal(codexPlugin.hookSourceDir, path.join("/plugin", "hooks"));
  assert.deepEqual(codexPlugin.hooks, plugin.hooks);
  assert.deepEqual(Object.keys(codexPlugin.manifest), [
    "name",
    "version",
    "description",
    "skills",
    "hooks",
    "mcpServers",
    "author",
  ]);
  assert.equal(codexPlugin.manifest.skills, "./skills/");
  assert.equal(codexPlugin.manifest.hooks, "./hooks/hooks.json");
  assert.deepEqual(codexPlugin.manifest.mcpServers, mcpServers);
  assert.notEqual(codexPlugin.manifest.mcpServers, mcpServers);
  assert.deepEqual(codexPlugin.manifest.author, { name: "Fixture" });
  assert.match(codexPlugin.manifest.description, /^First line second line /);
  assert.match(codexPlugin.manifest.description, /\.\.\.$/);
  assert.equal(codexPlugin.manifest.description.includes("\n"), false);
  assert.ok(codexPlugin.manifest.description.length <= 1024);

  const withoutHooks = convertClaudeToCodex({
    ...plugin,
    hooks: undefined,
    manifest: { name: "demo-plugin", version: "2.0.0" },
    mcpServers: {},
  }).codexPlugin;
  assert.equal(withoutHooks.hooks, undefined);
  assert.deepEqual(withoutHooks.manifest, {
    description: "Converted from the demo-plugin Claude Code plugin.",
    name: "demo-plugin",
    skills: "./skills/",
    version: "2.0.0",
  });

  for (const control of plugin.skills) {
    for (const disposition of ["missing", "platform-filtered"]) {
      const skills = plugin.skills.flatMap((skill) => {
        if (skill !== control) return [skill];
        return disposition === "missing"
          ? []
          : [{ ...skill, platforms: ["claude-code"] }];
      });
      const ineligible = convertClaudeToCodex({ ...plugin, skills });
      const label = `${control.name} ${disposition}`;
      assert.equal(ineligible.codexPlugin.hooks, undefined, label);
      assert.equal(ineligible.codexPlugin.manifest.hooks, undefined, label);
      assert.ok(ineligible.sharedScriptDirs.length > 0, label);
    }
  }

  assert.throws(
    () =>
      convertClaudeToCodex({
        ...plugin,
        manifest: { name: "demo-plugin", version: "../escape" },
      }),
    /cannot name a Codex plugin cache directory/,
  );
});

test("conversion rejects overlapping and absolute shared runtime paths", () => {
  const plugin = {
    agents: [],
    commands: [],
    manifest: { name: "fixture", version: "1.0.0" },
    root: "/plugin",
    skills: [],
  };
  assert.doesNotThrow(() =>
    convertClaudeToCodex({ ...plugin, root: path.parse(process.cwd()).root }),
  );

  assert.throws(
    () =>
      convertClaudeToCodex(plugin, {
        sharedRuntime: {
          directories: [{ path: "scripts/lib" }],
          files: [{ path: "scripts/lib/helper.sh" }],
        },
      }),
    /Shared runtime file scripts\/lib\/helper\.sh overlaps shared runtime directory scripts\/lib/,
  );
  for (const kind of ["directories", "files"]) {
    assert.throws(
      () =>
        convertClaudeToCodex(plugin, {
          sharedRuntime: {
            directories: [],
            files: [],
            [kind]: [{ path: path.join(plugin.root, "scripts") }],
          },
        }),
      /Codex runtime path must be relative/,
    );
  }
  assert.throws(
    () =>
      convertClaudeToCodex(plugin, {
        sharedRuntime: {
          directories: [],
          files: [{ path: "../plugin/scripts/helper.sh" }],
        },
      }),
    /Codex runtime path escapes its root/,
  );
});

test("build reports renamed runtime sources before writing the marketplace", async () => {
  await withTempDir(async (root) => {
    const plugin = {
      agents: [],
      commands: [],
      manifest: { name: "fixture", version: "1.0.0" },
      root: path.join(root, "plugin"),
      skills: [],
    };
    const outputRoot = path.join(root, "marketplace");
    const bundle = convertClaudeToCodex(plugin, {
      sharedRuntime: {
        directories: [{ path: "shared", executableFiles: ["tools/nested.sh"] }],
        files: [{ path: "scripts/helper.sh" }],
      },
    });
    await writeFile(
      path.join(plugin.root, "shared/tools/nested.sh"),
      "#!/bin/sh\n",
    );
    await writeFile(path.join(plugin.root, "scripts/helper.sh"), "#!/bin/sh\n");

    for (const [kind, entry] of [
      ["file", "scripts/helper.sh"],
      ["file", "shared/tools/nested.sh"],
      ["directory", "shared"],
    ]) {
      const source = path.join(plugin.root, entry);
      const renamed = source + ".moved";
      await fs.rename(source, renamed);
      await assert.rejects(buildCodexMarketplace(outputRoot, bundle), {
        message: `Missing Codex runtime ${kind}: ${source}`,
      });
      assert.equal(await pathExists(outputRoot), false);
      await fs.rename(renamed, source);
    }

    const executable = path.join(plugin.root, "shared/tools/nested.sh");
    const linkedTarget = path.join(plugin.root, "target.sh");
    await fs.rename(executable, linkedTarget);
    await fs.symlink(linkedTarget, executable);
    await assert.rejects(buildCodexMarketplace(outputRoot, bundle), {
      message: `Expected a Codex runtime file at ${executable}`,
    });
    assert.equal(await pathExists(outputRoot), false);

    const toolsDir = path.join(plugin.root, "shared/tools");
    const movedTools = path.join(plugin.root, "tools");
    await fs.rename(toolsDir, movedTools);
    await fs.unlink(path.join(movedTools, "nested.sh"));
    await fs.rename(linkedTarget, path.join(movedTools, "nested.sh"));
    await fs.symlink(movedTools, toolsDir, "dir");
    await assert.rejects(buildCodexMarketplace(outputRoot, bundle), {
      message: `Expected a Codex runtime directory at ${toolsDir}`,
    });
    assert.equal(await pathExists(outputRoot), false);
  });
});

test("build writes a marketplace with skills, shared runtime, and rewritten plugin root references", async () => {
  await withTempDir(async (root) => {
    const pluginRoot = path.join(root, "plugin");
    const outputRoot = path.join(root, "marketplace");
    const demoSource = path.join(pluginRoot, "skills", "demo-source");
    const referenceMarkdown =
      "Run /build-plugin:item-2.\n" +
      "Task demo-reviewer(check the output)\n" +
      "Helper lives at ${CLAUDE_PLUGIN_ROOT}/skills/demo-source/scripts/run.sh.\n" +
      "Use AskUserQuestion to confirm.\n";
    await writeJson(path.join(pluginRoot, ".claude-plugin", "plugin.json"), {
      name: "build-plugin",
      version: "3.1.4",
    });
    await writeFile(
      path.join(demoSource, "SKILL.md"),
      [
        "---",
        "name: demo:run",
        "description: Run the demo.",
        "disable-model-invocation: false",
        "user-invocable: true",
        "---",
        '"${CLAUDE_PLUGIN_ROOT}/scripts/collect-review-diff.sh" --strict',
        'python3 "${CLAUDE_PLUGIN_ROOT}/scripts/plan_archive.py" --help',
        '[ -x "${CLAUDE_PLUGIN_ROOT:-}/skills/demo-source/scripts/run.sh" ]',
        "Run /build-plugin:item-2.",
        "Use AskUserQuestion to ask about scope.",
        "",
      ].join("\n"),
    );
    await writeFile(
      path.join(demoSource, "references", "notes.md"),
      referenceMarkdown,
    );
    await writeFile(
      path.join(pluginRoot, "shared", "demo", "references", "notes.md"),
      referenceMarkdown,
    );
    await writeFile(
      path.join(demoSource, "references", "sources-snapshot", "fetched.txt"),
      "fetched upstream body\n",
    );
    await writeFile(
      path.join(demoSource, "scripts", "run.sh"),
      "#!/bin/sh\necho run\n",
    );
    await writeFile(
      path.join(pluginRoot, "agents", "demo-reviewer.md"),
      "---\nname: Demo Reviewer\ndescription: Reviews demos.\n---\nReview the demo with ${CLAUDE_PLUGIN_ROOT}/scripts/collect-review-diff.sh.\n",
    );
    await writeFile(
      path.join(pluginRoot, "commands", "demo-command.md"),
      "---\nname: Demo Command\ndescription: Runs a demo command.\n---\nRun ${CLAUDE_PLUGIN_ROOT}/scripts/collect-review-diff.sh.\n",
    );
    await writeFile(
      path.join(pluginRoot, "commands", "00-extra-demo.md"),
      "---\nname: 工具\n---\nRun the extra demo.\n",
    );
    await writeFile(
      path.join(pluginRoot, "commands", "item-2.md"),
      "Run the existing second item.\n",
    );
    await writeFile(
      path.join(pluginRoot, "skills", "item", "SKILL.md"),
      "---\nname: item\ndescription: Runs the first item.\n---\nRun the first item.\n",
    );
    await writeFile(
      path.join(pluginRoot, "agents", "extra-reviewer.md"),
      "---\nname: 審査\ndescription: Reviews the extra demo.\n---\nReview it.\n",
    );
    await writeFile(
      path.join(pluginRoot, "scripts", "collect-review-diff.sh"),
      "#!/bin/sh\necho diff\n",
    );
    await writeFile(
      path.join(pluginRoot, "scripts", "lib", "risk_classification.py"),
      '"""Shared classification."""\n',
    );
    await writeFile(
      path.join(pluginRoot, "scripts", "dev-server", "detect-url.sh"),
      "#!/bin/sh\necho url\n",
    );
    await writeFile(
      path.join(pluginRoot, "scripts", "lib", "shared.sh"),
      "shared() { :; }\n",
    );

    for (const filename of [
      "plan_archive.py",
      "validate-archive-scope.py",
      "lib/plan_text.py",
      "lib/review_process.py",
    ]) {
      await writeFile(
        path.join(pluginRoot, "scripts", filename),
        await readText(path.join(__dirname, "../../scripts", filename)),
      );
    }
    const plugin = await loadClaudePlugin(pluginRoot);
    const bundle = convertClaudeToCodex(plugin, {
      sharedRuntime: {
        directories: [
          { path: "scripts/dev-server", executableFiles: ["./detect-url.sh"] },
          { path: "scripts/lib" },
          { path: "shared", rewriteMarkdown: true },
        ],
        files: [
          { path: "scripts/collect-review-diff.sh", executable: true },
          { path: "scripts/plan_archive.py" },
          { path: "scripts/validate-archive-scope.py" },
        ],
      },
    });
    const built = await buildCodexMarketplace(outputRoot, bundle);

    assert.equal(built.marketplaceRoot, outputRoot);
    assert.equal(
      built.pluginRoot,
      path.join(outputRoot, "plugins", "build-plugin"),
    );
    assert.equal(built.skillCount, 7);
    assert.deepEqual(
      JSON.parse(
        await readText(
          path.join(outputRoot, ".trackbed-plugin-marketplace.json"),
        ),
      ),
      {
        generatedBy: "trackbed",
        markerVersion: 1,
        marketplaceName: "build-plugin",
        pluginName: "build-plugin",
        pluginVersion: "3.1.4",
      },
    );
    assert.deepEqual(
      JSON.parse(
        await readText(
          path.join(outputRoot, ".agents/plugins/marketplace.json"),
        ),
      ),
      {
        interface: { displayName: "build-plugin" },
        name: "build-plugin",
        plugins: [
          {
            category: "Productivity",
            name: "build-plugin",
            policy: { authentication: "ON_INSTALL", installation: "AVAILABLE" },
            source: { path: "./plugins/build-plugin", source: "local" },
          },
        ],
      },
    );
    assert.deepEqual(
      JSON.parse(
        await readText(
          path.join(built.pluginRoot, ".codex-plugin", "plugin.json"),
        ),
      ),
      {
        description: "Converted from the build-plugin Claude Code plugin.",
        name: "build-plugin",
        skills: "./skills/",
        version: "3.1.4",
      },
    );

    const skillsRoot = path.join(built.pluginRoot, "skills");
    const rootExpression =
      "${CODEX_HOME:-$HOME/.codex}/plugins/cache/build-plugin/build-plugin/3.1.4";
    const skill = await readText(path.join(skillsRoot, "demo:run", "SKILL.md"));
    assert.match(
      skill,
      new RegExp(
        `"\\$\\{CODEX_HOME:-\\$HOME/\\.codex\\}/plugins/cache/build-plugin/build-plugin/3\\.1\\.4/scripts/collect-review-diff\\.sh" --strict`,
      ),
    );
    assert.ok(
      skill.includes(
        `[ -x "${rootExpression}/skills/demo:run/scripts/run.sh" ]`,
      ),
    );
    assert.ok(
      skill.includes(
        `python3 "${rootExpression}/scripts/plan_archive.py" --help`,
      ),
    );
    assert.doesNotMatch(skill, /AskUserQuestion|CLAUDE_PLUGIN_ROOT/);
    assert.match(skill, /Run \$build-plugin:item-2\./);
    const notes = await readText(
      path.join(skillsRoot, "demo:run", "references", "notes.md"),
    );
    assert.equal(
      notes,
      "Run $build-plugin:item-2.\n" +
        "Use the $build-plugin:demo-reviewer skill to: check the output\n" +
        `Helper lives at ${rootExpression}/skills/demo:run/scripts/run.sh.\n` +
        "Ask the user directly in chat to confirm.\n",
    );
    assert.equal(
      await readText(
        path.join(built.pluginRoot, "shared", "demo", "references", "notes.md"),
      ),
      notes,
    );
    assert.equal(
      await pathExists(
        path.join(skillsRoot, "demo:run", "references", "sources-snapshot"),
      ),
      false,
      "fetched source snapshots never ship",
    );
    assert.equal(
      await readText(path.join(skillsRoot, "demo:run", "scripts", "run.sh")),
      "#!/bin/sh\necho run\n",
    );
    for (const name of ["demo-reviewer", "demo-command"]) {
      const content = await readText(path.join(skillsRoot, name, "SKILL.md"));
      assert.ok(content.startsWith(`---\nname: ${name}\n`));
      assert.ok(
        content.includes(`${rootExpression}/scripts/collect-review-diff.sh`),
      );
      assert.equal(hasClaudePluginRootReference(content), false);
    }
    assert.match(
      await readText(path.join(skillsRoot, "item-2", "SKILL.md")),
      /Run the existing second item\./,
    );
    assert.match(
      await readText(path.join(skillsRoot, "item-3", "SKILL.md")),
      /Run the extra demo\./,
    );
    assert.match(
      await readText(path.join(skillsRoot, "item-4", "SKILL.md")),
      /Review it\./,
    );

    const executable = async (/** @type {string} */ relativePath) =>
      ((await fs.stat(path.join(built.pluginRoot, relativePath))).mode &
        0o111) !==
      0;
    assert.equal(await executable("scripts/collect-review-diff.sh"), true);
    assert.equal(
      await readText(
        path.join(built.pluginRoot, "scripts", "lib", "risk_classification.py"),
      ),
      '"""Shared classification."""\n',
    );
    for (const { entrypoint, description, usage } of [
      {
        entrypoint: path.join("scripts", "plan_archive.py"),
        description: /Read-only validation for trackbed:code:plan-to-pr intake/,
        usage: /^usage: plan_archive\.py /,
      },
      {
        entrypoint: path.join("scripts", "validate-archive-scope.py"),
        description:
          /Read-only archive classification, provenance and scope facts/,
        usage: /^usage: validate-archive-scope\.py /,
      },
    ]) {
      const help = execFileSync(
        "python3",
        [path.join(built.pluginRoot, entrypoint), "--help"],
        {
          encoding: "utf8",
        },
      );
      assert.match(help, description);
      assert.match(help, usage);
    }
    assert.equal(await executable("scripts/dev-server/detect-url.sh"), true);
    assert.equal(await executable("scripts/lib/shared.sh"), false);
    assert.equal(
      await pathExists(path.join(built.pluginRoot, "hooks")),
      false,
      "a plugin without hooks ships no hook directory",
    );
  });
});

test("skill folders listed as command paths do not become commands", async () => {
  await withTempDir(async (root) => {
    const pluginRoot = path.join(root, "demo-plugin");
    await writeFile(
      path.join(pluginRoot, ".claude-plugin", "plugin.json"),
      JSON.stringify({
        commands: ["./commands", "./skills"],
        name: "demo-plugin",
        version: "1.0.0",
      }),
    );
    await writeFile(
      path.join(pluginRoot, "commands", "check.md"),
      "---\ndescription: Checks.\n---\nCheck.\n",
    );
    await writeFile(
      path.join(pluginRoot, "skills", "review", "SKILL.md"),
      "---\ndescription: Reviews.\n---\nReview.\n",
    );

    const bundle = convertClaudeToCodex(await loadClaudePlugin(pluginRoot), {
      sharedRuntime: { directories: [], files: [] },
    });

    assert.deepEqual(
      bundle.skillDirs.map((skill) => skill.name),
      ["review"],
    );
    assert.deepEqual(
      bundle.generatedSkills.map((skill) => skill.name),
      ["check"],
    );
  });
});

test("build leaves README summaries out of skills and agent skills", async () => {
  await withTempDir(async (root) => {
    const pluginRoot = path.join(root, "summary-plugin");
    await writeJson(path.join(pluginRoot, ".claude-plugin", "plugin.json"), {
      name: "summary-plugin",
      version: "1.0.0",
    });
    await writeFile(
      path.join(pluginRoot, "skills", "summarized", "SKILL.md"),
      `---
name: summarized
description: Routes summarized work.
trackbed-summary: "Shown to people: README only."
disable-model-invocation: false
user-invocable: true
---
Skill body.
`,
    );
    await writeFile(
      path.join(pluginRoot, "agents", "reviewer.md"),
      `---
name: reviewer
description: Reviews changes.
trackbed-summary: "Shown to people: README only."
---
Review changes.
`,
    );

    const outputRoot = path.join(root, "out");
    const bundle = convertClaudeToCodex(await loadClaudePlugin(pluginRoot));
    await buildCodexMarketplace(outputRoot, {
      ...bundle,
      sharedScriptDirs: [],
      sharedScriptFiles: [],
    });

    const skills = (await fs.readdir(outputRoot, { recursive: true })).filter(
      (file) => path.basename(file) === "SKILL.md",
    );
    assert.equal(skills.length, 2, "expected a skill and an agent skill");
    for (const file of skills) {
      const content = await fs.readFile(path.join(outputRoot, file), "utf8");
      assert.doesNotMatch(content, /trackbed-summary|README only/, file);
    }
  });
});

test("build marks manual-only skills and commands explicit-only for Codex", async () => {
  await withTempDir(async (root) => {
    const pluginRoot = path.join(root, "plugin");
    await writeJson(path.join(pluginRoot, ".claude-plugin", "plugin.json"), {
      name: "policy-plugin",
      version: "1.0.0",
    });
    const writeSkill = (
      /** @type {string} */ name,
      /** @type {string} */ disableModelInvocation,
    ) =>
      writeFile(
        path.join(pluginRoot, "skills", name, "SKILL.md"),
        [
          "---",
          `name: ${name}`,
          "description: Demo skill.",
          `disable-model-invocation: ${disableModelInvocation}`,
          "user-invocable: true",
          "---",
          "Body.",
          "",
        ].join("\n"),
      );
    await writeSkill("kramme:demo:manual", "true");
    await writeSkill("kramme:demo:auto", "false");
    await writeFile(
      path.join(pluginRoot, "commands", "manual-command.md"),
      "---\nname: Manual Command\ndescription: Runs by hand.\ndisable-model-invocation: true\n---\nRun it.\n",
    );
    await writeFile(
      path.join(pluginRoot, "commands", "auto-command.md"),
      "---\nname: Auto Command\ndescription: Runs on request.\n---\nRun it.\n",
    );
    await writeFile(
      path.join(pluginRoot, "agents", "demo-reviewer.md"),
      "---\nname: Demo Reviewer\ndescription: Reviews demos.\n---\nReview the demo.\n",
    );

    const bundle = convertClaudeToCodex(await loadClaudePlugin(pluginRoot), {
      sharedRuntime: { directories: [], files: [] },
    });
    const explicitOnly = [
      ...bundle.skillDirs,
      ...bundle.generatedSkills,
      ...bundle.agentSkills,
    ]
      .filter((skill) => skill.allowImplicitInvocation === false)
      .map((skill) => skill.name)
      .sort();
    assert.deepEqual(explicitOnly, ["kramme:demo:manual", "manual-command"]);

    const built = await buildCodexMarketplace(
      path.join(root, "marketplace"),
      bundle,
    );
    assert.equal(built.skillCount, 5, "policy files are not counted as skills");
    const skillsRoot = path.join(built.pluginRoot, "skills");
    for (const name of explicitOnly) {
      assert.equal(
        await readText(path.join(skillsRoot, name, "agents", "openai.yaml")),
        "policy:\n  allow_implicit_invocation: false\n",
        name,
      );
    }
    for (const name of ["kramme:demo:auto", "auto-command", "demo-reviewer"]) {
      assert.equal(
        await pathExists(path.join(skillsRoot, name, "SKILL.md")),
        true,
        name,
      );
      assert.equal(
        await pathExists(path.join(skillsRoot, name, "agents")),
        false,
        name,
      );
    }
    assert.match(
      await readText(path.join(skillsRoot, "kramme:demo:manual", "SKILL.md")),
      /^disable-model-invocation: true$/m,
      "the Claude frontmatter key is still preserved",
    );
  });
});

test("build refuses non-empty output roots and duplicate skill names", async () => {
  await withTempDir(async (root) => {
    const occupied = path.join(root, "occupied");
    await writeFile(path.join(occupied, "keep.txt"), "user file\n");
    await assert.rejects(
      buildCodexMarketplace(occupied, emptyCodexBundle()),
      /is not empty/,
    );
    assert.equal(
      await readText(path.join(occupied, "keep.txt")),
      "user file\n",
    );

    const sourceDir = path.join(root, "source-skill");
    await writeFile(path.join(sourceDir, "SKILL.md"), "source\n");
    await assert.rejects(
      buildCodexMarketplace(
        path.join(root, "duplicate"),
        emptyCodexBundle({
          generatedSkills: [
            { kind: "generated", content: "generated", name: "same-name" },
          ],
          skillDirs: [
            {
              kind: "source",
              body: "copied",
              frontmatter: {},
              name: "same-name",
              sourceDir,
            },
          ],
        }),
      ),
      /Duplicate Codex skill name: same-name/,
    );

    await assert.rejects(
      buildCodexMarketplace(
        path.join(root, "escape"),
        emptyCodexBundle({
          generatedSkills: [
            { kind: "generated", content: "generated", name: "../escape" },
          ],
        }),
      ),
      /Invalid skill name/,
    );

    const empty = path.join(root, "empty");
    await fs.mkdir(empty);
    const built = await buildCodexMarketplace(
      empty,
      emptyCodexBundle({
        codexPlugin: fixtureCodexPluginPackage({ name: "empty-plugin" }),
      }),
    );
    assert.equal(built.skillCount, 0);
    assert.equal(
      await pathExists(path.join(built.pluginRoot, "skills")),
      true,
      "the manifest points at ./skills/, so the directory always exists",
    );
  });
});

test("release check rejects invocation drift in a staged plugin", async () => {
  const {
    checkInvocation,
  } = require("../../scripts/convert-plugin/check-invocation");
  await withTempDir(async (root) => {
    const components = {
      "commands/local.md": { frontmatter: { name: "kit:local" } },
      "skills/kit:write/SKILL.md": {
        frontmatter: {
          name: "kit:write",
          "user-invocable": true,
          "disable-model-invocation": "true",
        },
      },
      "skills/kit:read/SKILL.md": {
        frontmatter: {
          name: "kit:read",
          "user-invocable": false,
          "disable-model-invocation": false,
        },
      },
      "skills/kit:local/SKILL.md": {
        frontmatter: {
          name: "kit:local",
          "trackbed-platforms": ["claude-code"],
        },
      },
      "agents/reviewer.md": { frontmatter: { name: "reviewer" } },
      "commands/legacy.md": {
        frontmatter: {
          name: "Legacy Command",
          "disable-model-invocation": true,
        },
      },
    };
    await writeJson(path.join(root, ".codex-plugin/plugin.json"), {
      name: "trackbed",
      skills: "./skills/",
    });
    /** @param {string} name */
    const folder = (name) => path.join(root, "skills", name);
    const policy = path.join(folder("kit:write"), "agents/openai.yaml");
    const deny = "policy:\n  allow_implicit_invocation: false\n";
    const workflow = path.join(folder("kit:write"), "SKILL.md");
    const markdown =
      "---\ndescription: Test skill\nname: kit:write\nuser-invocable: true\ndisable-model-invocation: true\n---\n";
    await writeFile(workflow, markdown);
    await writeFile(
      path.join(folder("kit:read"), "SKILL.md"),
      "---\ndescription: Test skill\nname: kit:read\nuser-invocable: false\ndisable-model-invocation: false\n---\n",
    );
    await writeFile(
      path.join(folder("reviewer"), "SKILL.md"),
      "---\ndescription: Test skill\nname: reviewer\n---\n",
    );
    await writeFile(
      path.join(folder("legacy-command"), "SKILL.md"),
      markdown.replace("kit:write", "legacy-command"),
    );
    const check = () => checkInvocation(root, components);
    await writeFile(policy, deny);
    await assert.rejects(check, /legacy-command.*openai.yaml/);
    await writeFile(
      path.join(folder("legacy-command"), "agents/openai.yaml"),
      deny,
    );
    await check();
    for (const replacement of [
      "",
      'description: "  "\n',
      "description: false\n",
    ]) {
      await writeFile(
        workflow,
        markdown.replace("description: Test skill\n", replacement),
      );
      await assert.rejects(check, /expected a nonblank description/);
    }
    await writeFile(workflow, markdown);
    await fs.unlink(policy);
    await assert.rejects(check, /kit:write.*openai.yaml/);
    for (const invalid of [
      deny.replace("false", "true"),
      deny.replace("false", '"false"'),
      deny + "interface: invalid\n",
      deny + deny,
      "policy: [",
      "policy: {}",
    ]) {
      await writeFile(policy, invalid);
      await assert.rejects(check, /kit:write.*openai.yaml/);
    }
    await writeFile(policy, deny);
    await writeFile(
      workflow,
      markdown.replace("kit:write", "trackbed:kit:write"),
    );
    await assert.rejects(check, /expected name kit:write/);
    await writeFile(
      workflow,
      markdown.replace("user-invocable: true", "user-invocable: false"),
    );
    await assert.rejects(check, /expected user-invocable true/);
    await writeFile(
      workflow,
      markdown.replace(
        "disable-model-invocation: true",
        "disable-model-invocation: false",
      ),
    );
    await assert.rejects(check, /expected disable-model-invocation true/);
    await writeFile(workflow, markdown);
    await fs.rename(folder("kit:write"), folder("renamed"));
    await assert.rejects(check, /Unexpected Codex skill folder: renamed/);
    await fs.rename(folder("renamed"), folder("kit:write"));
    await writeFile(path.join(folder("kit:read"), "agents/openai.yaml"), deny);
    await assert.rejects(
      check,
      /kit:read.*expected allow_implicit_invocation unset/,
    );
  });
});
