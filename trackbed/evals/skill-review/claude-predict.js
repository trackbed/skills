#!/usr/bin/env node
// @ts-check
"use strict";

const path = require("node:path");
const { classifyAssistantError, classifyApiError } = require("./credit-pool");
const { readJson, record } = require("./eval-state");
const { predictWithPool, runAdapter, runAttempt } = require("./live-predict");
const { PROVIDERS } = require("./providers");
const {
  PROFILE,
  TOOLS,
  EvalFailure,
  toolAllowed,
} = require("./review-profile");

/** @typedef {import('./live-types').AdapterContext} AdapterContext */
/** @typedef {import('./live-predict').SessionConfig} SessionConfig */
/** @typedef {import("./live-predict").StagedCase} StagedCase */
/** @typedef {import("./live-types").Attempt} Attempt */
/** @typedef {{initialized: boolean, invoked: boolean, failure: string | null, prediction: string | null}} SessionEvidence */
/** @typedef {import('@anthropic-ai/claude-agent-sdk').Options} SDKOptions */
/** @typedef {AsyncIterable<unknown> & {close: () => void}} Query */
/** @typedef {(args: {prompt: string, options: SDKOptions}) => Query} QueryFunction */
/** @typedef {{query?: QueryFunction, now?: () => number}} Dependencies */
// This SDK normalizes ':' within a skill name to '-' when qualifying a plugin skill.
const SKILL = "eval-review:skill-review";

function runtimeVersion() {
  return String(
    record(
      readJson(
        path.join(
          path.dirname(require.resolve("@anthropic-ai/claude-agent-sdk")),
          "package.json",
        ),
      ),
    ).version,
  );
}

/** @param {string} key @param {string} auth @param {NodeJS.ProcessEnv} parent */
function childEnvironment(key, auth, parent) {
  // SDK 0.3.310 replaces (rather than merges) its subprocess environment.
  return {
    PATH: parent.PATH || "/usr/bin:/bin",
    LANG: "en_US.UTF-8",
    ANTHROPIC_API_KEY: key,
    CLAUDE_CONFIG_DIR: auth,
    CLAUDE_AGENT_SDK_CLIENT_APP: "trackbed-skill-review-evals/1.0.0",
    CLAUDE_CODE_MAX_RETRIES: "2",
    CLAUDE_CODE_NONSTREAMING_TIMEOUT_RETRIES: "0",
    CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC: "1",
    ...(parent.RUNNER_TRACKING_ID
      ? { RUNNER_TRACKING_ID: parent.RUNNER_TRACKING_ID }
      : {}),
  };
}

/** @param {StagedCase} staged @param {SessionConfig} config
 * @param {AbortController} controller @param {SessionEvidence} evidence
 * @returns {SDKOptions} */
function sessionOptions(staged, config, controller, evidence) {
  return {
    cwd: staged.workspace,
    env: childEnvironment(config.key, staged.auth, process.env),
    model: config.model,
    plugins: [{ type: "local", path: staged.plugin }],
    skills: [SKILL],
    tools: TOOLS,
    allowedTools: ["Read", "Glob", "Grep"],
    settingSources: [],
    settings: {
      disableBundledSkills: true,
      disableSkillShellExecution: true,
      disableClaudeAiConnectors: true,
      skillOverrides: { doctor: "off" },
      enabledPlugins: {
        "agents-md@builtin": false,
        "cc-plugin-agents-md@builtin": false,
        "plugin-authoring@builtin": false,
        "cc-plugin-plugin-authoring@builtin": false,
      },
    },
    mcpServers: {},
    strictMcpConfig: true,
    persistSession: false,
    permissionMode: "dontAsk",
    permissionPrompts: "none",
    maxTurns: config.maxTurns,
    abortController: controller,
    promptSuggestions: false,
    stderr: () => {},
    systemPrompt: {
      type: "preset",
      preset: "claude_code",
      append:
        "This is a read-only fixture review. SkillSpector and ecosystem analyzers are unavailable in this eval profile; mark their evidence N/A. Use only the specified reviewer skill and fixture. Return the final review as text.",
    },
    hooks: {
      PreToolUse: [
        {
          hooks: [
            async (input) => {
              if (input.hook_event_name !== "PreToolUse") return {};
              const allowed = toolAllowed(
                staged.workspace,
                input.tool_name,
                input.tool_input,
                SKILL,
              );
              config.attempt.trace.push({
                event: "tool",
                detail: `${TOOLS.includes(input.tool_name) ? input.tool_name : "other"}:${allowed ? "allow" : "deny"}`,
              });
              return {
                hookSpecificOutput: {
                  hookEventName: "PreToolUse",
                  permissionDecision: allowed ? "allow" : "deny",
                  permissionDecisionReason: "Read-only eval input boundary.",
                },
              };
            },
          ],
        },
      ],
      PostToolUse: [
        {
          matcher: "Skill",
          hooks: [
            async (input) => {
              if (
                input.hook_event_name === "PostToolUse" &&
                toolAllowed(
                  staged.workspace,
                  input.tool_name,
                  input.tool_input,
                  SKILL,
                ) &&
                !record(input.tool_response).is_error
              ) {
                evidence.invoked = true;
                config.attempt.trace.push({
                  event: "skill_invoked",
                  detail: SKILL,
                });
              }
              return {};
            },
          ],
        },
      ],
    },
  };
}

/** @param {unknown} raw @param {Attempt} attempt @param {SessionEvidence} evidence */
function observeSessionEvent(raw, attempt, evidence) {
  const event = record(raw);
  if (event.type === "system" && event.subtype === "init") {
    if (
      event.apiKeySource !== "ANTHROPIC_API_KEY" ||
      (Array.isArray(event.plugin_errors) && event.plugin_errors.length > 0) ||
      !Array.isArray(event.skills) ||
      event.skills.length !== 1 ||
      event.skills[0] !== SKILL ||
      !Array.isArray(event.plugins) ||
      event.plugins.length !== 1 ||
      record(event.plugins[0]).name !== "eval-review"
    )
      throw new EvalFailure("session_configuration");
    evidence.initialized = true;
    attempt.model = typeof event.model === "string" ? event.model : null;
    attempt.trace.push({ event: "init", detail: SKILL });
  } else if (event.type === "assistant" && typeof event.error === "string") {
    const content = record(event.message).content;
    const text = Array.isArray(content)
      ? content
          .filter((part) => record(part).type === "text")
          .map((part) => record(part).text)
          .join("\n")
      : "";
    evidence.failure = classifyAssistantError(
      event.error,
      text,
      event.api_error_status,
    );
    attempt.trace.push({
      event: "api_error",
      detail: /^[a-z_]{1,40}$/.test(event.error) ? event.error : "unknown",
    });
  } else if (event.type === "assistant") {
    const model = record(event.message).model;
    if (typeof model === "string" && model !== "<synthetic>")
      attempt.model = model;
  } else if (event.type === "system" && event.subtype === "api_retry") {
    attempt.trace.push({
      event: "api_retry",
      detail: `attempt=${Number(event.attempt)} delay_ms=${Number(event.retry_delay_ms)}`,
    });
  } else if (event.type === "result") {
    attempt.trace.push({
      event: "result",
      detail: [
        "success",
        "error_during_execution",
        "error_max_turns",
        "error_max_budget_usd",
        "error_max_structured_output_retries",
      ].includes(String(event.subtype))
        ? String(event.subtype)
        : "unknown",
    });
    attempt.cost_usd =
      typeof event.total_cost_usd === "number" &&
      Number.isFinite(event.total_cost_usd) &&
      event.total_cost_usd >= 0
        ? event.total_cost_usd
        : null;
    if (event.is_error || event.subtype !== "success")
      evidence.failure ||= "incomplete_result";
    else if (typeof event.result === "string" && event.result.trim())
      evidence.prediction = event.result;
  }
}

/** @param {StagedCase} staged @param {SessionConfig} config
 * @param {AbortController} controller @param {Dependencies} dependencies */
async function runClaudeSession(staged, config, controller, dependencies) {
  const query =
    dependencies.query ||
    (await import("@anthropic-ai/claude-agent-sdk")).query;
  controller.signal.throwIfAborted();
  /** @type {SessionEvidence} */
  const evidence = {
    initialized: false,
    invoked: false,
    failure: null,
    prediction: null,
  };
  const session = query({
    prompt: `Use the Skill tool to invoke ${SKILL} with args exactly ${staged.fixture}. Review that fixture and return the final findings and rubric snapshot.`,
    options: sessionOptions(staged, config, controller, evidence),
  });
  try {
    for await (const raw of session)
      observeSessionEvent(raw, config.attempt, evidence);
  } catch (error) {
    // The SDK can reject the iterator after emitting a classified failure.
    if (!(error instanceof EvalFailure) && evidence.failure)
      throw new EvalFailure(evidence.failure);
    throw error;
  } finally {
    session.close();
  }
  if (evidence.failure) throw new EvalFailure(evidence.failure);
  if (
    !evidence.initialized ||
    !evidence.invoked ||
    !evidence.prediction ||
    !config.attempt.model
  )
    throw new EvalFailure("missing_review_evidence");
  return evidence.prediction;
}

/** @param {AdapterContext} context @param {SessionConfig} config @param {Dependencies} [dependencies] */
function runSession(context, config, dependencies = {}) {
  return runAttempt(
    context,
    config,
    (staged, controller) =>
      runClaudeSession(staged, config, controller, dependencies),
    classifyApiError,
  );
}

/** @param {AdapterContext} context @param {NodeJS.ProcessEnv} env @param {Dependencies} [dependencies] */
function predict(context, env, dependencies = {}) {
  return predictWithPool(
    context,
    env,
    PROVIDERS.anthropic,
    runSession,
    dependencies,
  );
}

if (require.main === module) runAdapter(predict);

module.exports = {
  PROFILE,
  SKILL,
  EvalFailure,
  toolAllowed,
  childEnvironment,
  runtimeVersion,
  runSession,
  predict,
};
