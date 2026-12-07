// @ts-check
"use strict";

const fs = require("fs/promises");
const path = require("path");
const {
  rewriteCodexMarkdownResourcesFromSource,
} = require("./codex-markdown-resources");
const {
  copyDir,
  copyFile,
  ensureDir,
  filesystemErrorCode,
  pathExists,
  readText,
  resolveManagedChild,
  writeJson,
  writeText,
} = require("./filesystem");

/**
 * @typedef {import("./contracts").CodexBundle} CodexBundle
 * @typedef {import("./contracts").CodexMarkdownRewriter} CodexMarkdownRewriter
 * @typedef {import("./contracts").CodexPluginPackage} CodexPluginPackage
 * @typedef {import("./contracts").CodexSkillFile} CodexSkillFile
 * @typedef {{ marketplaceRoot: string, pluginRoot: string, skillCount: number }} BuiltCodexMarketplace
 */

const EXCLUDED_HOOK_SOURCE_FILES = new Set(["hook-state.json"]);
const SOURCE_SNAPSHOT_DIR = "references/sources-snapshot";
const SKILL_POLICY_FILE = path.join("agents", "openai.yaml");
const EXPLICIT_ONLY_SKILL_POLICY =
  "policy:\n  allow_implicit_invocation: false\n";
const HOOK_BOOTSTRAP_MARKER = "# trackbed hook bundle bootstrap";
const MARKETPLACE_MANIFEST = path.join(
  ".agents",
  "plugins",
  "marketplace.json",
);
const OWNERSHIP_MARKER = ".trackbed-plugin-marketplace.json";
const OWNERSHIP_GENERATOR = "trackbed";
const OWNERSHIP_MARKER_VERSION = 1;

/**
 * Write a Codex marketplace containing one native plugin built from the bundle.
 *
 * The output root must be absent or empty. The resulting tree is what
 * `codex plugin marketplace add <root>` consumes:
 *
 * ```text
 * <root>/.agents/plugins/marketplace.json
 * <root>/plugins/<name>/.codex-plugin/plugin.json
 * <root>/plugins/<name>/skills/<skill>/SKILL.md
 * <root>/plugins/<name>/skills/<skill>/agents/openai.yaml  explicit-only skills
 * <root>/plugins/<name>/scripts/...       shared runtime helpers
 * <root>/plugins/<name>/shared/...        shared skill references and assets
 * <root>/plugins/<name>/hooks/...         when hook packaging is eligible
 * ```
 *
 * @param {string} outputRoot
 * @param {CodexBundle} bundle
 * @returns {Promise<BuiltCodexMarketplace>}
 */
async function buildCodexMarketplace(outputRoot, bundle) {
  await assertEmptyOutputRoot(outputRoot);
  await validateSharedRuntimeSources(bundle);
  const codexPlugin = bundle.codexPlugin;
  const pluginRoot = resolveManagedChild(
    path.join(outputRoot, "plugins"),
    codexPlugin.name,
    "Codex plugin name",
  );

  await writeJson(
    path.join(pluginRoot, ".codex-plugin", "plugin.json"),
    codexPlugin.manifest,
  );
  const skillCount = await writeSkills(pluginRoot, bundle);
  await writeSharedRuntime(pluginRoot, bundle);
  if (codexPlugin.hooks) {
    await writeHooks(pluginRoot, codexPlugin);
  }
  await writeJson(
    path.join(outputRoot, MARKETPLACE_MANIFEST),
    marketplaceManifest(codexPlugin),
  );
  await writeJson(path.join(outputRoot, OWNERSHIP_MARKER), {
    generatedBy: OWNERSHIP_GENERATOR,
    markerVersion: OWNERSHIP_MARKER_VERSION,
    marketplaceName: codexPlugin.marketplaceName,
    pluginName: codexPlugin.name,
    pluginVersion: codexPlugin.version,
  });

  return { marketplaceRoot: outputRoot, pluginRoot, skillCount };
}

/** @param {string} outputRoot */
async function assertEmptyOutputRoot(outputRoot) {
  let entries;
  try {
    entries = await fs.readdir(outputRoot);
  } catch (error) {
    if (filesystemErrorCode(error) === "ENOENT") return;
    throw error;
  }
  if (entries.length > 0) {
    throw new Error(
      `Output directory ${outputRoot} is not empty; remove it or choose another --out directory.`,
    );
  }
}

/**
 * Allow replacement or removal of absent and empty directories. A populated
 * directory must match the marketplace, plugin, and current marker version.
 *
 * @param {string} marketplaceRoot
 * @param {CodexPluginPackage} codexPlugin
 */
async function assertReplaceableMarketplaceRoot(marketplaceRoot, codexPlugin) {
  let entries;
  try {
    entries = await fs.readdir(marketplaceRoot);
  } catch (error) {
    if (filesystemErrorCode(error) === "ENOENT") return;
    throw error;
  }
  if (entries.length === 0) return;
  const refusal = `Refusing to replace ${marketplaceRoot}: ownership could not be verified for ${codexPlugin.marketplaceName}. For an older install, remove its Codex marketplace registration and move its generated directory aside before retrying.`;
  let metadataPath = path.join(marketplaceRoot, MARKETPLACE_MANIFEST);
  let manifest;
  let ownership;
  try {
    manifest = JSON.parse(await readText(metadataPath));
    metadataPath = path.join(marketplaceRoot, OWNERSHIP_MARKER);
    ownership = JSON.parse(await readText(metadataPath));
  } catch (error) {
    throw new Error(`${refusal} Could not read ${metadataPath}`, {
      cause: error,
    });
  }
  const owned =
    ownership?.generatedBy === OWNERSHIP_GENERATOR &&
    ownership?.markerVersion === OWNERSHIP_MARKER_VERSION &&
    ownership?.marketplaceName === codexPlugin.marketplaceName &&
    ownership?.pluginName === codexPlugin.name &&
    typeof ownership?.pluginVersion === "string";
  if (!owned || manifest?.name !== codexPlugin.marketplaceName) {
    throw new Error(refusal);
  }
}

/** @param {string} pluginRoot @param {CodexBundle} bundle */
async function writeSkills(pluginRoot, bundle) {
  const skillsRoot = path.join(pluginRoot, "skills");
  await ensureDir(skillsRoot);
  const { rewriteMarkdown } = bundle;
  /** @type {Set<string>} */
  const written = new Set();
  /** @param {CodexSkillFile} skill */
  const targetDirFor = (skill) => {
    if (written.has(skill.name)) {
      throw new Error(`Duplicate Codex skill name: ${skill.name}`);
    }
    written.add(skill.name);
    return resolveManagedChild(skillsRoot, skill.name, "skill name");
  };

  for (const skill of bundle.skillDirs) {
    const targetDir = targetDirFor(skill);
    await copyDir(skill.sourceDir, targetDir, {
      filter: ({ relativePath }) => relativePath !== SOURCE_SNAPSHOT_DIR,
    });
    await writeSkillFile(targetDir, skill, rewriteMarkdown);
    await rewriteCodexMarkdownResourcesFromSource(
      skill.sourceDir,
      targetDir,
      rewriteMarkdown,
    );
  }
  for (const skill of [...bundle.generatedSkills, ...bundle.agentSkills]) {
    await writeSkillFile(targetDirFor(skill), skill, rewriteMarkdown);
  }
  return written.size;
}

/** @param {string} targetDir @param {CodexSkillFile} skill @param {CodexMarkdownRewriter} rewriteMarkdown */
async function writeSkillFile(targetDir, skill, rewriteMarkdown) {
  await writeText(
    path.join(targetDir, "SKILL.md"),
    rewriteMarkdown(skill) + "\n",
  );
  if (skill.allowImplicitInvocation === false) {
    await writeText(
      path.join(targetDir, SKILL_POLICY_FILE),
      EXPLICIT_ONLY_SKILL_POLICY,
    );
  }
}

/** @param {CodexBundle} bundle */
async function validateSharedRuntimeSources(bundle) {
  for (const {
    sourceDir,
    dereferenceFiles,
    executableFiles,
  } of bundle.sharedScriptDirs) {
    await requireSharedRuntimeSource(sourceDir, "directory");
    const fileLinks = new Set(dereferenceFiles ?? []);
    const requiredFiles = new Set([...(executableFiles ?? []), ...fileLinks]);
    for (const file of requiredFiles) {
      const segments = file.split("/");
      let source = sourceDir;
      for (const [index, segment] of segments.entries()) {
        source = path.join(source, segment);
        const kind = index === segments.length - 1 ? "file" : "directory";
        const stat =
          kind === "file" && fileLinks.has(file) ? fs.stat : fs.lstat;
        await requireSharedRuntimeSource(source, kind, stat);
      }
    }
  }
  for (const { sourceFile } of bundle.sharedScriptFiles) {
    await requireSharedRuntimeSource(sourceFile, "file");
  }
}

/**
 * @param {string} source
 * @param {"directory" | "file"} kind
 * @param {typeof fs.stat} [stat]
 */
async function requireSharedRuntimeSource(source, kind, stat = fs.stat) {
  const stats = await stat(source).catch((error) => {
    if (filesystemErrorCode(error) !== "ENOENT") throw error;
    throw new Error(`Missing Codex runtime ${kind}: ${source}`);
  });
  if (!(kind === "directory" ? stats.isDirectory() : stats.isFile())) {
    throw new Error(`Expected a Codex runtime ${kind} at ${source}`);
  }
}

/** @param {string} pluginRoot @param {CodexBundle} bundle */
async function writeSharedRuntime(pluginRoot, bundle) {
  for (const sharedScriptDir of bundle.sharedScriptDirs) {
    const targetDir = resolveManagedChild(
      pluginRoot,
      sharedScriptDir.targetDir,
      "shared script directory",
    );
    const dereferenceFiles = new Set(sharedScriptDir.dereferenceFiles ?? []);
    await copyDir(sharedScriptDir.sourceDir, targetDir, {
      executableFiles: sharedScriptDir.executableFiles,
      filter: ({ relativePath }) => !dereferenceFiles.has(relativePath),
    });
    for (const file of dereferenceFiles) {
      await copyFile(
        path.join(sharedScriptDir.sourceDir, file),
        resolveManagedChild(targetDir, file, "shared script file"),
        {
          mode: sharedScriptDir.executableFiles?.includes(file)
            ? 0o755
            : undefined,
        },
      );
    }
    if (sharedScriptDir.rewriteMarkdown) {
      await rewriteCodexMarkdownResourcesFromSource(
        sharedScriptDir.sourceDir,
        targetDir,
        bundle.rewriteMarkdown,
      );
    }
  }
  for (const sharedScriptFile of bundle.sharedScriptFiles) {
    await copyFile(
      sharedScriptFile.sourceFile,
      resolveManagedChild(
        pluginRoot,
        sharedScriptFile.targetPath,
        "shared script file",
      ),
      { mode: sharedScriptFile.executable ? 0o755 : undefined },
    );
  }
}

/** @param {string} pluginRoot @param {CodexPluginPackage} codexPlugin */
async function writeHooks(pluginRoot, codexPlugin) {
  const hooksRoot = path.join(pluginRoot, "hooks");
  if (await pathExists(codexPlugin.hookSourceDir)) {
    await copyDir(codexPlugin.hookSourceDir, hooksRoot, {
      filter: ({ entry, relativePath }) =>
        !entry.isFile() || !EXCLUDED_HOOK_SOURCE_FILES.has(relativePath),
    });
  }
  await writeJson(path.join(hooksRoot, "hooks.json"), codexPlugin.hooks);
  await bootstrapHookScripts(hooksRoot, pluginRoot);
}

/**
 * Prepend a plugin-root bootstrap to every hook shell script so the scripts
 * also run when the host does not export `CLAUDE_PLUGIN_ROOT` (Codex sets it
 * for plugin hooks, but subagent shells have been observed without it).
 *
 * @param {string} rootDir @param {string} pluginRoot
 */
async function bootstrapHookScripts(rootDir, pluginRoot) {
  if (!(await pathExists(rootDir))) return;

  const entries = await fs.readdir(rootDir, { withFileTypes: true });
  for (const entry of entries) {
    const fullPath = path.join(rootDir, entry.name);
    if (entry.isDirectory()) {
      await bootstrapHookScripts(fullPath, pluginRoot);
      continue;
    }
    if (!entry.isFile() || path.extname(entry.name) !== ".sh") {
      continue;
    }

    const relativePluginRoot = (
      path.relative(path.dirname(fullPath), pluginRoot) || "."
    )
      .split(path.sep)
      .join("/");
    const bootstrapLines = [
      `${HOOK_BOOTSTRAP_MARKER} start`,
      'if [ -z "${CLAUDE_PLUGIN_ROOT:-}" ]; then',
      '  _claude_hook_source="${BASH_SOURCE:-$0}"',
      '  _claude_hook_dir="$(CDPATH= cd -- "$(dirname -- "$_claude_hook_source")" && pwd)"',
      `  CLAUDE_PLUGIN_ROOT="$(CDPATH= cd -- "$_claude_hook_dir/${relativePluginRoot}" && pwd)"`,
      "fi",
      "export CLAUDE_PLUGIN_ROOT",
      "unset _claude_hook_source _claude_hook_dir",
      `${HOOK_BOOTSTRAP_MARKER} end`,
    ];
    const source = await readText(fullPath);
    if (source.includes(HOOK_BOOTSTRAP_MARKER)) continue;

    const lineEnding = source.includes("\r\n") ? "\r\n" : "\n";
    const lines = source.split(/\r?\n/);
    const insertIndex = lines[0]?.startsWith("#!") ? 1 : 0;
    lines.splice(insertIndex, 0, ...bootstrapLines);
    await writeText(fullPath, lines.join(lineEnding));
  }
}

/** @param {CodexPluginPackage} codexPlugin */
function marketplaceManifest(codexPlugin) {
  return {
    name: codexPlugin.marketplaceName,
    interface: {
      displayName: codexPlugin.manifest.name,
    },
    plugins: [
      {
        name: codexPlugin.name,
        source: {
          source: "local",
          path: `./plugins/${codexPlugin.name}`,
        },
        policy: {
          installation: "AVAILABLE",
          authentication: "ON_INSTALL",
        },
        category: "Productivity",
      },
    ],
  };
}

module.exports = {
  assertReplaceableMarketplaceRoot,
  buildCodexMarketplace,
};
