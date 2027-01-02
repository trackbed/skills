// @ts-check
"use strict";

// Release check for Trackbed. Compare the checked source manifest directly to
// the staged plugin so omissions in the loader or bundle cannot cancel out.
const assert = require("node:assert/strict");
const fs = require("node:fs/promises");
const path = require("node:path");
const YAML = require("yaml");
const {
  pathExists,
  readJsonObject,
  readText,
  requireJsonObject,
} = require("./filesystem");
const { codexName, normalizeName, splitFrontmatter } = require("./frontmatter");

/** @typedef {import("./contracts").JsonObject} JsonObject */

/** @param {unknown} value @param {string} label */
function flag(value, label) {
  if (typeof value === "boolean") return value;
  if (typeof value === "string" && /^(true|false)$/i.test(value.trim()))
    return value.trim().toLowerCase() === "true";
  throw new Error(`${label}: expected a boolean`);
}

/** @param {JsonObject} components */
function expectedSkills(components) {
  /** @type {Map<string, {source:string, visible:boolean|undefined, deny:boolean|undefined}>} */
  const expected = new Map();
  // A platform exclusion also suppresses a legacy command for that skill.
  const excluded = new Set();
  // Read skills before commands regardless of the manifest's key order.
  const entries = Object.entries(components);
  const commands = entries.filter(([source]) => source.startsWith("commands/"));
  const others = entries.filter(([source]) => !source.startsWith("commands/"));
  for (const [source, entry] of [...others, ...commands]) {
    const fields = requireJsonObject(
      requireJsonObject(entry, source).frontmatter,
      source,
    );
    const name = String(fields.name ?? path.basename(source, ".md"));
    assert(
      !name.startsWith("trackbed:"),
      `${source}: host supplies the trackbed: prefix`,
    );
    const skill = source.startsWith("skills/");
    const command = source.startsWith("commands/");
    if (skill) {
      assert.equal(
        source,
        `skills/${name}/SKILL.md`,
        `${source}: folder must match ${name}`,
      );
      const platforms = fields["trackbed-platforms"];
      if (
        Array.isArray(platforms) &&
        !platforms.some((p) => String(p).toLowerCase() === "codex")
      ) {
        excluded.add(normalizeName(name));
        continue;
      }
    }
    if (command && excluded.has(normalizeName(name))) continue;
    const folder = skill ? name : codexName(name);
    assert(
      !expected.has(folder),
      `${source}: ambiguous Codex folder ${folder}`,
    );
    const disabled = fields["disable-model-invocation"];
    const deny =
      skill || (command && disabled !== undefined)
        ? flag(disabled, source)
        : undefined;
    const visible = skill
      ? flag(fields["user-invocable"], source)
      : command
        ? true
        : undefined;
    expected.set(folder, { source, visible, deny });
  }
  return expected;
}

/** @param {string} file @param {string} content */
function parseYaml(file, content) {
  try {
    return requireJsonObject(YAML.parse(content), file);
  } catch (error) {
    throw new Error(`${file}: ${error}`, { cause: error });
  }
}

/** @param {string} pluginRoot @param {JsonObject} components */
async function checkInvocation(pluginRoot, components) {
  const manifest = await readJsonObject(
    path.join(pluginRoot, ".codex-plugin/plugin.json"),
  );
  assert.equal(manifest.name, "trackbed");
  assert.equal(manifest.skills, "./skills/");
  const root = path.join(pluginRoot, "skills");
  const expected = expectedSkills(components);
  const folders = new Set(await fs.readdir(root));
  for (const name of folders)
    assert(expected.has(name), `Unexpected Codex skill folder: ${name}`);
  for (const [name, { source, visible, deny }] of expected) {
    assert(folders.has(name), `${source}: missing Codex skill folder ${name}`);
    const file = path.join(root, name, "SKILL.md");
    const { frontmatter } = splitFrontmatter(await readText(file));
    const emitted = parseYaml(file, frontmatter ?? "");
    const label = `${source} → ${file}`;
    assert(
      typeof emitted.description === "string" && emitted.description.trim(),
      `${label}: expected a nonblank description`,
    );
    assert.equal(emitted.name, name, `${label}: expected name ${name}`);
    assert.equal(
      emitted["user-invocable"],
      visible,
      `${label}: expected user-invocable ${visible}`,
    );
    assert.equal(
      emitted["disable-model-invocation"],
      deny,
      `${label}: expected disable-model-invocation ${deny}`,
    );
    const policy = path.join(root, name, "agents/openai.yaml");
    const yaml = (await pathExists(policy))
      ? parseYaml(policy, await readText(policy))
      : undefined;
    if (deny) {
      // Codex discards the entire sidecar if another field has an invalid type.
      assert.deepEqual(
        yaml,
        { policy: { allow_implicit_invocation: false } },
        `${source} → ${policy}: expected only the explicit invocation policy`,
      );
    } else if (yaml?.policy !== undefined) {
      assert.equal(
        requireJsonObject(yaml.policy, policy).allow_implicit_invocation,
        undefined,
        `${source} → ${policy}: expected allow_implicit_invocation unset`,
      );
    }
  }
}

if (require.main === module) {
  const { components } = require("../../docs/frontmatter-manifest.json");
  checkInvocation(process.argv[2], components).catch((error) => {
    console.error(error);
    process.exitCode = 1;
  });
}
module.exports = { checkInvocation };
