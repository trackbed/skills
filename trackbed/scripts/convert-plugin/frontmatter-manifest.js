// @ts-check
"use strict";

const { spawn } = require("child_process");
const crypto = require("crypto");
const path = require("path");
const { splitFrontmatter } = require("./frontmatter");
const {
  isJsonObject,
  parseJson,
  pathExists,
  readJsonObject,
  readText,
} = require("./filesystem");

/**
 * @typedef {import("./contracts").JsonObject} JsonObject
 * @typedef {{ data: JsonObject, body: string }} ComponentSource
 * @typedef {{ file: string, relativePath: string, body: string, sha256: string }} ComponentFile
 */

const FRONTMATTER_MANIFEST_PATH = path.join(
  "docs",
  "frontmatter-manifest.json",
);
const MANIFEST_GENERATOR = path.join(
  __dirname,
  "..",
  "generate-frontmatter-manifest.py",
);
const PYTHON_BIN = "python3";

/**
 * Reads each component's body from its file and its decoded frontmatter from
 * the plugin's frontmatter manifest. When the manifest is missing or any entry
 * no longer matches its file's frontmatter, the linter's parser regenerates
 * the affected entries through Python.
 *
 * @param {string} root
 * @param {string[]} files
 * @returns {Promise<Map<string, ComponentSource>>}
 */
async function loadComponentSources(root, files) {
  /** @type {Map<string, ComponentSource>} */
  const sources = new Map();
  if (files.length === 0) return sources;

  const componentFiles = await readComponentFiles(root, files);
  let entries = await readManifestEntries(root);
  const stale = staleComponentPaths(componentFiles, entries);
  if (stale.length > 0) {
    const generated = await generateManifestEntries(root, stale);
    entries = { ...entries, ...generated };
    const [changed] = staleComponentPaths(componentFiles, entries);
    if (changed !== undefined) {
      throw new Error(
        `${path.join(root, changed)}: frontmatter changed while generating the manifest. Run the converter again.`,
      );
    }
  }

  for (const component of componentFiles) {
    const entry = entries[component.relativePath];
    if (!isJsonObject(entry) || !isJsonObject(entry.frontmatter)) {
      throw new Error(
        `${component.file}: the frontmatter manifest has no entry for this component.`,
      );
    }
    sources.set(component.file, {
      data: entry.frontmatter,
      body: component.body,
    });
  }
  return sources;
}

/**
 * Lists the components whose committed manifest entry is missing or stale.
 *
 * @param {string} root
 * @param {string[]} files
 * @returns {Promise<string[]>}
 */
async function staleManifestComponents(root, files) {
  return staleComponentPaths(
    await readComponentFiles(root, files),
    await readManifestEntries(root),
  );
}

/** @param {string} root @param {string[]} files @returns {Promise<ComponentFile[]>} */
async function readComponentFiles(root, files) {
  /** @type {ComponentFile[]} */
  const componentFiles = [];
  for (const file of files) {
    const { frontmatter, body } = splitFrontmatter(await readText(file));
    componentFiles.push({
      file,
      relativePath: path.relative(root, file).split(path.sep).join("/"),
      body,
      sha256: crypto
        .createHash("sha256")
        .update(frontmatter ?? "", "utf8")
        .digest("hex"),
    });
  }
  return componentFiles;
}

/** @param {string} root @returns {Promise<JsonObject>} */
async function readManifestEntries(root) {
  const manifestPath = path.join(root, FRONTMATTER_MANIFEST_PATH);
  if (!(await pathExists(manifestPath))) return {};
  const manifest = await readJsonObject(manifestPath, "Frontmatter manifest");
  return isJsonObject(manifest.components) ? manifest.components : {};
}

/** @param {ComponentFile[]} componentFiles @param {JsonObject} entries */
function staleComponentPaths(componentFiles, entries) {
  return componentFiles
    .filter((component) => {
      const entry = entries[component.relativePath];
      return !(
        isJsonObject(entry) &&
        entry.frontmatter_sha256 === component.sha256 &&
        isJsonObject(entry.frontmatter)
      );
    })
    .map((component) => component.relativePath);
}

/**
 * @param {string} root
 * @param {string[]} relativePaths
 * @returns {Promise<JsonObject>}
 */
async function generateManifestEntries(root, relativePaths) {
  const args = [
    MANIFEST_GENERATOR,
    "--plugin-root",
    root,
    "--stdout",
    "--",
    ...relativePaths,
  ];
  const { status, stdout, stderr } = await runPython(args, root);
  if (status !== 0) {
    const detail = stderr.trim().split(/\r?\n/).at(-1);
    throw new Error(
      `Generating the frontmatter manifest for ${root} failed (exit ${status ?? "signal"})${detail ? `: ${detail}` : ""}`,
    );
  }
  const manifest = parseJson(stdout, `${MANIFEST_GENERATOR} (stdout)`);
  if (!isJsonObject(manifest) || !isJsonObject(manifest.components)) {
    throw new Error(
      `Generating the frontmatter manifest for ${root} returned no components.`,
    );
  }
  return manifest.components;
}

/**
 * @param {string[]} args
 * @param {string} root
 * @returns {Promise<{ status: number | null, stdout: string, stderr: string }>}
 */
function runPython(args, root) {
  return new Promise((resolve, reject) => {
    const child = spawn(PYTHON_BIN, args, {
      stdio: ["ignore", "pipe", "pipe"],
    });
    let stdout = "";
    let stderr = "";
    child.stdout.setEncoding("utf8");
    child.stderr.setEncoding("utf8");
    child.stdout.on("data", (chunk) => {
      stdout += chunk;
    });
    child.stderr.on("data", (chunk) => {
      stderr += chunk;
    });
    child.on("error", (error) => {
      if (/** @type {NodeJS.ErrnoException} */ (error).code === "ENOENT") {
        reject(
          new Error(
            `${path.join(root, FRONTMATTER_MANIFEST_PATH)} is missing or out of date, and regenerating it needs ${PYTHON_BIN}, which was not found on PATH. Install Python 3.10+ and convert again.`,
            { cause: error },
          ),
        );
        return;
      }
      reject(error);
    });
    child.on("close", (status) => resolve({ status, stdout, stderr }));
  });
}

module.exports = {
  FRONTMATTER_MANIFEST_PATH,
  loadComponentSources,
  staleManifestComponents,
};
