export type JsonObject = Record<string, unknown>;

/**
 * `.claude-plugin/plugin.json` as read from disk. The fields stay `unknown`
 * because nothing validates the file as a whole: each reader checks or converts
 * the field it uses.
 */
export interface ClaudePluginManifest extends JsonObject {
  agents?: unknown;
  commands?: unknown;
  skills?: unknown;
  hooks?: unknown;
  mcpServers?: unknown;
  name?: unknown;
  version?: unknown;
  description?: unknown;
  author?: unknown;
}

export interface ClaudeAgent {
  /** The frontmatter name, or the file name without `.md` when it has none. */
  name: string;
  description?: string;
  capabilities?: string[];
  model?: unknown;
  body: string;
  sourcePath?: string;
}

export interface ClaudeCommand {
  /** The frontmatter name, or the file name without `.md` when it has none. */
  name: string;
  description?: unknown;
  argumentHint?: unknown;
  model?: unknown;
  allowedTools?: string[];
  disableModelInvocation?: unknown;
  body: string;
  sourcePath?: string;
}

export interface ClaudeSkill {
  name: string;
  description?: string;
  argumentHint?: string;
  model?: unknown;
  allowedTools?: string[];
  disableModelInvocation?: boolean;
  userInvocable?: boolean;
  platforms?: string[];
  body: string;
  sourceDir: string;
  skillPath?: string;
}

export interface ClaudePlugin {
  root: string;
  manifest: ClaudePluginManifest;
  agents: ClaudeAgent[];
  commands: ClaudeCommand[];
  skills: ClaudeSkill[];
  hooks?: JsonObject;
  mcpServers?: CodexMcpServers;
}

interface CodexSkillMetadata {
  name: string;
  /**
   * `false` when the source sets `disable-model-invocation: true`. Codex
   * ignores that frontmatter key, so the builder writes the skill's
   * `agents/openai.yaml` with `policy.allow_implicit_invocation: false`;
   * Codex then runs the skill only when the user names it with `$name`.
   * Omitted keeps Codex's default (implicit invocation allowed).
   */
  allowImplicitInvocation?: boolean;
}

export interface CodexSourceSkillFile extends CodexSkillMetadata {
  kind: "source";
  body: string;
  frontmatter: Record<string, unknown>;
  sourceDir: string;
}

export interface CodexGeneratedSkillFile extends CodexSkillMetadata {
  kind: "generated";
  content: string;
}

export type CodexSkillFile = CodexSourceSkillFile | CodexGeneratedSkillFile;
export type CodexMarkdownRewriter = (
  markdown: string | CodexSkillFile,
) => string;

/** The `.codex-plugin/plugin.json` manifest Codex reads from the built plugin. */
export interface CodexPluginManifest extends JsonObject {
  name: string;
  version: string;
  description: string;
  skills: string;
  hooks?: string;
  mcpServers?: CodexMcpServers;
  author?: unknown;
}

/**
 * The native Codex plugin package produced from one Claude plugin. Codex
 * installs it from the generated marketplace into
 * `<codex-home>/<cacheRelativePath>`.
 */
export interface CodexPluginPackage {
  name: string;
  marketplaceName: string;
  version: string;
  manifest: CodexPluginManifest;
  /** Present only when hook packaging is eligible. */
  hooks?: JsonObject;
  hookSourceDir: string;
  cacheRelativePath: string;
}

/** Plugin-relative paths used for both the source and the packaged runtime. */
export interface SharedRuntimeManifest {
  directories: Array<{
    path: string;
    dereferenceFiles?: string[];
    executableFiles?: string[];
    rewriteMarkdown?: boolean;
  }>;
  files: Array<{ path: string; executable?: boolean }>;
}

export interface SharedScriptDir {
  dereferenceFiles?: string[];
  executableFiles?: string[];
  /** Rewrite copied Markdown for Codex the way skill-local references are. */
  rewriteMarkdown?: boolean;
  sourceDir: string;
  targetDir: string;
}

export interface SharedScriptFile {
  executable?: boolean;
  sourceFile: string;
  targetPath: string;
}

export interface CodexMcpServer extends JsonObject {
  command?: string;
  args?: string[];
  env?: Record<string, string>;
  url?: string;
  headers?: Record<string, string>;
}

export type CodexMcpServers = Record<string, CodexMcpServer>;

export interface CodexBundle {
  sharedScriptDirs: SharedScriptDir[];
  sharedScriptFiles: SharedScriptFile[];
  skillDirs: CodexSourceSkillFile[];
  generatedSkills: CodexGeneratedSkillFile[];
  agentSkills: CodexGeneratedSkillFile[];
  rewriteMarkdown: CodexMarkdownRewriter;
  mcpServers?: CodexMcpServers;
  codexPlugin: CodexPluginPackage;
}
