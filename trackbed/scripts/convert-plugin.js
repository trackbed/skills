#!/usr/bin/env node
"use strict";

const { randomUUID } = require("node:crypto");
const fs = require("fs/promises");
const os = require("os");
const path = require("path");

const ERROR_CAUSE_DEPTH_LIMIT = 5;
const MARKETPLACE_DIR_NAME = ".trackbed-plugin-marketplaces";
const COMMAND_OPTIONS = {
  build: ["out"],
  install: ["codex-home", "marketplace-dir"],
  stats: ["json"],
  uninstall: ["codex-home", "marketplace-dir"],
};

/** @typedef {Record<string, string | boolean | string[]> & { _: string[] }} ParsedArgs */
/** @typedef {import("./convert-plugin/contracts").CodexBundle} CodexBundle */

async function main() {
  const argv = process.argv.slice(2);
  if (argv.length === 0 || isHelp(argv[0])) {
    printHelp(0);
    return;
  }

  const command = argv[0];
  const handlers = {
    build: runBuild,
    install: runInstall,
    stats: runStats,
    uninstall: runUninstall,
  };
  const handler = handlers[/** @type {keyof typeof handlers} */ (command)];
  if (!handler) {
    console.error(`Unknown command: ${command}`);
    printHelp(1);
    return;
  }
  const parsed = parseArgs(argv.slice(1));
  validateOptions(
    command,
    parsed,
    COMMAND_OPTIONS[/** @type {keyof typeof COMMAND_OPTIONS} */ (command)],
  );
  await handler(parsed);
}

/** @param {ParsedArgs} parsed */
async function runBuild(parsed) {
  const outputRoot = readPathOption(parsed, "out");
  if (!outputRoot) {
    throw new Error("build requires --out <dir>.");
  }
  const bundle = await loadCodexBundle(parsed, { forBuild: true });
  const {
    buildCodexMarketplace,
  } = require("./convert-plugin/codex-plugin-builder");
  const built = await buildCodexMarketplace(
    path.resolve(expandHome(outputRoot)),
    bundle,
  );
  console.log(
    `Built ${bundle.codexPlugin.name} ${bundle.codexPlugin.version} (${built.skillCount} skills) to ${built.marketplaceRoot}`,
  );
}

/** @param {ParsedArgs} parsed */
async function runInstall(parsed) {
  const codexHome = resolveCodexHome(parsed);
  const bundle = await loadCodexBundle(parsed, { forBuild: true });
  const marketplaceRoot = resolveMarketplaceRoot(parsed, codexHome, bundle);
  const { registerCodexPlugin } = require("./convert-plugin/codex-cli");

  await replaceMarketplace(marketplaceRoot, bundle);
  const installed = await registerCodexPlugin({
    codexHome,
    codexPlugin: bundle.codexPlugin,
    marketplaceRoot,
  });
  console.log(
    `Installed ${bundle.codexPlugin.name} ${bundle.codexPlugin.version} to ${installed.installedPath}`,
  );
}

/** @param {ParsedArgs} parsed */
async function runUninstall(parsed) {
  const codexHome = resolveCodexHome(parsed);
  const bundle = await loadCodexBundle(parsed);
  const marketplaceRoot = resolveMarketplaceRoot(parsed, codexHome, bundle);
  const {
    assertReplaceableMarketplaceRoot,
  } = require("./convert-plugin/codex-plugin-builder");
  const { unregisterCodexPlugin } = require("./convert-plugin/codex-cli");

  await assertReplaceableMarketplaceRoot(marketplaceRoot, bundle.codexPlugin);
  await unregisterCodexPlugin({
    codexHome,
    codexPlugin: bundle.codexPlugin,
    marketplaceRoot,
  });
  await fs.rm(marketplaceRoot, { force: true, recursive: true });
  await fs.rmdir(path.dirname(marketplaceRoot)).catch(() => {});
  console.log(`Uninstalled ${bundle.codexPlugin.name} from ${codexHome}`);
}

/** @param {ParsedArgs} parsed */
async function runStats(parsed) {
  const outputAsJson = readBooleanOption(parsed, "json");
  const bundle = await loadCodexBundle(parsed);
  const stats = {
    codex_skills: bundle.skillDirs.length + bundle.generatedSkills.length,
    agent_skills: bundle.agentSkills.length,
  };

  if (outputAsJson) {
    console.log(JSON.stringify(stats));
    return;
  }

  for (const [key, value] of Object.entries(stats)) {
    console.log(`${key}=${value}`);
  }
}

/**
 * @param {ParsedArgs} parsed
 * @param {{ forBuild?: boolean }} [options]
 * @returns {Promise<CodexBundle>}
 */
async function loadCodexBundle(parsed, { forBuild = false } = {}) {
  const pluginInput = parsed._[0] ?? process.cwd();
  const {
    convertClaudeToCodex,
  } = require("./convert-plugin/codex-transformer");
  const {
    loadClaudePlugin,
    resolvePluginInput,
  } = require("./convert-plugin/loader");
  const plugin = await loadClaudePlugin(await resolvePluginInput(pluginInput));
  const bundle = convertClaudeToCodex(plugin);
  return forBuild && bundle.codexPlugin.name !== "trackbed"
    ? withAvailableSharedRuntime(bundle)
    : bundle;
}

/**
 * Keep CLI conversion of other plugins compatible with the optional runtime
 * copies they had before the Trackbed runtime manifest became mandatory.
 *
 * @param {CodexBundle} bundle
 * @returns {Promise<CodexBundle>}
 */
async function withAvailableSharedRuntime(bundle) {
  const {
    filesystemErrorCode,
    pathExists,
  } = require("./convert-plugin/filesystem");
  const sharedScriptDirs = [];
  for (const dir of bundle.sharedScriptDirs) {
    if (!(await pathExists(dir.sourceDir))) continue;
    const executableFiles = [];
    for (const entry of dir.executableFiles ?? []) {
      const stats = await optionalEntry(path.join(dir.sourceDir, entry));
      if (stats?.isFile()) executableFiles.push(entry);
    }
    const dereferenceFiles = [];
    for (const entry of dir.dereferenceFiles ?? []) {
      if (await pathExists(path.join(dir.sourceDir, entry)))
        dereferenceFiles.push(entry);
    }
    sharedScriptDirs.push({ ...dir, dereferenceFiles, executableFiles });
  }
  const sharedScriptFiles = [];
  for (const file of bundle.sharedScriptFiles) {
    if (await pathExists(file.sourceFile)) sharedScriptFiles.push(file);
  }
  return { ...bundle, sharedScriptDirs, sharedScriptFiles };

  /** @param {string} entry */
  async function optionalEntry(entry) {
    return fs.lstat(entry).catch((error) => {
      if (
        filesystemErrorCode(error) !== "ENOENT" &&
        filesystemErrorCode(error) !== "ENOTDIR"
      )
        throw error;
    });
  }
}

/**
 * Build into a sibling temporary directory and swap it into place so a failed
 * build never leaves a half-written marketplace behind.
 *
 * @param {string} marketplaceRoot
 * @param {CodexBundle} bundle
 */
async function replaceMarketplace(marketplaceRoot, bundle) {
  const {
    assertReplaceableMarketplaceRoot,
    buildCodexMarketplace,
  } = require("./convert-plugin/codex-plugin-builder");
  await assertReplaceableMarketplaceRoot(marketplaceRoot, bundle.codexPlugin);
  const stagingRoot = path.join(
    path.dirname(marketplaceRoot),
    `.trackbed-build-${randomUUID()}`,
  );
  try {
    await buildCodexMarketplace(stagingRoot, bundle);
    await promoteMarketplace(stagingRoot, marketplaceRoot);
  } catch (error) {
    // Cleanup must not hide the recovery path if the filesystem stops accepting writes.
    await fs
      .rm(stagingRoot, { force: true, recursive: true })
      .catch((cleanupError) => {
        console.error(`Could not clean up ${stagingRoot}: ${cleanupError}`);
      });
    throw error;
  }
}

/** @param {string} stagingRoot @param {string} marketplaceRoot */
async function promoteMarketplace(stagingRoot, marketplaceRoot) {
  const { filesystemErrorCode } = require("./convert-plugin/filesystem");
  const backup = path.join(
    path.dirname(marketplaceRoot),
    `.trackbed-backup-${randomUUID()}`,
  );
  try {
    await fs.rename(marketplaceRoot, backup);
  } catch (error) {
    if (filesystemErrorCode(error) !== "ENOENT") throw error;
    return fs.rename(stagingRoot, marketplaceRoot);
  }

  try {
    await fs.rename(stagingRoot, marketplaceRoot);
  } catch (installError) {
    try {
      await fs.rename(backup, marketplaceRoot);
    } catch (restoreError) {
      throw new Error(
        `Could not restore marketplace. Previous marketplace preserved at ${backup}. Installation failed with ${installError}`,
        { cause: restoreError },
      );
    }
    throw installError;
  }
  try {
    await fs.rm(backup, { recursive: true, force: true });
  } catch (error) {
    throw new Error(
      `Marketplace replaced at ${marketplaceRoot}, but Codex registration has not run. Could not remove backup at ${backup}`,
      { cause: error },
    );
  }
}

/** @param {ParsedArgs} parsed @param {string} codexHome @param {CodexBundle} bundle */
function resolveMarketplaceRoot(parsed, codexHome, bundle) {
  const explicit = readPathOption(parsed, "marketplace-dir");
  if (explicit) return path.resolve(expandHome(explicit));
  return path.join(
    codexHome,
    MARKETPLACE_DIR_NAME,
    bundle.codexPlugin.marketplaceName,
  );
}

/** @param {string} command @param {ParsedArgs} parsed @param {string[]} allowed */
function validateOptions(command, parsed, allowed) {
  const allowedKeys = new Set(["_", ...allowed]);
  const unsupported = Object.keys(parsed).find((key) => !allowedKeys.has(key));
  if (unsupported) {
    throw new Error(`${command} does not support --${unsupported}.`);
  }
  if (parsed._.length > 1) {
    throw new Error(`${command} accepts at most one plugin name or path.`);
  }
  // Read path values eagerly so malformed options fail before plugin loading.
  readPathOption(parsed, "out");
  readPathOption(parsed, "marketplace-dir");
  readPathOption(parsed, "codex-home");
  readBooleanOption(parsed, "json");
}

/**
 * @param {ParsedArgs} parsed
 * @param {string} kebabKey
 */
function readPathOption(parsed, kebabKey) {
  const value = parsed[kebabKey];
  if (value === undefined) return undefined;
  if (typeof value !== "string" || !value.trim()) {
    throw new Error(`--${kebabKey} requires a directory.`);
  }
  return value.trim();
}

/**
 * @param {ParsedArgs} parsed
 * @param {string} kebabKey
 */
function readBooleanOption(parsed, kebabKey) {
  const value = parsed[kebabKey];
  if (value === undefined) return false;
  if (typeof value === "boolean") return value;
  const normalized =
    typeof value === "string" ? value.trim().toLowerCase() : "";
  if (["true", "1", "yes"].includes(normalized)) return true;
  if (["false", "0", "no"].includes(normalized)) return false;
  throw new Error(
    `--${kebabKey} requires a boolean value when one is provided.`,
  );
}

/** @param {ParsedArgs} parsed */
function resolveCodexHome(parsed) {
  const { defaultCodexHome } = require("./convert-plugin/codex-cli");
  const codexHome = readPathOption(parsed, "codex-home");
  return codexHome ? path.resolve(expandHome(codexHome)) : defaultCodexHome();
}

/** @param {number} exitCode */
function printHelp(exitCode) {
  const help = `Usage:
  scripts/convert-plugin.js build <plugin-name|path> --out <dir>
  scripts/convert-plugin.js install <plugin-name|path> [options]
  scripts/convert-plugin.js uninstall <plugin-name|path> [options]
  scripts/convert-plugin.js stats <plugin-name|path> [--json]

build writes a Codex plugin marketplace to --out (which must be empty or
absent). Register it with \`codex plugin marketplace add <dir>\` and install
with \`codex plugin add <plugin>@<plugin>\`.

install builds the marketplace under the Codex home and runs those two Codex
CLI commands. uninstall removes the plugin, its marketplace registration,
and the generated marketplace.

Options:
  --out <dir>             (build) Marketplace output directory
  --codex-home <dir>      Codex home (default: $CODEX_HOME or ~/.codex)
  --marketplace-dir <dir> Generated marketplace location
                          (default: <codex-home>/${MARKETPLACE_DIR_NAME}/<plugin>)
  --json                  (stats) print JSON instead of key=value lines

--json also accepts =true or =false (or 1/0, yes/no).

Stats fields:
  codex_skills            Number of Codex skills (skill directories plus generated command skills)
  agent_skills            Number of generated Codex agent skills
`;
  console.log(help);
  if (exitCode) process.exit(exitCode);
}

/** @param {string | undefined} value */
function isHelp(value) {
  return value === "-h" || value === "--help";
}

/** @param {string[]} argv @returns {ParsedArgs} */
function parseArgs(argv) {
  /** @type {ParsedArgs} */
  const result = { _: [] };
  for (let i = 0; i < argv.length; i += 1) {
    const arg = argv[i];
    if (arg.startsWith("--")) {
      const body = arg.slice(2);
      const separator = body.indexOf("=");
      if (separator !== -1) {
        result[body.slice(0, separator)] = body.slice(separator + 1);
        continue;
      }
      const next = argv[i + 1];
      if (next && !next.startsWith("-")) {
        result[body] = next;
        i += 1;
      } else {
        result[body] = true;
      }
      continue;
    }
    if (arg.startsWith("-")) {
      result[arg.slice(1)] = true;
      continue;
    }
    result._.push(arg);
  }
  return result;
}

/** @param {string} value */
function expandHome(value) {
  if (value === "~") return os.homedir();
  if (value.startsWith(`~${path.sep}`)) {
    return path.join(os.homedir(), value.slice(2));
  }
  return value;
}

/** @param {unknown} error */
function formatError(error) {
  if (!(error instanceof Error)) return error;

  /** @type {string[]} */
  const messages = [];
  /** @type {unknown} */
  let current = error;

  for (let depth = 0; depth < ERROR_CAUSE_DEPTH_LIMIT; depth += 1) {
    if (!(current instanceof Error)) break;

    const normalized = current.message.split(/\r?\n/, 1)[0].trim();
    const alreadyRendered = messages.some(
      (message) =>
        message === normalized ||
        message.endsWith(`: ${normalized}`) ||
        message.startsWith(`${normalized} `),
    );
    if (normalized && !alreadyRendered) {
      messages.push(normalized);
    }

    if (current.cause === undefined) break;
    current = current.cause;
  }

  return messages.join(": ");
}

main().catch((error) => {
  console.error(formatError(error));
  process.exit(1);
});
