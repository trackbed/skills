// @ts-check
"use strict";

const { spawn } = require("child_process");

/**
 * @typedef {{ status: number | null, stdout: string, stderr: string }} CommandResult
 */

/**
 * Wait for close so both streams have drained, including on a signal exit.
 * @param {string} command
 * @param {string[]} args
 * @param {{ env?: NodeJS.ProcessEnv, missingMessage: string }} options
 * @returns {Promise<CommandResult>}
 */
function captureCommand(command, args, { env, missingMessage }) {
  return new Promise((resolve, reject) => {
    const child = spawn(command, args, {
      env,
      stdio: ["ignore", "pipe", "pipe"],
    });
    let stdout = "";
    let stderr = "";
    child.stdout.setEncoding("utf8").on("data", (chunk) => {
      stdout += chunk;
    });
    child.stderr.setEncoding("utf8").on("data", (chunk) => {
      stderr += chunk;
    });
    child.on("error", (error) => {
      if (/** @type {NodeJS.ErrnoException} */ (error).code === "ENOENT")
        reject(new Error(missingMessage, { cause: error }));
      else reject(error);
    });
    child.on("close", (status) => resolve({ status, stdout, stderr }));
  });
}

module.exports = { captureCommand };
