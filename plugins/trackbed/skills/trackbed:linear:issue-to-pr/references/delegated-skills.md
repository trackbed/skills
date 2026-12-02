# Delegated Skill Preflight

## Phase models and reasoning effort

Resolve the implementation and review settings independently in Step 1, before the Linear state gate or any workspace or repository mutation.

- **Model.** An omitted model flag or `inherit` selects the parent session's model. Resolve an explicit alias case-insensitively against the current provider's advertised models and preserve exact model IDs.
- **Reasoning effort.** `--implementation-effort` and `--review-effort` each take one lowercase level name. Either can be supplied without a model flag. Check an explicit level against the levels advertised for that phase's resolved model. A confirmed match with the active model and effort also suffices for direct invocation. If the model or effort is unavailable, stop and report the phase, the unsupported choice and the available choices. When effort is omitted, preserve the session's level where known and supported, otherwise use the host default.

Use the ordinary phase invocation when it can honor both settings: the model is inherited or matches the active session, and effort is omitted or trusted runtime metadata confirms it matches the session. Otherwise launch a phase agent in the current worktree, including when only the effort differs or the session's effort is unknown and a level was requested. Check both phases' launch capabilities before implementation starts. The implementation agent needs Linear access, Git and editing tools. The convergence agent must be able to invoke its installed gates and launch their required reviewers. If either launch cannot honor its settings, stop at preflight and name the unsupported phase.

Set the phase model through the launch's `model` field or the host's model inheritance control. For a delegated phase, apply the level using the actual agent-launch parameter:

- **Claude Code:** pass `effort` to the Agent tool. Use a non-fork agent for an override because a fork inherits its parent's model and effort. The Agent tool's `model` field accepts only the aliases its schema lists, so a phase agent can run a different model only when the user named one of those aliases. Never map an exact model ID to an alias, because the alias may resolve to a different version. An exact ID that differs from the session model is unavailable: stop at preflight and list the accepted aliases.
- **Codex:** pass `reasoning_effort` to `spawn_agent`. Use `fork_turns="none"` for a model or effort override and include the handoff explicitly.

For implementation, give the agent the parent's applicable repository instructions, identify `trackbed:linear:issue-to-pr` as the caller, pass its validated status or resume handoff, and ask for the transition outcome, branch, implementation and verification evidence, decisions and open questions. Tell it that when the delegated skill would ask the user a question, it must not guess or open a question dialog: it stops and returns the complete decision request as its final message, then continues the same run with the answer the parent sends back. For review, give the agent only Step 3's bounded input and ask for its verbatim handoff.

Keep the resolved phase settings through questions and retries. Review convergence owns its remediation and its usual reviewer-model policy. Only `--adversarial-review` authorizes the different-provider gate. Publishing and CI repair use their existing invocations.

## Required children

Before delegating the gated Linear status write, inspect the installed plugin's `SKILL.md` for every required child below. This is a capability check, not an invocation: do not run a child and do not use the repository source copy as proof that the installed plugin can invoke it.

The required implementation and review children are:

- `trackbed:linear:issue-implement` for `{issue-id} --auto --set-in-progress` (or `--auto --resume-current-branch` in continuation mode, which transitions nothing). This child owns the gated status write, so a missing or model-disabled copy means the transition cannot be applied at all.
- `trackbed:pr:review-convergence` for the internal work ID, allowlisted archive key, and sentinel-last requirements block.

When shipping, also require these publication children before the Linear state write, because they are invoked later in the same run:

- `trackbed:workflow:cleanup-artifacts` for `--auto`.
- `trackbed:pr:create` for `--linear-issue {issue-id} --require-generated-description --no-artifacts`.
- `trackbed:pr:fix-ci` for `--no-consolidate`.

For review convergence, also confirm that its required read-only gates are installed and model-callable: `trackbed:pr:gut-check`, `trackbed:pr:code-review`, `trackbed:pr:convention-review`, `trackbed:pr:overengineering-review`, `trackbed:code:refactor-opportunities`, and `trackbed:verify:run`. When `ADVERSARIAL_REVIEW=true`, also require `trackbed:pr:adversarial-review`, which convergence invokes as Gate 5; without the flag it is not required. Its remediation helpers are not required children: convergence uses `trackbed:pr:resolve-review --implement-only` only when the installed copy is model-callable and otherwise makes the smallest direct fix, and it never starts a model-disabled helper automatically.

A child is callable when its installed frontmatter is readable and `disable-model-invocation: false`. If a required child is missing, unreadable, or still model-disabled, stop before the Linear state gate and report the exact skill and installed path. Do not tell the user to start a child manually after the delegated transition has already moved the issue; the preflight exists to prevent that partial transition.
