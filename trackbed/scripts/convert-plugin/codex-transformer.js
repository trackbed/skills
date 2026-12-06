// @ts-check
// Decision: trackbed/docs/decisions/2026-11-05-trackbed-plugin-namespace.md
"use strict";

const path = require("path");
const {
  rewriteAskUserQuestionCodeBlocks,
} = require("./ask-user-question-parser");
const {
  codexName,
  formatFrontmatter,
  normalizeName,
  sanitizeDescription,
  uniqueName,
} = require("./frontmatter");
const {
  skillFrontmatterFieldByLoaderProperty,
} = require("../schemas/skill-contracts");
const {
  codexPluginRootExpression,
  rewriteCodexPluginRootReferences,
} = require("./codex-shared-scripts");
const { resolveManagedChild } = require("./filesystem");

/** @type {SharedRuntimeManifest} */
const defaultSharedRuntime = require("./codex-runtime.json");

/**
 * @typedef {import("./contracts").ClaudeAgent} ClaudeAgent
 * @typedef {import("./contracts").ClaudeCommand} ClaudeCommand
 * @typedef {import("./contracts").ClaudeSkill} ClaudeSkill
 * @typedef {import("./contracts").ClaudePlugin} ClaudePlugin
 * @typedef {import("./contracts").CodexGeneratedSkillFile} CodexGeneratedSkillFile
 * @typedef {import("./contracts").CodexMarkdownRewriter} CodexMarkdownRewriter
 * @typedef {import("./contracts").CodexSourceSkillFile} CodexSourceSkillFile
 * @typedef {import("./contracts").CodexBundle} CodexBundle
 * @typedef {import("./contracts").CodexPluginManifest} CodexPluginManifest
 * @typedef {import("./contracts").CodexPluginPackage} CodexPluginPackage
 * @typedef {import("./contracts").JsonObject} JsonObject
 * @typedef {import("./contracts").SharedRuntimeManifest} SharedRuntimeManifest
 * @typedef {object} CodexTransformOptions
 * @property {Set<string>} [knownCommands]
 * @property {Map<string, string>} [knownAgentSkills]
 * @property {Map<string, string>} [skillDirectoryNames] Source skill folder to Codex skill folder.
 */

const ARGUMENT_HINT_FIELD = skillFrontmatterFieldByLoaderProperty(
  "argumentHint",
  "argument-hint",
);
const DISABLE_MODEL_INVOCATION_FIELD = skillFrontmatterFieldByLoaderProperty(
  "disableModelInvocation",
  "disable-model-invocation",
);
const USER_INVOCABLE_FIELD = skillFrontmatterFieldByLoaderProperty(
  "userInvocable",
  "user-invocable",
);
const PLATFORMS_FIELD = skillFrontmatterFieldByLoaderProperty(
  "platforms",
  "trackbed-platforms",
);
const REQUIRED_HOOK_CONTROL_SKILLS = ["hooks:toggle"];
// A copied skill's source directory can differ from its frontmatter name.
const PLUGIN_ROOT_SKILL_DIRECTORY_PATTERN =
  /(\$\{CLAUDE_PLUGIN_ROOT(?::-[^}]*)?\}\/skills\/|\$CLAUDE_PLUGIN_ROOT\/skills\/)([A-Za-z0-9:_-]+)(?![A-Za-z0-9_.-])/g;

/**
 * @param {ClaudeSkill[]} skills
 * @param {ClaudeCommand[]} commands
 * @param {string} platform
 */
function filterByPlatform(skills, commands, platform) {
  const excluded = new Set();
  for (const skill of skills) {
    if (skill.platforms && !skill.platforms.includes(platform)) {
      excluded.add(normalizeName(skill.name));
    }
  }
  if (excluded.size === 0) return { skills, commands };
  return {
    skills: skills.filter((skill) => !excluded.has(normalizeName(skill.name))),
    commands: commands.filter(
      (command) => !excluded.has(normalizeName(command.name)),
    ),
  };
}

/**
 * @param {ClaudePlugin} plugin
 * @param {{ sharedRuntime?: SharedRuntimeManifest }} [options]
 * @returns {CodexBundle}
 */
function convertClaudeToCodex(
  plugin,
  { sharedRuntime = defaultSharedRuntime } = {},
) {
  const { skills, commands } = filterByPlatform(
    plugin.skills,
    plugin.commands,
    "codex",
  );
  const namespacePrefix = `${normalizeName(plugin.manifest.name)}:`;
  // Keep normalization at the namespace boundary so leading hyphens in names
  // survive. Codex adds the prefix when it loads the packaged skill.
  /** @param {unknown} name */
  const normalizeSkillName = (name) =>
    codexName(`${namespacePrefix}${String(name ?? "")}`).slice(
      namespacePrefix.length,
    );
  const copiedSkillNames = new Set(
    skills.map((skill) => normalizeSkillName(skill.name)),
  );
  const commandSkillDefinitions = commands
    // Skill-backed commands already exist as copied skill directories.
    .filter((command) => path.basename(command.sourcePath ?? "") !== "SKILL.md")
    .map((command) => ({ command, name: normalizeSkillName(command.name) }))
    .filter(({ name }) => !copiedSkillNames.has(name));
  const agentSkillDefinitions = plugin.agents.map((agent) => ({
    agent,
    name: normalizeSkillName(agent.name),
  }));
  const generatedSkillDefinitions = [
    ...commandSkillDefinitions,
    ...agentSkillDefinitions,
  ];
  const usedSkillNames = new Set(copiedSkillNames);
  // Allocate existing names before fallbacks so established invocations keep
  // pointing to the same skills.
  for (const skill of generatedSkillDefinitions) {
    if (skill.name) skill.name = uniqueName(skill.name, usedSkillNames);
  }
  for (const skill of generatedSkillDefinitions) {
    if (!skill.name) skill.name = uniqueName("item", usedSkillNames);
  }
  const knownCommandNames = new Set(
    [
      ...copiedSkillNames,
      ...commandSkillDefinitions.map(({ name }) => name),
    ].map((name) => `${namespacePrefix}${name}`),
  );
  const knownAgentSkills = buildKnownAgentSkillNames(
    namespacePrefix,
    agentSkillDefinitions,
  );
  const agentSkills = agentSkillDefinitions.map(({ agent, name }) =>
    convertAgentSkill(agent, name, knownCommandNames, knownAgentSkills),
  );
  const commandSkills = commandSkillDefinitions.map(({ command, name }) =>
    convertCommandSkill(command, knownCommandNames, name, knownAgentSkills),
  );
  const skillDirectoryNames = new Map(
    skills.map((skill) => [path.basename(skill.sourceDir), skill.name]),
  );
  const codexPlugin = codexPluginPackageFor(plugin, skills);

  return {
    skillDirs: skills.map(describeSourceSkill),
    generatedSkills: commandSkills,
    agentSkills,
    rewriteMarkdown: createMarkdownRewriter(
      {
        knownCommands: knownCommandNames,
        knownAgentSkills,
        skillDirectoryNames,
      },
      codexPluginRootExpression(codexPlugin.cacheRelativePath),
    ),
    mcpServers: plugin.mcpServers,
    ...resolveSharedRuntime(plugin.root, sharedRuntime),
    codexPlugin,
  };
}

/**
 * @param {CodexTransformOptions} context
 * @param {string} rootExpression
 * @returns {CodexMarkdownRewriter}
 */
function createMarkdownRewriter(context, rootExpression) {
  return (markdown) => {
    let content;
    if (typeof markdown === "string") {
      content = transformContentForCodex(markdown, context);
    } else if (markdown.kind === "source") {
      const body = transformContentForCodex(markdown.body.trim(), context);
      content = formatFrontmatter(markdown.frontmatter, body || markdown.body);
    } else {
      content = markdown.content;
    }
    return rewriteCodexPluginRootReferences(content, rootExpression);
  };
}

const CODEX_PLUGIN_VERSION_PATTERN = /^[A-Za-z0-9][A-Za-z0-9._-]*$/;

/**
 * Describe the native Codex plugin that packages the converted skills. Hook
 * packaging is included only when the plugin declares hooks and ships the
 * skills that let a user control them.
 *
 * @param {ClaudePlugin} plugin
 * @param {ClaudeSkill[]} codexSkills
 * @returns {CodexPluginPackage}
 */
function codexPluginPackageFor(plugin, codexSkills) {
  const name = normalizeName(plugin.manifest.name);
  const version = String(plugin.manifest.version ?? "local").trim() || "local";
  if (!CODEX_PLUGIN_VERSION_PATTERN.test(version)) {
    throw new Error(
      `Plugin version "${version}" cannot name a Codex plugin cache directory.`,
    );
  }
  const marketplaceName = name;
  /** @type {CodexPluginManifest} */
  const manifest = {
    name,
    version,
    description: sanitizeDescription(
      plugin.manifest.description ??
        `Converted from the ${plugin.manifest.name} Claude Code plugin.`,
    ),
    skills: "./skills/",
  };
  const hooksEligible =
    Boolean(plugin.hooks) && hasRequiredHookControlSkills(codexSkills);
  if (hooksEligible) {
    manifest.hooks = "./hooks/hooks.json";
  }
  if (plugin.mcpServers && Object.keys(plugin.mcpServers).length > 0) {
    manifest.mcpServers = /** @type {import("./contracts").CodexMcpServers} */ (
      cloneJson(plugin.mcpServers)
    );
  }
  if (plugin.manifest.author) {
    manifest.author = plugin.manifest.author;
  }
  const cacheRelativePath = path.posix.join(
    "plugins",
    "cache",
    marketplaceName,
    name,
    version,
  );

  return {
    name,
    marketplaceName,
    version,
    manifest,
    ...(hooksEligible ? { hooks: cloneJson(plugin.hooks ?? {}) } : {}),
    hookSourceDir: path.join(plugin.root, "hooks"),
    cacheRelativePath,
  };
}

/** @param {ClaudeSkill[]} skills */
function hasRequiredHookControlSkills(skills) {
  const installedSkillNames = new Set(
    skills.map((skill) => normalizeName(skill.name)),
  );
  return REQUIRED_HOOK_CONTROL_SKILLS.every((skillName) =>
    installedSkillNames.has(normalizeName(skillName)),
  );
}

/**
 * @param {string} root
 * @param {SharedRuntimeManifest} manifest
 * @returns {Pick<CodexBundle, "sharedScriptDirs" | "sharedScriptFiles">}
 */
function resolveSharedRuntime(root, manifest) {
  const sharedScriptDirs = manifest.directories.map(
    ({ path: entry, dereferenceFiles, executableFiles, rewriteMarkdown }) => {
      const sourceDir = resolveRuntimeSource(root, entry);
      return {
        dereferenceFiles: resolveRuntimeDirectoryFiles(
          sourceDir,
          dereferenceFiles,
        ),
        executableFiles: resolveRuntimeDirectoryFiles(
          sourceDir,
          executableFiles,
        ),
        rewriteMarkdown,
        sourceDir,
        targetDir: path.relative(root, sourceDir),
      };
    },
  );
  const sharedScriptFiles = manifest.files.map(
    ({ path: entry, ...options }) => {
      const sourceFile = resolveRuntimeSource(root, entry);
      const containingDir = sharedScriptDirs.find(
        ({ sourceDir }) =>
          sourceFile === sourceDir ||
          sourceFile.startsWith(sourceDir + path.sep),
      );
      if (containingDir) {
        throw new Error(
          `Shared runtime file ${entry} overlaps shared runtime directory ${containingDir.targetDir}.`,
        );
      }
      return {
        ...options,
        sourceFile,
        targetPath: path.relative(root, sourceFile),
      };
    },
  );
  return { sharedScriptDirs, sharedScriptFiles };
}

/** @param {string} sourceDir @param {string[]} [files] */
function resolveRuntimeDirectoryFiles(sourceDir, files) {
  return files?.map((file) =>
    path
      .relative(sourceDir, resolveRuntimeSource(sourceDir, file))
      .split(path.sep)
      .join("/"),
  );
}

/** @param {string} root @param {string} entry */
function resolveRuntimeSource(root, entry) {
  if (path.isAbsolute(entry)) {
    throw new Error(`Codex runtime path must be relative: ${entry}`);
  }
  const normalized = path.normalize(entry);
  if (normalized === ".." || normalized.startsWith(".." + path.sep)) {
    throw new Error(`Codex runtime path escapes its root: ${entry}`);
  }
  return resolveManagedChild(root, normalized, "shared runtime path");
}

/**
 * @param {ClaudeAgent} agent
 * @param {string} name
 * @param {Set<string>} knownCommands
 * @param {Map<string, string>} knownAgentSkills
 * @returns {CodexGeneratedSkillFile}
 */
function convertAgentSkill(agent, name, knownCommands, knownAgentSkills) {
  const descriptionSource =
    agent.description == null
      ? `Converted from Claude agent ${agent.name}`
      : agent.description;
  const description = sanitizeDescription(
    transformAgentContentForCodex(descriptionSource, {
      knownCommands,
      knownAgentSkills,
    }),
  );
  const frontmatter = { name, description };

  let body = transformAgentContentForCodex(agent.body.trim(), {
    knownCommands,
    knownAgentSkills,
  });
  if (agent.capabilities && agent.capabilities.length > 0) {
    const capabilities = agent.capabilities
      .map((capability) => `- ${capability}`)
      .join("\n");
    body = `## Capabilities\n${capabilities}\n\n${body}`.trim();
  }
  if (body.length === 0) {
    body = `Instructions converted from the ${agent.name} agent.`;
  }

  const content = formatFrontmatter(frontmatter, body);
  return { kind: "generated", name, content };
}

/**
 * @param {string} namespacePrefix
 * @param {Array<{ agent: ClaudeAgent, name: string }>} agentSkillDefinitions
 * @returns {Map<string, string>}
 */
function buildKnownAgentSkillNames(namespacePrefix, agentSkillDefinitions) {
  const knownAgentSkills = new Map();
  for (const { agent, name } of agentSkillDefinitions) {
    if (agent.sourcePath) {
      knownAgentSkills.set(
        codexName(path.basename(agent.sourcePath, ".md")),
        `${namespacePrefix}${name}`,
      );
    }
  }
  for (const { agent, name } of agentSkillDefinitions) {
    knownAgentSkills.set(codexName(agent.name), `${namespacePrefix}${name}`);
  }
  return knownAgentSkills;
}

/**
 * Codex ignores the `disable-model-invocation` frontmatter key; its
 * explicit-only switch is `policy.allow_implicit_invocation` in the skill's
 * `agents/openai.yaml`, which the builder writes for entries marked here.
 *
 * @param {unknown} disableModelInvocation
 * @returns {Pick<CodexGeneratedSkillFile, "allowImplicitInvocation">}
 */
function codexInvocationPolicy(disableModelInvocation) {
  return disableModelInvocation === true
    ? { allowImplicitInvocation: false }
    : {};
}

/**
 * @param {ClaudeCommand} command
 * @param {Set<string>} knownCommands
 * @param {string} name
 * @param {Map<string, string>} knownAgentSkills
 * @returns {CodexGeneratedSkillFile}
 */
function convertCommandSkill(command, knownCommands, name, knownAgentSkills) {
  const frontmatter = {
    name,
    description: sanitizeDescription(
      command.description ?? `Converted from Claude command ${command.name}`,
    ),
    [ARGUMENT_HINT_FIELD]: command.argumentHint,
    "allowed-tools":
      command.allowedTools && command.allowedTools.length > 0
        ? command.allowedTools
        : undefined,
    [DISABLE_MODEL_INVOCATION_FIELD]: command.disableModelInvocation,
    [USER_INVOCABLE_FIELD]: true,
  };
  const transformedBody = transformContentForCodex(command.body.trim(), {
    knownCommands,
    knownAgentSkills,
  });
  const body = transformedBody.trim();
  const content = formatFrontmatter(
    frontmatter,
    body.length > 0 ? body : command.body,
  );
  return {
    kind: "generated",
    name,
    content,
    ...codexInvocationPolicy(command.disableModelInvocation),
  };
}

/**
 * @param {ClaudeSkill} skill
 * @returns {CodexSourceSkillFile}
 */
function describeSourceSkill(skill) {
  const frontmatter = {
    name: skill.name,
    description: sanitizeDescription(
      skill.description ?? `Converted from Claude skill ${skill.name}`,
    ),
    [ARGUMENT_HINT_FIELD]: skill.argumentHint,
    "allowed-tools":
      skill.allowedTools && skill.allowedTools.length > 0
        ? skill.allowedTools
        : undefined,
    [DISABLE_MODEL_INVOCATION_FIELD]: skill.disableModelInvocation,
    [USER_INVOCABLE_FIELD]: skill.userInvocable,
    [PLATFORMS_FIELD]:
      skill.platforms && skill.platforms.length > 0
        ? skill.platforms
        : undefined,
  };
  return {
    kind: "source",
    name: skill.name,
    sourceDir: skill.sourceDir,
    body: skill.body,
    frontmatter,
    ...codexInvocationPolicy(skill.disableModelInvocation),
  };
}

/**
 * @param {string} body
 * @param {CodexTransformOptions} [options]
 * @returns {string}
 */
function transformContentForCodex(body, options = {}) {
  let result = body;
  result = rewriteSkillDirectoryReferences(result, options.skillDirectoryNames);
  result = rewriteTaskCalls(result, options.knownAgentSkills);
  result = rewriteSlashCommandReferences(result, options.knownCommands);
  result = rewriteAgentMentions(result, options.knownAgentSkills);
  result = rewriteCodexAgentFileReferences(result, options.knownAgentSkills);
  return normalizeCodexInstructionText(result);
}

/** @param {string} body @param {CodexTransformOptions} options */
function transformAgentContentForCodex(body, options) {
  const transformed = transformContentForCodex(body, options);
  if (!/`?CLAUDE\.md`?/.test(transformed)) return transformed;

  const instructionFiles =
    "`AGENTS.md`, `CLAUDE.md`, and closest nested equivalents";
  const claudeInstructionPattern =
    /`?CLAUDE\.md`?( conventions| or equivalent| violation| rule)?/g;

  return transformed.replace(
    claudeInstructionPattern,
    (match, modifier, offset) => {
      const currentClause =
        transformed
          .slice(0, offset)
          .split(/[\n!?;:]|\.(?!md\b)/i)
          .at(-1) ?? "";
      if (/`?AGENTS\.md`?/.test(currentClause)) return match;

      switch (modifier) {
        case " conventions":
          return `conventions from ${instructionFiles}`;
        case " or equivalent":
          return "`AGENTS.md`, `CLAUDE.md`, or closest nested equivalent";
        case " violation":
          return `violation of ${instructionFiles}`;
        case " rule":
          return `rule from ${instructionFiles}`;
        default:
          return instructionFiles;
      }
    },
  );
}

/** @param {string} text @param {Map<string, string> | undefined} skillDirectoryNames */
function rewriteSkillDirectoryReferences(text, skillDirectoryNames) {
  if (!skillDirectoryNames || skillDirectoryNames.size === 0) return text;
  return text.replace(
    PLUGIN_ROOT_SKILL_DIRECTORY_PATTERN,
    (match, prefix, directory) => {
      const codexDirectory = skillDirectoryNames.get(directory);
      return codexDirectory ? `${prefix}${codexDirectory}` : match;
    },
  );
}

/** @param {string} text @param {Map<string, string> | undefined} knownAgentSkills */
function rewriteTaskCalls(text, knownAgentSkills) {
  const taskPattern = /^(\s*-?\s*)Task\s+([a-z][a-z0-9-]*)\(([^)]+)\)/gm;
  return text.replace(taskPattern, (_match, prefix, agentName, args) => {
    const normalizedAgentName = codexName(agentName);
    const skillName =
      knownAgentSkills?.get(normalizedAgentName) ?? normalizedAgentName;
    const trimmedArgs = args.trim();
    return `${prefix}Use the $${skillName} skill to: ${trimmedArgs}`;
  });
}

/** @param {string} text @param {Set<string> | undefined} knownCommands */
function rewriteSlashCommandReferences(text, knownCommands) {
  const slashCommandPattern =
    /(?<![:\w])\/([a-z][a-z0-9_:-]*?)(?=[\s,.`"')\]}]|$)/gi;
  return text.replace(slashCommandPattern, (match, commandName) => {
    if (commandName.includes("/")) return match;
    if (
      ["dev", "tmp", "etc", "usr", "var", "bin", "home"].includes(commandName)
    )
      return match;
    const codexified = codexName(commandName);
    if (knownCommands && !knownCommands.has(codexified)) return match;
    return `$${codexified}`;
  });
}

/** @param {string} text @param {Map<string, string> | undefined} knownAgentSkills */
function rewriteAgentMentions(text, knownAgentSkills) {
  const agentRefPattern =
    /@([a-z][a-z0-9-]*-(?:agent|reviewer|researcher|analyst|specialist|oracle|sentinel|guardian|strategist))/gi;
  return text.replace(agentRefPattern, (_match, agentName) => {
    const normalizedAgentName = codexName(agentName);
    const skillName =
      knownAgentSkills?.get(normalizedAgentName) ?? normalizedAgentName;
    return `$${skillName} skill`;
  });
}

/** @param {string} text @param {Map<string, string> | undefined} knownAgentSkills */
function rewriteCodexAgentFileReferences(text, knownAgentSkills) {
  if (!knownAgentSkills || knownAgentSkills.size === 0) return text;
  const linkTargetPattern =
    /(?<!!)\[[^\]\n]+\]\(\s*<?agents\/([a-z][a-z0-9_:-]*)\.md>?(?:\s+(?:"[^"\n]*"|'[^'\n]*'|\([^)\n]*\)))?\s*\)/gi;
  const autolinkPattern = /<agents\/([a-z][a-z0-9_:-]*)\.md>/gi;
  const agentPathPattern =
    /(?<![\w./\\}:$(-])`?agents\/([a-z][a-z0-9_:-]*)\.md`?(?=$|[\s,.:;`"')\]}])/gi;
  /** @type {(match: string, agentName: string) => string} */
  const toSkillReference = (match, agentName) => {
    const skillName = knownAgentSkills.get(codexName(agentName));
    if (!skillName) return match;
    return `$${skillName} skill`;
  };
  text = text.replace(linkTargetPattern, toSkillReference);
  text = text.replace(autolinkPattern, toSkillReference);
  return text.replace(agentPathPattern, toSkillReference);
}

/** @type {Array<[RegExp, string]>} */
const CODEX_TOOL_NAME_SUBSTITUTIONS = [
  [
    /Use the `AskUserQuestion` tool for every (interview question, classification prompt, duplicate decision, and draft approval|exhaustive round and adaptive follow-up)\./g,
    "Use `request_user_input` for every $1 when that tool is available in the active Codex mode. Use calls of one to three short questions with two or three concrete options per question; the automatically provided Other choice allows a free-form answer.",
  ],
  [
    /Do not switch to plain chat while `AskUserQuestion` is available\./g,
    "Do not switch to plain chat while `request_user_input` is available.",
  ],
  [
    /If the host does not expose `AskUserQuestion`, ask directly in chat and preserve the same question-coverage ledger\./g,
    "If `request_user_input` is unavailable, ask directly in chat and preserve the same question-coverage ledger.",
  ],
  [
    /^(#{1,6}) Using AskUserQuestion Correctly\b/gm,
    "$1 Asking Questions in Codex",
  ],
  [
    /The AskUserQuestion tool requires \*\*2-4 predefined options\*\* per question\.\s*Users can always select "Other" to provide free-text input\./g,
    "When asking directly in chat, offer a small set of concrete options when that helps the user answer quickly. Users can always ignore the suggested options and reply freely in chat.",
  ],
  [
    /The AskUserQuestion tool requires \*\*2-4 predefined options\*\* per question\./g,
    "When asking directly in chat, offer a small set of concrete options when that helps the user answer quickly.",
  ],
  [
    /Users can always select "Other" to provide free-text input\./g,
    "Users can always ignore the suggested options and reply freely in chat.",
  ],
  [/\*\*Tool structure:\*\*/g, "**Suggested structure:**"],
  [/- `header`: Short label\b/g, "- `Label`: Short label"],
  [
    /- `question`: The full question text\b/g,
    "- `Question`: The full question text",
  ],
  [
    /- `options`: 2-4 choices, each with `label` \(short\) and `description` \(explains tradeoff\)/g,
    "- `Suggested options`: 2-4 concise choices, each with a short label and a tradeoff explanation",
  ],
  [
    /- `multiSelect`: Set `true` when choices aren't mutually exclusive\b/g,
    "- `Multi-select`: Use this style only when multiple options can apply at once",
  ],
  [
    /- `multiSelect`: Set `true` for non-exclusive choices\b/g,
    "- `Multi-select`: Use this style only when multiple options can apply at once",
  ],
  [
    /\bKeep the total predefined option count within AskUserQuestion's 2-4 option limit\./g,
    "Keep the option set concise; 2-4 concrete options is usually enough.",
  ],
  [
    /\bKeep the total predefined option count between 2 and 4\./g,
    "Keep the option set concise; 2-4 concrete options is usually enough.",
  ],
  [
    /\bUse `?AskUserQuestion`? with multiSelect to\b/g,
    "Ask the user directly in chat and explicitly allow multiple selections to",
  ],
  [
    /\buse `?AskUserQuestion`? with multiSelect to\b/g,
    "ask the user directly in chat and explicitly allow multiple selections to",
  ],
  [/\bUse `?AskUserQuestion`? to ask\b/g, "Ask the user directly in chat"],
  [/\buse `?AskUserQuestion`? to ask\b/g, "ask the user directly in chat"],
  [/\bUse the `?AskUserQuestion`? tool\b/g, "Ask the user directly in chat"],
  [/\buse the `?AskUserQuestion`? tool\b/g, "ask the user directly in chat"],
  [
    /\bUsing the `?AskUserQuestion`? tool\b/g,
    "By asking the user directly in chat",
  ],
  [
    /\busing the `?AskUserQuestion`? tool\b/g,
    "by asking the user directly in chat",
  ],
  [/\bUse `?AskUserQuestion`? to\b/g, "Ask the user directly in chat to"],
  [/\buse `?AskUserQuestion`? to\b/g, "ask the user directly in chat to"],
  [
    /\bwith `?AskUserQuestion`?(?=[:\s.,)]|$)/g,
    "by asking the user directly in chat",
  ],
  [/\bOtherwise AskUserQuestion\b/g, "Otherwise ask the user directly in chat"],
  [/\botherwise AskUserQuestion\b/g, "otherwise ask the user directly in chat"],
  [
    /\bOtherwise use `?AskUserQuestion`?(?=[:\s.,)]|$)/g,
    "Otherwise ask the user directly in chat",
  ],
  [
    /\botherwise use `?AskUserQuestion`?(?=[:\s.,)]|$)/g,
    "otherwise ask the user directly in chat",
  ],
  [/\bUse `?AskUserQuestion`?(?=[:\s.,)]|$)/g, "Ask the user directly in chat"],
  [/\buse `?AskUserQuestion`?(?=[:\s.,)]|$)/g, "ask the user directly in chat"],
  [
    /\busing `?AskUserQuestion`?(?=[:\s.,)]|$)/g,
    "by asking the user directly in chat",
  ],
  [
    /\bvia `?AskUserQuestion`?(?=[:\s.,)]|$)/g,
    "by asking the user directly in chat",
  ],
  [/\bthe same `?AskUserQuestion`? prompt\b/g, "the same direct chat prompt"],
  [
    /\bAskUserQuestion with (\d+) options\b/g,
    "a direct chat question with $1 concrete options",
  ],
  [
    /\bAskUserQuestion with multiSelect\b/g,
    "a direct chat question that explicitly allows multiple selections",
  ],
  [/\bEvery AskUserQuestion option\b/g, "Every option you present"],
  [/\bAskUserQuestion option\b/g, "option you present"],
  [/\bskip this AskUserQuestion\b/g, "skip this direct chat question"],
  [/\bsend AskUserQuestion\b/g, "send the direct chat question"],
  [
    /\bAfter presenting AskUserQuestion\b/g,
    "After asking the question in chat",
  ],
  [
    /\bfreeform AskUserQuestion\b/g,
    "direct chat follow-up for free-form input",
  ],
  [/\bAskUserQuestion\b/g, "direct chat question"],
  [/\bTask tool calls\b/g, "subagent calls"],
  [
    /\bvia the Task tool with\b/g,
    "using a subagent when available; otherwise in the main thread, with",
  ],
  [
    /\busing the Task tool with\b/g,
    "using a subagent when available; otherwise in the main thread, with",
  ],
  [
    /\bvia the Task tool\b/g,
    "using a subagent when available; otherwise in the main thread",
  ],
  [
    /\busing the Task tool\b/g,
    "using a subagent when available; otherwise in the main thread",
  ],
  [/\bTask tool\b/g, "subagent workflow"],
  [
    /\bMonitor task progress via `?TaskList`?(?=[\s.,:;)]|$)/g,
    "Monitor task progress with list_agents",
  ],
  [
    /\bMonitor `?TaskList`? for\b/g,
    "Monitor agent progress with list_agents for",
  ],
  [/\busing `?SendMessage`?(?=[\s.,:;)]|$)/g, "using send_message"],
  [/\bvia `?SendMessage`?(?=[\s.,:;)]|$)/g, "with send_message"],
  [/\bSendMessage tool\b/g, "send_message"],
  [/\bTaskList tool\b/g, "list_agents"],
  [/\bvia the Skill tool to\b/g, "using the corresponding Codex skill to"],
  [/\busing the Skill tool to\b/g, "using the corresponding Codex skill to"],
  [/\bInvoke via Skill tool\b/g, "Invoke using the corresponding Codex skill"],
  [/\bvia the Skill tool\b/g, "using the corresponding Codex skill"],
  [/\busing the Skill tool\b/g, "using the corresponding Codex skill"],
  [/\bSkill tool\b/g, "skill invocation"],
  [/\bTodoWrite\/TodoRead\b/g, "update_plan"],
  [/\bTodoWrite\b/g, "update_plan"],
  [/\bTodoRead\b/g, "update_plan"],
  [/\bQuestion tool\b/g, "direct chat questions"],
  [/\bRead tool\b/g, "shell reads or rg"],
  [/\bEdit\/MultiEdit\b/g, "apply_patch"],
  [/\bEdit tool\b/g, "apply_patch"],
  [/\bMultiEdit\b/g, "apply_patch"],
  [/\bsubagent_type\s*=\s*Explore\b/g, "agent_type=explorer"],
  [/\bsubagent_type\s*:\s*Explore\b/g, "agent_type: explorer"],
  [/\bExplore agents\b/g, "explorer subagents"],
  [/\bExplore agent\b/g, "explorer subagent"],
];

/**
 * Repair rules that only match text `CODEX_TOOL_NAME_SUBSTITUTIONS` already
 * produced (e.g. "direct chat question"); they never match raw source
 * content — see the "phrase repairs never match raw source vocabulary"
 * invariant test.
 * @type {Array<[RegExp, string]>}
 */
const CODEX_PHRASE_REPAIRS = [
  [
    /\b(Ask|ask) the user directly in chat to ask (users|the user)\b/g,
    "$1 $2 directly in chat",
  ],
  [/\bUse direct chat question\b/g, "Ask the user directly in chat"],
  [/\buse direct chat question\b/g, "ask the user directly in chat"],
  [/\busing direct chat question\b/g, "by asking the user directly in chat"],
  [/\bvia direct chat question\b/g, "by asking the user directly in chat"],
  [
    /\bAsk the user directly in chat to ask\b/g,
    "Ask the user directly in chat",
  ],
  [
    /\bask the user directly in chat to ask\b/g,
    "ask the user directly in chat",
  ],
  [
    /\bAsk the user directly in chat with (\d+) options\b/g,
    "Ask the user directly in chat with $1 concrete options",
  ],
];

/** @param {string} text @param {Array<[RegExp, string]>} replacements */
function applyReplacements(text, replacements) {
  let result = text;
  for (const [pattern, replacement] of replacements) {
    result = result.replace(pattern, replacement);
  }
  return result;
}

/** @param {string} text */
function normalizeCodexInstructionText(text) {
  let result = rewriteAskUserQuestionCodeBlocks(text);
  result = applyReplacements(result, CODEX_TOOL_NAME_SUBSTITUTIONS);
  result = applyReplacements(result, CODEX_PHRASE_REPAIRS);
  result = result.replace(
    /(^[ \t]*)Ask the user directly in chat:\n\s*\n\1Ask the user directly in chat:\n/gm,
    "$1Ask the user directly in chat:\n",
  );
  return result;
}

/**
 * @param {JsonObject} value
 * @returns {JsonObject}
 */
function cloneJson(value) {
  return JSON.parse(JSON.stringify(value));
}

module.exports = {
  convertClaudeToCodex,
  transformContentForCodex,
  CODEX_PHRASE_REPAIRS,
};
