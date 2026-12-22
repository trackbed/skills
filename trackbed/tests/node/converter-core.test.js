"use strict";

const assert = require("node:assert/strict");
const { spawnSync } = require("node:child_process");
const fs = require("fs/promises");
const path = require("path");
const test = require("node:test");

const {
  parseAskUserQuestionBlock,
} = require("../../scripts/convert-plugin/ask-user-question-parser");

const {
  CODEX_PHRASE_REPAIRS,
  convertClaudeToCodex,
  transformContentForCodex,
} = require("../../scripts/convert-plugin/codex-transformer");

const {
  codexName,
  formatFrontmatter,
  normalizeName,
  sanitizeDescription,
} = require("../../scripts/convert-plugin/frontmatter");

const {
  readJson: readConverterJson,
  readJsonObject,
  pathExists: converterPathExists,
} = require("../../scripts/convert-plugin/filesystem");

const {
  FRONTMATTER_MANIFEST_PATH,
} = require("../../scripts/convert-plugin/frontmatter-manifest");

const {
  loadClaudePlugin,
  normalizeFrontmatterField,
  resolvePluginInput,
  skillFrontmatterTypeErrors,
} = require("../../scripts/convert-plugin/loader");

const { skillContracts } = require("../../scripts/schemas/skill-contracts");

const {
  decodeFrontmatter,
  listRelativeFiles,
  parseGeneratedSkill,
  withTempDir,
  writeJson,
  createFixturePlugin,
  writeFile,
  readText,
  assertFilesystemError,
} = require("./converter-test-helpers");

const NON_OBJECT_JSON_CASES = [
  { kind: "null", source: "null", value: null },
  { kind: "array", source: "[]", value: [] },
  { kind: "number", source: "42", value: 42 },
];

test("filesystem keeps generic JSON reads and validates object reads", async () => {
  await withTempDir(async (root) => {
    for (const testCase of NON_OBJECT_JSON_CASES) {
      const file = path.join(root, `${testCase.kind}.json`);
      await writeFile(file, `${testCase.source}\n`);

      assert.deepEqual(await readConverterJson(file), testCase.value);
      await assert.rejects(readJsonObject(file, "Fixture config"), (error) => {
        assertJsonObjectBoundaryError(
          error,
          file,
          "Fixture config",
          testCase.kind,
        );
        return true;
      });
    }
  });
});

test("loader rejects non-object plugin manifests at the file boundary", async () => {
  for (const testCase of NON_OBJECT_JSON_CASES) {
    await withTempDir(async (root) => {
      const pluginRoot = path.join(root, "invalid-manifest-plugin");
      const manifestPath = path.join(
        pluginRoot,
        ".claude-plugin",
        "plugin.json",
      );
      await writeFile(manifestPath, `${testCase.source}\n`);

      await assert.rejects(loadClaudePlugin(pluginRoot), (error) => {
        assertJsonObjectBoundaryError(
          error,
          manifestPath,
          "Plugin manifest",
          testCase.kind,
        );
        return true;
      });
    });
  }
});

test("loader rejects non-object marketplace manifests at the file boundary", async () => {
  for (const testCase of NON_OBJECT_JSON_CASES) {
    await withTempDir(async (root) => {
      const marketplacePath = path.join(
        root,
        ".claude-plugin",
        "marketplace.json",
      );
      await writeFile(marketplacePath, `${testCase.source}\n`);
      const previousCwd = process.cwd();
      process.chdir(root);
      try {
        await assert.rejects(resolvePluginInput("fixture-plugin"), (error) => {
          assertJsonObjectBoundaryError(
            error,
            marketplacePath,
            "Marketplace manifest",
            testCase.kind,
          );
          return true;
        });
      } finally {
        process.chdir(previousCwd);
      }
    });
  }
});

test("loader rejects non-string marketplace plugin sources", async () => {
  await withTempDir(async (root) => {
    const marketplacePath = path.join(
      root,
      ".claude-plugin",
      "marketplace.json",
    );
    await writeJson(marketplacePath, {
      plugins: [{ name: "fixture-plugin", source: null }],
    });
    const previousCwd = process.cwd();
    process.chdir(root);
    try {
      await assert.rejects(
        resolvePluginInput("fixture-plugin"),
        new RegExp(
          `${escapeRegExp(marketplacePath)}: marketplace plugin "fixture-plugin" source must be a string`,
        ),
      );
    } finally {
      process.chdir(previousCwd);
    }
  });
});

test("loader rejects invalid manifest component path lists", async () => {
  const invalidComponentPaths = [
    { field: "agents", value: 42 },
    { field: "commands", value: ["commands", null] },
    { field: "skills", value: { path: "skills" } },
  ];
  for (const { field, value } of invalidComponentPaths) {
    await withTempDir(async (root) => {
      const pluginRoot = path.join(root, `invalid-${field}-paths-plugin`);
      await writeJson(path.join(pluginRoot, ".claude-plugin", "plugin.json"), {
        agents: [],
        commands: [],
        name: `invalid-${field}-paths-plugin`,
        skills: [],
        version: "1.0.0",
        [field]: value,
      });

      await assert.rejects(
        loadClaudePlugin(pluginRoot),
        new RegExp(
          `Plugin manifest ${field} field must be a string or an array of strings`,
        ),
      );
    });
  }
});

test("loader rejects non-object hooks and MCP config files", async () => {
  for (const testCase of NON_OBJECT_JSON_CASES) {
    for (const boundary of [
      { label: "Hooks config", relativePath: path.join("hooks", "hooks.json") },
      { label: "MCP config", relativePath: ".mcp.json" },
    ]) {
      await withTempDir(async (root) => {
        const pluginRoot = path.join(root, "invalid-config-plugin");
        await createFixturePlugin(pluginRoot, "invalid-config-plugin");
        const configPath = path.join(pluginRoot, boundary.relativePath);
        await writeFile(configPath, `${testCase.source}\n`);

        await assert.rejects(loadClaudePlugin(pluginRoot), (error) => {
          assertJsonObjectBoundaryError(
            error,
            configPath,
            boundary.label,
            testCase.kind,
          );
          return true;
        });
      });
    }
  }
});

test("loader validates MCP server field types", async () => {
  const invalidConfigs = [
    {
      config: { demo: null },
      message: 'MCP config server "demo" must be a JSON object',
    },
    {
      config: { demo: { args: "--stdio" } },
      message:
        'MCP config server "demo" field "args" must be an array of strings',
    },
    {
      config: { demo: { env: { PORT: 3000 } } },
      message: 'MCP config server "demo" field "env.PORT" must be a string',
    },
  ];

  for (const { config, message } of invalidConfigs) {
    await withTempDir(async (root) => {
      const pluginRoot = path.join(root, "invalid-mcp-server-plugin");
      await createFixturePlugin(pluginRoot, "invalid-mcp-server-plugin");
      const configPath = path.join(pluginRoot, ".mcp.json");
      await writeJson(configPath, config);

      await assert.rejects(
        loadClaudePlugin(pluginRoot),
        new RegExp(`${escapeRegExp(configPath)}: ${escapeRegExp(message)}`),
      );
    });
  }
});

test("loader preserves special MCP server and string-map keys", async () => {
  await withTempDir(async (root) => {
    const pluginRoot = path.join(root, "special-mcp-key-plugin");
    await createFixturePlugin(pluginRoot, "special-mcp-key-plugin");
    const configPath = path.join(pluginRoot, ".mcp.json");
    await writeJson(
      configPath,
      JSON.parse(
        '{"__proto__":{"command":"demo","env":{"__proto__":"env-value"},"headers":{"__proto__":"header-value"}}}',
      ),
    );

    const plugin = await loadClaudePlugin(pluginRoot);

    assert.deepEqual(Object.keys(plugin.mcpServers ?? {}), ["__proto__"]);
    const server = plugin.mcpServers?.__proto__;
    assert.equal(server?.command, "demo");
    assert.equal(server?.env?.__proto__, "env-value");
    assert.equal(server?.headers?.__proto__, "header-value");
    assert.equal(Object.hasOwn(server?.env ?? {}, "__proto__"), true);
    assert.equal(Object.hasOwn(server?.headers ?? {}, "__proto__"), true);
  });
});

test("loader rejects non-object nested hooks maps", async () => {
  for (const testCase of NON_OBJECT_JSON_CASES) {
    await withTempDir(async (root) => {
      const pluginRoot = path.join(root, "invalid-hooks-map-plugin");
      await createFixturePlugin(pluginRoot, "invalid-hooks-map-plugin");
      const configPath = path.join(pluginRoot, "hooks", "hooks.json");
      await writeJson(configPath, { hooks: testCase.value });

      await assert.rejects(loadClaudePlugin(pluginRoot), (error) => {
        assertJsonObjectBoundaryError(
          error,
          configPath,
          'Hooks config field "hooks"',
          testCase.kind,
        );
        return true;
      });
    });
  }
});

test("loader rejects non-object inline config with manifest path context", async () => {
  for (const boundary of [
    { field: "hooks", label: "Plugin manifest hooks field" },
    { field: "mcpServers", label: "Plugin manifest mcpServers field" },
  ]) {
    await withTempDir(async (root) => {
      const pluginRoot = path.join(root, "invalid-inline-config-plugin");
      const manifestPath = path.join(
        pluginRoot,
        ".claude-plugin",
        "plugin.json",
      );
      await writeJson(manifestPath, {
        agents: [],
        commands: [],
        name: "invalid-inline-config-plugin",
        skills: [],
        version: "1.0.0",
        [boundary.field]: 42,
      });

      await assert.rejects(loadClaudePlugin(pluginRoot), (error) => {
        assertJsonObjectBoundaryError(
          error,
          manifestPath,
          boundary.label,
          "number",
        );
        return true;
      });
    });
  }
});

test("frontmatter manifest decodes and the frontmatter module formats converter metadata", async () => {
  const [parsed, bracketHint] = await decodeFrontmatter([
    `---
name: Demo Skill
description: |
  First line
  Usage: keep exactly
  second line
argument-hint: [aspects] [--base <branch>]
summary: [experimental] Capture local behavior: screenshots, terminal output
allowed-tools:
  - Read
  - Edit(src/**)
examples:
  - Capture: screenshots
user-invocable: true
---
Body`,
    `---
name: Demo Skill
argument-hint: [path]
disable-model-invocation: { true|false }
---
Body`,
  ]);

  assert.deepEqual(parsed["allowed-tools"], ["Read", "Edit(src/**)"]);
  assert.deepEqual(parsed.examples, ["Capture: screenshots"]);
  assert.equal(
    parsed.description,
    "First line\nUsage: keep exactly\nsecond line",
  );
  assert.equal(
    parsed.summary,
    "[experimental] Capture local behavior: screenshots, terminal output",
  );
  assert.equal(parsed["argument-hint"], "[aspects] [--base <branch>]");
  assert.equal(parsed["user-invocable"], true);
  assert.equal(normalizeName("Kramme: Demo/Skill!"), "kramme-demo-skill");
  assert.equal(codexName("Demo Skill!"), "demo-skill");
  assert.equal(sanitizeDescription(" First\n\nSecond "), "First Second");

  assert.equal(bracketHint["argument-hint"], "[path]");
  assert.equal(bracketHint["disable-model-invocation"], "{ true|false }");

  const formatted = formatFrontmatter(
    {
      name: "demo-skill",
      "argument-hint": bracketHint["argument-hint"],
      "allowed-tools": ["Read", "Edit(src/**)"],
      metadata: { owner: "platform" },
      "user-invocable": true,
    },
    "Body",
  );
  assert.match(formatted, /argument-hint: "\[path\]"/);
  assert.match(
    formatted,
    /allowed-tools:\n {2}- Read\n {2}- Edit\(src\/\*\*\)/,
  );
  assert.match(formatted, /metadata:\n {2}owner: platform/);
  assert.match(formatted, /user-invocable: true/);
});

test("frontmatter manifest decodes supported YAML shapes and marks nested mappings", async () => {
  const [parsed] = await decodeFrontmatter([
    `---
name: "Quoted Skill"
description: >
  First line
  second line
enabled: false
attempts: 3
ratio: -2.5
empty: null
fallback: ~
tags: [alpha, "beta:two", false, 2]
allowed-tools:
  - Read
  - Edit(src/**)
metadata:
  owner: platform
  channels:
    - cli
    - codex
examples:
  - name: Capture
    description: Capture local behavior: screenshots
  - name: Replay
    description: Replay terminal output
---

Body line one
---
Body line two`,
  ]);

  assert.equal(parsed.name, "Quoted Skill");
  assert.equal(parsed.description, "First line second line");
  assert.equal(parsed.enabled, false);
  assert.equal(parsed.attempts, 3);
  assert.equal(parsed.ratio, -2.5);
  assert.equal(parsed.empty, null);
  assert.equal(parsed.fallback, null);
  assert.deepEqual(parsed.tags, ["alpha", "beta:two", false, 2]);
  assert.deepEqual(parsed["allowed-tools"], ["Read", "Edit(src/**)"]);
  // The linter's parser reads no nested block mapping: a field holding one
  // decodes as null and a sequence item holding one as an empty object.
  assert.equal(parsed.metadata, null);
  assert.deepEqual(parsed.examples, [{}, {}]);
  assert.equal(Object.hasOwn(parsed, "owner"), false);
});

test("ask user question parser reads structured prompt blocks", () => {
  const parsed = parseAskUserQuestionBlock(`
AskUserQuestion
header: "Release scope"
question: |
  Which release scopes should this include?
  Choose every applicable area.
multiSelect: "true"
options:
  - label: "Converter"
    description: "Converter behavior and tests"
  - (freeform) Something else
`);

  assert.deepEqual(parsed, {
    header: "Release scope",
    question:
      "Which release scopes should this include?\nChoose every applicable area.",
    multiSelect: true,
    options: [
      {
        label: "Converter",
        description: "Converter behavior and tests",
      },
      {
        label: "Something else",
        description: "",
      },
    ],
  });

  const folded = parseAskUserQuestionBlock(`
question: >
  Pick the route
  for this plan.
options: []
`);
  assert.ok(folded);
  assert.equal(folded.question, "Pick the route for this plan.");
  assert.equal(parseAskUserQuestionBlock("plain markdown"), null);
});

test("transformer rewrites task calls, references, and AskUserQuestion guidance", () => {
  const knownCommands = new Set(["trackbed:pr:create", "demo-command"]);
  const knownAgentSkills = new Map([
    ["kramme:reviewer", "kramme:reviewer"],
    ["support-reviewer", "support-reviewer"],
  ]);
  const input = [
    "Task support-reviewer(review this parser)",
    "Run /trackbed:pr:create, then /unknown, and keep /usr/bin.",
    "Ask @support-reviewer to inspect the output.",
    "Use `agents/kramme:reviewer.md` and [reviewer](agents/kramme:reviewer.md).",
    "1. Ask for the issue ID:",
    "   ````yaml",
    '   header: "Linear issue"',
    '   question: "Enter the Linear issue ID (e.g., WAN-521):"',
    "   options: []",
    "   ````",
    "### Using AskUserQuestion Correctly",
    "",
    "The AskUserQuestion tool requires **2-4 predefined options** per question.",
    'Users can always select "Other" to provide free-text input.',
    "- `header`: Short label",
    "- `question`: The full question text",
    "- `multiSelect`: Set `true` when choices aren't mutually exclusive",
  ].join("\n");

  const output = transformContentForCodex(input, {
    knownCommands,
    knownAgentSkills,
  });

  assert.match(
    output,
    /Use the \$support-reviewer skill to: review this parser/,
  );
  assert.match(
    output,
    /Run \$trackbed:pr:create, then \/unknown, and keep \/usr\/bin\./,
  );
  assert.match(output, /Ask \$support-reviewer skill to inspect the output\./);
  assert.match(
    output,
    /Use \$kramme:reviewer skill and \$kramme:reviewer skill\./,
  );
  assert.match(
    output,
    /1\. Ask for the issue ID:\n {3}Ask the user directly in chat:\n {3}Question label: Linear issue\n {3}Question: Enter the Linear issue ID \(e\.g\., WAN-521\):/,
  );
  assert.match(output, /^### Asking Questions in Codex$/m);
  assert.match(
    output,
    /When asking directly in chat, offer a small set of concrete options/,
  );
  assert.match(output, /Users can always ignore the suggested options/);
  assert.match(output, /- `Label`: Short label/);
  assert.match(output, /- `Question`: The full question text/);
  assert.match(output, /- `Multi-select`: Use this style only/);
  assert.doesNotMatch(output, /AskUserQuestion|````yaml/);
});

test("transformer preserves exhaustive question tooling in the canonical resource", async () => {
  const resource = path.join(
    __dirname,
    "..",
    "..",
    "skills",
    "linear:issue-define",
    "references",
    "auto-create.md",
  );
  const input = await readText(resource);
  const output = transformContentForCodex(input);

  assert.match(
    output,
    /Use `request_user_input` for every exhaustive round and adaptive follow-up when that tool is available in the active Codex mode\./,
  );
  assert.match(
    output,
    /Do not switch to plain chat while `request_user_input` is available\./,
  );
  assert.match(output, /one to three short questions/);
  assert.match(output, /automatically provided Other choice/);
  assert.match(
    output,
    /If `request_user_input` is unavailable, ask directly in chat/,
  );
  assert.doesNotMatch(output, /AskUserQuestion/);
});

test("transformer preserves skill-wide structured question tooling in issue-define", async () => {
  const resource = path.join(
    __dirname,
    "..",
    "..",
    "skills",
    "linear:issue-define",
    "SKILL.md",
  );
  const input = await readText(resource);
  const output = transformContentForCodex(input);

  assert.match(
    output,
    /Use `request_user_input` for every interview question, classification prompt, duplicate decision, and draft approval when that tool is available in the active Codex mode\./,
  );
  assert.match(
    output,
    /Do not switch to plain chat while `request_user_input` is available\./,
  );
  assert.match(
    output,
    /If `request_user_input` is unavailable, ask directly in chat/,
  );
  assert.match(output, /structured question tool/);
  assert.doesNotMatch(output, /AskUserQuestion|direct chat question/);
});

test("transformer rewrites Codex-supported team controls without changing code identifiers", () => {
  const input = [
    "Monitor task progress via TaskList.",
    "Monitor TaskList for completed tasks.",
    "Message them using SendMessage when findings overlap.",
    "function TaskList() { return <TaskFilters />; }",
  ].join("\n");

  const output = transformContentForCodex(input);

  assert.match(output, /Monitor task progress with list_agents\./);
  assert.match(
    output,
    /Monitor agent progress with list_agents for completed tasks\./,
  );
  assert.match(
    output,
    /Message them using send_message when findings overlap\./,
  );
  assert.match(output, /function TaskList\(\)/);
  assert.equal(transformContentForCodex(output), output);
});

test("codex phrase repairs never match raw source vocabulary", async () => {
  const corpusRoots = [
    path.join(__dirname, "..", "..", "skills"),
    path.join(__dirname, "..", "..", "agents"),
  ];
  const corpusFiles = (
    await Promise.all(
      corpusRoots.map(async (root) => {
        const relativeFiles = await listRelativeFiles(root);
        const markdownFiles = relativeFiles
          .filter((relative) => relative.endsWith(".md"))
          .map((relative) => path.join(root, relative));
        assert.ok(
          markdownFiles.length > 0,
          `expected markdown files under the raw source root ${root}`,
        );
        return markdownFiles;
      }),
    )
  ).flat();
  const corpus = (
    await Promise.all(corpusFiles.map((file) => readText(file)))
  ).join("\n");

  for (const [pattern] of CODEX_PHRASE_REPAIRS) {
    pattern.lastIndex = 0;
    assert.equal(
      pattern.test(corpus),
      false,
      `expected ${pattern} to match only substitution output, never raw source content`,
    );
  }
});

test("transformer produces coherent direct-chat instructions", () => {
  for (const [input, expected] of [
    [
      "Use the AskUserQuestion tool to ask users which option they prefer.",
      "Ask users directly in chat which option they prefer.",
    ],
    [
      "Then use the `AskUserQuestion` tool to ask the user about scope.",
      "Then ask the user directly in chat about scope.",
    ],
    [
      "Use AskUserQuestion to ask about scope.",
      "Ask the user directly in chat about scope.",
    ],
    [
      "Otherwise use AskUserQuestion with the remaining choices.",
      "Otherwise ask the user directly in chat with the remaining choices.",
    ],
  ]) {
    const output = transformContentForCodex(input);
    assert.equal(output, expected);
    assert.equal(transformContentForCodex(output), output);
  }
});

test("transformer preserves interview heading levels and option bullets", async () => {
  for (const level of [2, 3]) {
    const input = `${"#".repeat(level)} Using AskUserQuestion Correctly`;
    assert.equal(
      transformContentForCodex(input),
      `${"#".repeat(level)} Asking Questions in Codex`,
    );
  }
  const input = await readText(
    path.join(
      __dirname,
      "..",
      "..",
      "skills",
      "discovery:interview",
      "references",
      "question-dimensions.md",
    ),
  );
  const output = transformContentForCodex(input);
  assert.match(output, /^## Asking Questions in Codex$/m);
  assert.match(
    output,
    /^- `Suggested options`: 2-4 concise choices, each with a short label and a tradeoff explanation$/m,
  );
  assert.doesNotMatch(output, /`options`:|explains tradeoff/);
});

test("loader normalizes boolean fields", async () => {
  await withTempDir(async (root) => {
    const pluginRoot = path.join(root, "boolean-plugin");
    await createFixturePlugin(pluginRoot, "boolean-plugin");

    await writeSkillFile(
      pluginRoot,
      "quoted-hidden",
      `---
name: quoted-hidden
description: Quoted hidden skill
disable-model-invocation: "true"
user-invocable: "false"
---
Hidden body.
`,
    );
    await writeSkillFile(
      pluginRoot,
      "literal-hidden",
      `---
name: literal-hidden
description: Literal hidden skill
disable-model-invocation: true
user-invocable: false
---
Hidden body.
`,
    );
    await writeSkillFile(
      pluginRoot,
      "quoted-enabled",
      `---
name: quoted-enabled
description: Quoted enabled skill
disable-model-invocation: "false"
user-invocable: "true"
---
Enabled body.
`,
    );
    await writeSkillFile(
      pluginRoot,
      "literal-enabled",
      `---
name: literal-enabled
description: Literal enabled skill
disable-model-invocation: false
user-invocable: true
---
Enabled body.
`,
    );

    const plugin = await loadClaudePlugin(pluginRoot);
    const skills = Object.fromEntries(
      plugin.skills.map((skill) => [skill.name, skill]),
    );
    assert.equal(skills["quoted-hidden"].userInvocable, false);
    assert.equal(skills["literal-hidden"].userInvocable, false);
    assert.equal(skills["quoted-enabled"].userInvocable, true);
    assert.equal(skills["literal-enabled"].userInvocable, true);
    assert.equal(skills["quoted-hidden"].disableModelInvocation, true);
    assert.equal(skills["quoted-enabled"].disableModelInvocation, false);
  });

  const fields = skillContracts.skill_frontmatter.fields;
  for (const [field, contract] of Object.entries(fields)) {
    if (contract.type === "boolean") {
      assert.equal(normalizeFrontmatterField(field, "true"), true, field);
      assert.equal(normalizeFrontmatterField(field, "false"), false, field);
    } else {
      assert.equal(normalizeFrontmatterField(field, "true"), "true", field);
    }
  }
});

test("loader accepts every schema-declared primitive frontmatter type", async () => {
  await withTempDir(async (root) => {
    const pluginRoot = path.join(root, "typed-plugin");
    await createFixturePlugin(pluginRoot, "typed-plugin");
    await writeSkillFile(
      pluginRoot,
      "typed-skill",
      `---
name: typed-skill
description: Typed skill
argument-hint: "[target]"
disable-model-invocation: "false"
user-invocable: true
trackbed-platforms: [Claude-Code, "CODEX"]
---
Typed body.
`,
    );

    const plugin = await loadClaudePlugin(pluginRoot);
    assert.equal(plugin.skills[0].argumentHint, "[target]");
    assert.equal(plugin.skills[0].disableModelInvocation, false);
    assert.equal(plugin.skills[0].userInvocable, true);
    assert.deepEqual(plugin.skills[0].platforms, ["claude-code", "codex"]);
  });
});

test("loader validates agent descriptions and capabilities before conversion", async () => {
  const invalidAgents = [
    {
      expected: 'frontmatter field "capabilities" must be an array of strings',
      frontmatter: "capabilities: |\n  []",
    },
    ...[
      "name",
      "model",
      "color",
      "tools",
      "disallowedTools",
      "omitClaudeMd",
    ].map((field) => ({
      expected: `frontmatter field "${field}" must be`,
      frontmatter: `${field}:\n  bad: value`,
    })),
    {
      expected: 'frontmatter field "description" must be a string',
      frontmatter: `description:
  nested: value`,
    },
    {
      expected: 'frontmatter field "capabilities" must be an array of strings',
      frontmatter: `description: Reviews changes.
capabilities: Read`,
    },
    {
      expected: 'frontmatter field "capabilities" must be an array of strings',
      frontmatter: `description: Reviews changes.
capabilities:
  - Read
  - target:
      name: Write`,
    },
  ];

  for (const [index, invalidAgent] of invalidAgents.entries()) {
    await withTempDir(async (root) => {
      const pluginRoot = path.join(root, `invalid-agent-plugin-${index}`);
      await createFixturePlugin(pluginRoot, `invalid-agent-plugin-${index}`);
      const agentPath = path.join(pluginRoot, "agents", "reviewer.md");
      await writeFile(
        agentPath,
        `---
${invalidAgent.frontmatter.startsWith("name:") ? "" : "name: reviewer"}
${invalidAgent.frontmatter}
---
Review changes.
`,
      );

      await assert.rejects(loadClaudePlugin(pluginRoot), (error) => {
        assert.ok(error instanceof Error);
        assert.ok(error.message.includes(agentPath));
        assert.match(error.message, new RegExp(invalidAgent.expected));
        return true;
      });
    });
  }

  await withTempDir(async (root) => {
    const pluginRoot = path.join(root, "valid-agent-plugin");
    await createFixturePlugin(pluginRoot, "valid-agent-plugin");
    await writeFile(
      path.join(pluginRoot, "agents", "reviewer.md"),
      `---
name: reviewer
description: Reviews changes.
capabilities:
  - Read
  - Write
---
Review changes.
`,
    );

    const plugin = await loadClaudePlugin(pluginRoot);
    const bundle = convertClaudeToCodex(plugin);
    assert.match(
      bundle.agentSkills[0].content,
      /description: Reviews changes\./,
    );
    assert.match(
      bundle.agentSkills[0].content,
      /## Capabilities\n- Read\n- Write/,
    );
  });
});

test("loader accepts legacy numeric strings and escaped quotes", async () => {
  await withTempDir(async (root) => {
    const pluginRoot = path.join(root, "legacy-scalars-plugin");
    await createFixturePlugin(pluginRoot, "legacy-scalars-plugin");
    await writeSkillFile(
      pluginRoot,
      "legacy-scalars-skill",
      String.raw`---
name: +1
description: 1e3
disable-model-invocation: false
user-invocable: true
trackbed-platforms:
  - -1e2
  - "claude\",code"
---
Typed body.
`,
    );

    const plugin = await loadClaudePlugin(pluginRoot);
    assert.equal(plugin.skills[0].name, "+1");
    assert.equal(plugin.skills[0].description, "1e3");
    assert.deepEqual(plugin.skills[0].platforms, ["-1e2", 'claude",code']);
  });
});

test("loader rejects decoded-empty and nested block array values", async () => {
  const invalidFrontmatter = [
    String.raw`description: "\n"`,
    `description: Typed skill
trackbed-platforms:
  - target:
      name: codex`,
    `description: Typed skill
trackbed-platforms:
  - |`,
  ];

  for (const fields of invalidFrontmatter) {
    await withTempDir(async (root) => {
      const pluginRoot = path.join(root, "invalid-block-plugin");
      await createFixturePlugin(pluginRoot, "invalid-block-plugin");
      await writeSkillFile(
        pluginRoot,
        "invalid-block-skill",
        `---
name: invalid-block-skill
${fields}
disable-model-invocation: false
user-invocable: true
---
Typed body.
`,
      );

      await assert.rejects(loadClaudePlugin(pluginRoot), /must be a/);
    });
  }
});

test("loader rejects invalid schema-declared primitive frontmatter types", async () => {
  const cases = [
    ["name", "false", "non-empty string"],
    ["description", "", "non-empty string"],
    ["argument-hint", "false", "non-empty string"],
    ["disable-model-invocation", "maybe", "boolean"],
    ["user-invocable", "0", "boolean"],
    ["trackbed-platforms", "codex", "non-empty array of non-empty strings"],
  ];

  for (const [field, value, expectedType] of cases) {
    await withTempDir(async (root) => {
      const pluginRoot = path.join(root, "invalid-plugin");
      await createFixturePlugin(pluginRoot, "invalid-plugin");
      /** @type {Record<string, string>} */
      const fields = {
        name: "typed-skill",
        description: "Typed skill",
        "argument-hint": '"[target]"',
        "disable-model-invocation": "false",
        "user-invocable": "true",
        "trackbed-platforms": "[claude-code, codex]",
      };
      fields[field] = value;
      const frontmatter = Object.entries(fields)
        .map(([key, entry]) => `${key}: ${entry}`)
        .join("\n");
      await writeSkillFile(
        pluginRoot,
        "typed-skill",
        `---\n${frontmatter}\n---\nTyped body.\n`,
      );

      await assert.rejects(loadClaudePlugin(pluginRoot), (error) => {
        assert.ok(error instanceof Error);
        assert.match(error.message, /skills[/\\]typed-skill[/\\]SKILL\.md/);
        assert.match(error.message, new RegExp(`frontmatter field "${field}"`));
        assert.match(error.message, new RegExp(`must be a ${expectedType}`));
        return true;
      });
    });
  }
});

test("loader frontmatter type verdicts match the shared converter oracle", async () => {
  const fixturePath = path.join(
    __dirname,
    "..",
    "fixtures",
    "frontmatter-type-cases.json",
  );
  const { cases } = JSON.parse(await fs.readFile(fixturePath, "utf8"));
  assert.ok(cases.length > 0, "expected shared frontmatter fixtures");

  const decoded = await decodeFrontmatter(
    cases.map((/** @type {{ text: string }} */ testCase) => testCase.text),
  );
  for (const [index, testCase] of cases.entries()) {
    const fields = skillFrontmatterTypeErrors(decoded[index])
      .map((error) => error.field)
      .sort();
    assert.deepEqual(
      fields,
      [...testCase.invalidFields].sort(),
      `frontmatter type verdict drifted for fixture: ${testCase.name}`,
    );
  }
});

test("conversion preserves skill and generated command frontmatter contracts", () => {
  const bundle = convertClaudeToCodex({
    agents: [],
    commands: [
      {
        allowedTools: ["Read", "Edit(src/**)"],
        body: "Use /kramme:demo-command.",
        description: "Demo command",
        disableModelInvocation: true,
        name: "kramme:demo-command",
        sourcePath: "/plugin/commands/demo-command.md",
      },
    ],
    manifest: { name: "contract-plugin", version: "1.0.0" },
    root: "/plugin",
    skills: [
      {
        allowedTools: ["Read", "Edit(src/**)"],
        body: "Use /kramme:demo-command.",
        description: "Demo skill",
        disableModelInvocation: false,
        name: "demo-skill",
        platforms: ["codex"],
        sourceDir: "/plugin/skills/demo",
        userInvocable: true,
      },
    ],
  });

  const skill = parseGeneratedSkill(
    bundle.rewriteMarkdown(bundle.skillDirs[0]),
  ).data;
  assert.equal(skill.name, "demo-skill");
  assert.deepEqual(skill["allowed-tools"], ["Read", "Edit(src/**)"]);
  assert.equal(skill["disable-model-invocation"], false);
  assert.equal(skill["user-invocable"], true);
  assert.deepEqual(skill["trackbed-platforms"], ["codex"]);

  const generated = parseGeneratedSkill(bundle.generatedSkills[0].content).data;
  assert.equal(generated.name, "kramme:demo-command");
  assert.deepEqual(generated["allowed-tools"], ["Read", "Edit(src/**)"]);
  assert.equal(generated["disable-model-invocation"], true);
  assert.equal(generated["user-invocable"], true);
});

test("converter path checks treat only ENOENT as absence", async () => {
  await withTempDir(async (root) => {
    const missingPath = path.join(root, "missing");
    assert.equal(await converterPathExists(missingPath), false);

    const originalAccess = fs.access;
    const accessError = Object.assign(new Error("permission denied"), {
      code: "EACCES",
    });
    fs.access = async () => {
      throw accessError;
    };
    try {
      await assert.rejects(
        () => converterPathExists(missingPath),
        (error) => {
          assertFilesystemError(error, {
            cause: accessError,
            code: "EACCES",
            message: /Failed to check path/,
            path: missingPath,
          });
          return true;
        },
      );
    } finally {
      fs.access = originalAccess;
    }
  });
});

test("transformer filters non-codex skills and paired commands before conversion", () => {
  const bundle = convertClaudeToCodex({
    agents: [],
    commands: [
      {
        body: "Should not be generated.",
        name: "Claude Only",
        sourcePath: "/plugin/commands/claude-only.md",
      },
      {
        body: "Run /demo-plugin:codex-tool before finishing.",
        name: "Extra Command",
        sourcePath: "/plugin/commands/extra-command.md",
      },
    ],
    manifest: { name: "demo-plugin", version: "1.0.0" },
    root: "/plugin",
    skills: [
      {
        body: "Codex instructions.",
        description: "Available in Codex.",
        name: "Codex Tool",
        platforms: ["codex"],
        sourceDir: "/plugin/skills/codex-tool",
      },
      {
        body: "Claude-only instructions.",
        description: "Not available in Codex.",
        name: "Claude Only",
        platforms: ["claude"],
        sourceDir: "/plugin/skills/claude-only",
      },
    ],
  });

  assert.deepEqual(
    bundle.skillDirs.map((skill) => skill.name),
    ["Codex Tool"],
  );
  assert.deepEqual(
    bundle.generatedSkills.map((skill) => skill.name),
    ["extra-command"],
  );
  assert.equal(
    bundle.rewriteMarkdown(
      "/demo-plugin:codex-tool /demo-plugin:extra-command /demo-plugin:claude-only",
    ),
    "$demo-plugin:codex-tool $demo-plugin:extra-command /demo-plugin:claude-only",
  );
  assert.match(bundle.generatedSkills[0].content, /\$demo-plugin:codex-tool/);
});

test("agent portability document names stable adapter statuses and surfaces", async () => {
  const doc = await readText(
    path.join(__dirname, "..", "..", "docs", "agent-portability.md"),
  );
  const requiredContractText = [
    "`canonical`",
    "`generated`",
    "`thin adapter`",
    "| `optional` | A host capability may be used when present but cannot be required for canonical behavior or successful degradation. |",
    "`instruction-only`",
    "`local-only`",
    "`unsupported`",
    "Claude Code plugin",
    "Codex plugin (skills, agent skills, hooks, shared scripts, MCP config)",
    "Local repository-maintenance skills",
    "| Conductor host integrations (`DiffComment`, `GetDiffComments`, `GetWorkspaceDiff`, `AskUserQuestion`, local control tools such as `CreateWorkspace`, `CreateSession`, `ListWorkspaces`, `ListSessions`, and `SendSessionMessage`, workspace CLI) | `optional`, `thin adapter` | `skills/*/SKILL.md` prose, `skills/linear:next/scripts/cloud-launch.py`, `skills/pr:review-queue/references/conductor.md`, `skills/workflow:plan-investigations/references/`, and `skills/conductor:showtime/`, detected by tool or environment presence | Conductor app Checks panel and dialogs; workspace presentation state; new cloud or local workspaces and chats the user confirmed; the review queue's `Workspace` column; commands sent to idle chats, merged workspaces archived, and sidebar sections | Optionally project canonical report artifacts, admit unmarked diff feedback as untrusted external candidates, rename the current workspace for a validated work item, or, only after the user's explicit confirmation in that run, start confirmed Linear issues in new workspaces: through the CLI in a cloud workspace (`CONDUCTOR_IS_LOCAL=0`), retrying a failed creation only after an HTTP 429 rate limit, which creates nothing, or through `CreateWorkspace` in a local one (`CONDUCTOR_IS_LOCAL=1`), retrying once with the same IDs. A Wayfinder map owner may likewise start and follow approved workers, and git-mutating skills may create or archive a workspace only as the workspace boundary contract allows. `trackbed:pr:review-queue` reads local workspaces and chats to show where each waiting Pull Request's review stands, and starts `trackbed:pr:github-review` in new local workspaces only for the Pull Requests the user confirms in that run, with the first message its snapshot script prints and no added flag (tests: `tests/pr-review-queue.bats`; proposed [decision](decisions/2026-11-21-review-queue-conductor-workspaces.md)). `trackbed:workflow:plan-investigations` starts the investigations the user picked in new local workspaces, with first messages its helper builds, and when merging may ask an idle one of them to save its chat-only report; without the tools it prints the commands (tests: `tests/python/test_plan_investigations.py`; proposed [decision](decisions/2026-12-22-investigation-planner.md)). `trackbed:conductor:showtime` runs only where the control tools are present: it sends an idle chat in any workspace of the repository one of two commands its helper prints, merges the user's Pull Requests that the helper's merge gate cleared, archives merged workspaces, and sorts the sidebar, asking before a merge or an archive unless the user typed `--auto` (tests: `tests/python/test_showtime.py`, `tests/python/test_showtime_rules.py`, `tests/conductor-showtime-guidance.bats`; proposed [decision](decisions/2026-11-22-conductor-showtime.md)). Auto discovery degrades without blocking canonical work when the host surface is absent or fails; explicit selection reports unavailability. Host projections and names never become authoritative findings or workflow identity. |",
    "Other hosts",
    "`manifest.mcpServers`",
    "`.mcp.json`",
    "`codex-runtime.json`",
    "Repository-local `./.agents/skills/`",
    "plugins/cache/<marketplace>/<plugin>/<version>",
    "`codex plugin marketplace add`",
    "`skillDirs`",
    "`generatedSkills`",
    "`agentSkills`",
    "`sharedScriptDirs`",
    "`sharedScriptFiles`",
    "`mcpServers`",
    "`codexPlugin`",
  ];

  for (const text of requiredContractText) {
    assert.equal(
      doc.includes(text),
      true,
      `missing portability contract text: ${text}`,
    );
  }
});

test("transformer exposes documented Codex generated surface fields", () => {
  const mcpServers = { "demo-server": { command: "demo" } };
  const bundle = convertClaudeToCodex({
    agents: [
      {
        body: "Review changes.",
        description: "Reviews changes.",
        name: "Reviewer",
        sourcePath: "/plugin/agents/reviewer.md",
      },
    ],
    commands: [
      {
        body: "Run the extra workflow.",
        name: "Extra Command",
        sourcePath: "/plugin/commands/extra-command.md",
      },
    ],
    hooks: { PreToolUse: [] },
    manifest: {
      description: "Demo plugin.",
      name: "demo-plugin",
      version: "1.0.0",
    },
    mcpServers,
    root: "/plugin",
    skills: [
      {
        body: "Toggle hooks.",
        description: "Toggles hooks.",
        name: "hooks:toggle",
        sourceDir: "/plugin/skills/kramme-hooks-toggle",
      },
      {
        body: "Codex instructions.",
        description: "Available in Codex.",
        name: "Codex Tool",
        sourceDir: "/plugin/skills/codex-tool",
      },
    ],
  });

  assert.equal(Array.isArray(bundle.skillDirs), true);
  assert.equal(Array.isArray(bundle.generatedSkills), true);
  assert.equal(Array.isArray(bundle.agentSkills), true);
  assert.equal(Array.isArray(bundle.sharedScriptDirs), true);
  assert.equal(Array.isArray(bundle.sharedScriptFiles), true);
  assert.equal(bundle.codexPlugin.name, "demo-plugin");
  assert.equal(bundle.codexPlugin.hookSourceDir, "/plugin/hooks");
  assert.equal(bundle.codexPlugin.manifest.hooks, "./hooks/hooks.json");
  assert.deepEqual(bundle.codexPlugin.manifest.mcpServers, mcpServers);
  assert.deepEqual(
    bundle.generatedSkills.map((skill) => skill.name),
    ["extra-command"],
  );
  assert.deepEqual(
    bundle.agentSkills.map((skill) => skill.name),
    ["reviewer"],
  );
});

test("a leading hyphen in a copied skill name does not hide a legacy command", () => {
  const bundle = convertClaudeToCodex({
    agents: [],
    commands: [
      {
        body: "Run the legacy check.",
        name: "check",
        sourcePath: "/plugin/commands/check.md",
      },
    ],
    manifest: { name: "fixture-plugin", version: "1.0.0" },
    root: "/plugin",
    skills: [
      {
        body: "Run /fixture-plugin:check.",
        name: "-check",
        sourceDir: "/plugin/skills/-check",
      },
    ],
  });

  assert.equal(bundle.skillDirs[0].name, "-check");
  assert.equal(bundle.generatedSkills[0]?.name, "check");
  assert.match(
    bundle.rewriteMarkdown(bundle.skillDirs[0]),
    /\$fixture-plugin:check\./,
  );
});

test("agent transformations use collision-resolved skill names", () => {
  const bundle = convertClaudeToCodex({
    agents: [
      {
        body: "Review changes.",
        description: "Reviews changes.",
        name: "Support Reviewer",
        sourcePath: "/plugin/agents/support-reviewer.md",
      },
      {
        body: [
          "Task support-reviewer(review this parser)",
          "Ask @support-reviewer to verify the result.",
        ].join("\n"),
        description: "Coordinates review.",
        name: "Review Coordinator",
        sourcePath: "/plugin/agents/review-coordinator.md",
      },
    ],
    commands: [],
    manifest: { name: "fixture-plugin", version: "1.0.0" },
    mcpServers: {},
    root: "/plugin",
    skills: [
      {
        body: "Existing skill.",
        description: "Occupies the original agent name.",
        name: "Support Reviewer",
        sourceDir: "/plugin/skills/support-reviewer",
      },
    ],
  });

  assert.deepEqual(
    bundle.agentSkills.map((skill) => skill.name),
    ["support-reviewer-2", "review-coordinator"],
  );
  assert.match(
    bundle.agentSkills[1].content,
    /Use the \$fixture-plugin:support-reviewer-2 skill to: review this parser/,
  );
  assert.match(
    bundle.agentSkills[1].content,
    /Ask \$fixture-plugin:support-reviewer-2 skill to verify the result/,
  );
});

test("canonical agent names take precedence over filename aliases", () => {
  const bundle = convertClaudeToCodex({
    agents: [
      {
        body: "Review changes.",
        description: "Reviews changes.",
        name: "Support Reviewer",
        sourcePath: "/plugin/agents/review-helper.md",
      },
      {
        body: "Review other changes.",
        description: "Reviews other changes.",
        name: "Other Reviewer",
        sourcePath: "/plugin/agents/support-reviewer.md",
      },
      {
        body: [
          "Task support-reviewer(review this parser)",
          "Ask @support-reviewer to verify the result.",
        ].join("\n"),
        description: "Coordinates review.",
        name: "Review Coordinator",
        sourcePath: "/plugin/agents/review-coordinator.md",
      },
    ],
    commands: [],
    manifest: { name: "fixture-plugin", version: "1.0.0" },
    mcpServers: {},
    root: "/plugin",
    skills: [],
  });

  assert.match(
    bundle.agentSkills[2].content,
    /Use the \$fixture-plugin:support-reviewer skill to: review this parser/,
  );
  assert.match(
    bundle.agentSkills[2].content,
    /Ask \$fixture-plugin:support-reviewer skill to verify the result/,
  );
});

/** @param {unknown} error @param {string} file @param {string} label @param {string} kind */
function assertJsonObjectBoundaryError(error, file, label, kind) {
  assert.ok(error instanceof Error);
  assert.ok(error.message.includes(file));
  assert.match(error.message, new RegExp(`${label} must be a JSON object`));
  assert.match(error.message, new RegExp(`received ${kind}`));
}

/** @param {string} value */
function escapeRegExp(value) {
  return value.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}

/** @param {string} pluginRoot @param {string} skillDir @param {string} content */
async function writeSkillFile(pluginRoot, skillDir, content) {
  await writeFile(
    path.join(pluginRoot, "skills", skillDir, "SKILL.md"),
    content,
  );
}

test("loader preserves shared public agent metadata forms", async () => {
  const fixtures = JSON.parse(
    await fs.readFile(
      path.join(__dirname, "../fixtures/agent-metadata.json"),
      "utf8",
    ),
  );
  for (const fixture of fixtures) {
    await withTempDir(async (root) => {
      await createFixturePlugin(root, "agent-forms");
      await writeFile(
        path.join(root, "agents/reviewer.md"),
        `---\n${fixture.frontmatter}\n---\nReview code.\n`,
      );
      const plugin = await loadClaudePlugin(root);
      assert.equal(plugin.agents[0].name, "reviewer", fixture.name);
      assert.deepEqual(
        plugin.agents[0].capabilities,
        fixture.capabilities,
        fixture.name,
      );
    });
  }
});

/** @template T @param {string} searchPath @param {() => Promise<T>} fn @returns {Promise<T>} */
async function withExecutablePath(searchPath, fn) {
  const original = process.env.PATH;
  process.env.PATH = searchPath;
  try {
    return await fn();
  } finally {
    process.env.PATH = original;
  }
}

test("loader names the malformed committed frontmatter manifest and preserves the parse error", async () => {
  await withTempDir(async (root) => {
    await createFixturePlugin(root, "manifest-plugin");
    await writeSkillFile(root, "demo", "---\nname: demo\n---\nBody.\n");
    const manifestPath = path.join(root, FRONTMATTER_MANIFEST_PATH);
    await writeFile(manifestPath, "{\n<<<<<<< HEAD\n");

    await assert.rejects(loadClaudePlugin(root), (error) => {
      assert.ok(error instanceof Error);
      assert.match(error.message, new RegExp(escapeRegExp(manifestPath)));
      assert.ok(error.cause instanceof SyntaxError);
      return true;
    });
  });
});

test("loader names the generator script when its stdout contains malformed JSON", async () => {
  await withTempDir(async (root) => {
    await createFixturePlugin(root, "manifest-plugin");
    await writeSkillFile(root, "demo", "---\nname: demo\n---\nBody.\n");
    const python = path.join(root, "python3");
    await writeFile(python, "#!/bin/sh\nprintf '{'\n");
    await fs.chmod(python, 0o755);
    const generatorPath = path.resolve(
      __dirname,
      "../../scripts/generate-frontmatter-manifest.py",
    );

    await assert.rejects(
      withExecutablePath(root, () => loadClaudePlugin(root)),
      (error) => {
        assert.ok(error instanceof Error);
        assert.match(error.message, new RegExp(escapeRegExp(generatorPath)));
        assert.ok(error.cause instanceof SyntaxError);
        return true;
      },
    );
  });
});

test("manifest generation reports signal exits and the final UTF-8 line of Python stderr", async () => {
  await withTempDir(async (root) => {
    await createFixturePlugin(root, "manifest-plugin");
    await writeSkillFile(root, "demo", "---\nname: demo\n---\nBody.\n");
    const python = path.join(root, "python3");
    /** @type {[string, RegExp][]} */
    const cases = [
      ["exit 7", /failed \(exit 7\): stop ✓$/],
      ["kill -TERM $$", /failed \(exit signal\): stop ✓$/],
    ];
    for (const [exit, expected] of cases) {
      await writeFile(
        python,
        "#!/bin/sh\nprintf 'stdout'\nprintf 'progress\\nstop \\342' >&2\nprintf '\\234\\223\\n' >&2\n" +
          exit +
          "\n",
      );
      await fs.chmod(python, 0o755);
      await assert.rejects(
        withExecutablePath(root, () => loadClaudePlugin(root)),
        expected,
      );
    }
  });
});

test("loader reads a fresh committed frontmatter manifest without Python and regenerates a stale one", async () => {
  await withTempDir(async (root) => {
    await createFixturePlugin(root, "manifest-plugin");
    const skillText = (/** @type {string} */ description) =>
      `---\nname: demo\ndescription: ${description}\ndisable-model-invocation: false\nuser-invocable: true\n---\nBody.\n`;
    await writeSkillFile(root, "demo", skillText("Committed description"));
    const generated = spawnSync(
      "python3",
      [
        path.join(__dirname, "../../scripts/generate-frontmatter-manifest.py"),
        "--plugin-root",
        root,
        "--write",
      ],
      { encoding: "utf8" },
    );
    assert.equal(generated.status, 0, generated.stderr);
    assert.ok(
      await converterPathExists(path.join(root, FRONTMATTER_MANIFEST_PATH)),
    );

    const fresh = await withExecutablePath("", () => loadClaudePlugin(root));
    assert.equal(fresh.skills[0].description, "Committed description");
    assert.equal(fresh.skills[0].body, "Body.");

    await writeSkillFile(root, "demo", skillText("Edited description"));
    await assert.rejects(
      withExecutablePath("", () => loadClaudePlugin(root)),
      /frontmatter-manifest\.json is missing or out of date, and regenerating it needs python3/,
    );
    const regenerated = await loadClaudePlugin(root);
    assert.equal(regenerated.skills[0].description, "Edited description");
  });
});

test("loader preserves padded delimiters and quoted keys in custom plugin metadata", async () => {
  await withTempDir(async (root) => {
    await createFixturePlugin(root, "legacy-source");
    await writeSkillFile(
      root,
      "demo",
      '\uFEFF---  \r\n  \'name\': demo\r\n  "description": "Quoted key \\uD83D\\uDE00"\r\n  trackbed-platforms:\r\n  - codex\r\n  future: [1e1000]\r\n---  \r\nBody.\r\n',
    );
    const plugin = await loadClaudePlugin(root);
    assert.equal(plugin.skills[0].name, "demo");
    assert.equal(plugin.skills[0].description, "Quoted key 😀");
    assert.deepEqual(plugin.skills[0].platforms, ["codex"]);
    assert.equal(plugin.skills[0].body, "Body.");
  });
});

test("loader rejects malformed quoted metadata and duplicate frontmatter keys", async () => {
  await withTempDir(async (root) => {
    await createFixturePlugin(root, "bad-source");
    const cases = [
      {
        frontmatter: 'name: demo\ndescription: "Unclosed',
        expected: /invalid quoted scalar/,
      },
      {
        frontmatter: "name: demo\nname: duplicate\ndescription: Demo",
        expected: /duplicate key 'name'/,
      },
    ];
    for (const { frontmatter, expected } of cases) {
      await writeSkillFile(root, "demo", `---\n${frontmatter}\n---\nBody.\n`);
      await assert.rejects(loadClaudePlugin(root), expected);
    }
  });
});
