"use strict";

const fs = require("fs/promises");
const path = require("path");

/** @typedef {import("./contracts").JsonObject} JsonObject */
/**
 * @typedef {{ entry: import("fs").Dirent, relativePath: string, sourcePath: string, targetPath: string }} CopyFilterContext
 * @typedef {(context: CopyFilterContext) => boolean | Promise<boolean>} CopyFilter
 */

/** @param {string} root @param {string} entry @param {string} label */
function resolveManagedChild(root, entry, label) {
  const resolvedRoot = path.resolve(root);
  const resolvedPath = path.resolve(root, entry);
  const childPrefix = resolvedRoot.endsWith(path.sep)
    ? resolvedRoot
    : resolvedRoot + path.sep;
  if (resolvedPath === resolvedRoot || !resolvedPath.startsWith(childPrefix)) {
    throw new Error(`Invalid ${label}: ${entry}`);
  }
  return resolvedPath;
}

/** @param {string} root @param {string} entry @param {string} label */
function resolveWithinRoot(root, entry, label) {
  const resolvedRoot = path.resolve(root);
  const resolvedPath = path.resolve(root, entry);
  if (
    resolvedPath === resolvedRoot ||
    resolvedPath.startsWith(resolvedRoot + path.sep)
  ) {
    return resolvedPath;
  }
  throw new Error(
    `Invalid ${label}: ${entry}. Paths must stay within the plugin root.`,
  );
}

/** @param {string} file */
async function readText(file) {
  return fs.readFile(file, "utf8");
}

/** @param {string} file @param {string} content */
async function writeText(file, content) {
  await ensureDir(path.dirname(file));
  await fs.writeFile(file, content, "utf8");
}

/**
 * @param {string} file
 * @returns {Promise<unknown>}
 */
async function readJson(file) {
  const raw = await readText(file);
  return JSON.parse(raw);
}

/**
 * @param {unknown} value
 * @returns {value is JsonObject}
 */
function isJsonObject(value) {
  return value !== null && typeof value === "object" && !Array.isArray(value);
}

/**
 * @param {unknown} value
 * @param {string} label
 * @returns {JsonObject}
 */
function requireJsonObject(value, label) {
  if (isJsonObject(value)) return value;
  throw new Error(
    `${label} must be a JSON object; received ${jsonValueKind(value)}.`,
  );
}

/**
 * @param {string} file
 * @param {string} [label]
 * @returns {Promise<JsonObject>}
 */
async function readJsonObject(file, label = "JSON document") {
  return requireJsonObject(await readJson(file), `${file}: ${label}`);
}

/** @param {unknown} value */
function jsonValueKind(value) {
  if (value === null) return "null";
  if (Array.isArray(value)) return "array";
  return typeof value;
}

/** @param {string} file @param {unknown} data */
async function writeJson(file, data) {
  const content = JSON.stringify(data, null, 2) + "\n";
  await writeText(file, content);
}

/** @param {string} dir */
async function ensureDir(dir) {
  await fs.mkdir(dir, { recursive: true });
}

/** @param {string} filePath */
async function pathExists(filePath) {
  try {
    await fs.access(filePath);
    return true;
  } catch (error) {
    if (filesystemErrorCode(error) === "ENOENT") return false;
    throw contextualizeFilesystemError("check path", filePath, error);
  }
}

/** @param {string} operation @param {string} filePath @param {unknown} error */
function contextualizeFilesystemError(operation, filePath, error) {
  const detail = error instanceof Error ? error.message : String(error);
  const contextualError = Object.assign(
    new Error(`Failed to ${operation} ${filePath}: ${detail}`, {
      cause: error,
    }),
    {
      code: filesystemErrorCode(error),
      path: filePath,
    },
  );
  return contextualError;
}

/** @param {unknown} error */
function filesystemErrorCode(error) {
  if (error && typeof error === "object" && "code" in error) {
    const code = /** @type {{ code?: unknown }} */ (error).code;
    return typeof code === "string" ? code : undefined;
  }
  return undefined;
}

/**
 * @param {string} sourceDir
 * @param {string} targetDir
 * @param {{ dereferenceFiles?: string[], executableFiles?: string[], filter?: CopyFilter }} [options]
 */
async function copyDir(sourceDir, targetDir, options = {}) {
  const dereferenceFiles = new Set(options.dereferenceFiles ?? []);
  const executableFiles = new Set(options.executableFiles ?? []);
  const filter = options.filter ?? (() => true);
  await copyDirEntries(
    sourceDir,
    targetDir,
    "",
    filter,
    executableFiles,
    dereferenceFiles,
  );
}

/**
 * @param {string} sourceDir
 * @param {string} targetDir
 * @param {string} prefix
 * @param {CopyFilter} filter
 * @param {Set<string>} executableFiles
 * @param {Set<string>} dereferenceFiles
 */
async function copyDirEntries(
  sourceDir,
  targetDir,
  prefix,
  filter,
  executableFiles,
  dereferenceFiles,
) {
  await ensureDir(targetDir);
  const entries = await fs.readdir(sourceDir, { withFileTypes: true });
  for (const entry of entries) {
    const sourcePath = path.join(sourceDir, entry.name);
    const targetPath = path.join(targetDir, entry.name);
    const relativePath = prefix ? `${prefix}/${entry.name}` : entry.name;
    if (!(await filter({ entry, relativePath, sourcePath, targetPath }))) {
      continue;
    }
    if (entry.isDirectory()) {
      await copyDirEntries(
        sourcePath,
        targetPath,
        relativePath,
        filter,
        executableFiles,
        dereferenceFiles,
      );
    } else if (
      entry.isFile() ||
      (entry.isSymbolicLink() && dereferenceFiles.has(relativePath))
    ) {
      await ensureDir(path.dirname(targetPath));
      await fs.copyFile(sourcePath, targetPath);
      if (executableFiles.has(relativePath)) {
        await fs.chmod(targetPath, 0o755);
      }
    }
  }
}

/**
 * @param {string} sourcePath
 * @param {string} targetPath
 * @param {{ mode?: number }} [options]
 */
async function copyFile(sourcePath, targetPath, options = {}) {
  await ensureDir(path.dirname(targetPath));
  await fs.copyFile(sourcePath, targetPath);
  if (options.mode !== undefined) {
    await fs.chmod(targetPath, options.mode);
  }
}

module.exports = {
  copyDir,
  copyFile,
  ensureDir,
  filesystemErrorCode,
  isJsonObject,
  pathExists,
  readJson,
  readJsonObject,
  readText,
  requireJsonObject,
  resolveManagedChild,
  resolveWithinRoot,
  writeJson,
  writeText,
};
