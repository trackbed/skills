# setup

Check your tools, repository, workspace, and plugin versions after installation or when a skill reports a missing dependency.

**What this changes:** Read-only. Reports missing tools and suggested commands without installing anything or editing configuration.

## Options

| Option   | Effect                                                          |
| -------- | --------------------------------------------------------------- |
| `--json` | Print the check results as JSON instead of the readable report. |
| `--help` | Show the checker's usage and run no checks.                     |

## Examples

```text
# Check the environment and get a readable report
/trackbed:setup

# Get the same check results as JSON
/trackbed:setup --json
```

## What you get

- The first line tells you whether the environment is `Ready`, `Ready with optional gaps`, or `Blocked`, and why. If blocked, it names the required tool to fix first.
- If you've already described your task in the conversation, the next line suggests what to check or retry. Otherwise setup goes straight to the results without asking.
- `Required` covers Bash, Git, `jq`, system `python3` 3.8+ for hooks, and Node.js 20+. Without Node.js, code review cannot record that it completed, and skill usage reports do not run. `Recommended` covers tools for common Pull Request, verification, and conversion workflows, such as `gh`. Its `Python helpers` row checks for Python 3.10+ for helpers that require it. `Optional` covers tools that only some skills need. `Context` covers the repository, the Conductor workspace, the cached plugin versions, the auto-update setting, and whether a newer release has been recorded.
- An install command for each missing tool, as a suggestion. The skill does not run it.
- `manual-check` for integrations it cannot inspect from the shell, such as the Linear and Figma connectors. The readable report suggests how to check each one and what success looks like.
- Cleanup notes after the tool results, such as a `.context/` folder that Git does not ignore, or an available plugin update with the commands to install it. The skill does not act on them.

Here's a sample opening for a request to review a running app in Conductor Cloud.

> **Ready** — All tool checks passed.
>
> Product review here is code-only. For browser evidence, retry with the running app's URL in a local session with browser tools.

The task advice leaves the overall verdict unchanged. Setup won't start the workflow or test service access. `--json` and `--help` return the checker's output directly.

If you're looking for a code review you ran with `--inline`, setup points you back to the original conversation. Inline reviews leave `REVIEW_OVERVIEW.md` untouched, so it may still show an earlier review.

Cache discovery checks version directories under `trackbed/trackbed`. Claude registrations are matched against `trackbed@trackbed`; a cached or registered version does not establish which version is active in the session.

Codex uses `CODEX_HOME`, then `$HOME/.codex`. Claude uses `CLAUDE_CODE_PLUGIN_CACHE_DIR`, then `$CLAUDE_CONFIG_DIR/plugins`, then `$HOME/.claude/plugins`. With no applicable directory environment, discovery reports `not checked`. Update-state discovery honors `TRACKBED_UPDATE_CHECK_FILE` and `XDG_STATE_HOME` before the home default; without any of those it also reports `not checked`.
