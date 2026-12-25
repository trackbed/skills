# Start Investigations in Conductor

SKILL.md Step 3 sends you here, after the user picked entries from this run's offer. Needs Conductor's `CreateWorkspace` tool.

## Agent and Model

Default to this chat's agent and model, from `WhoAmI`. When that tool is absent or names no model, ask. Leave out `effort`. The user may name others. Accept only the `claude` and `codex` agents, because other agents cannot run this plugin's skills, and check a named model against `ListModels` when that tool is present.

## Create the Workspaces

Run the helper's `messages` command again for exactly the picked entries, adding `--agent claude` or `--agent codex` for the agent they will run on. Then create them one at a time, in ranked order:

1. Generate three new UUIDs for the entry, such as with `uuidgen`: a workspace ID, a session ID, and a message ID. Keep them for every retry of this entry.
2. Call `CreateWorkspace` with `workspaceId`, the helper's `workspace_name` as `name`, and `firstSession` holding the session ID, the message ID, the agent, the model, and the helper's `message`. Leave out `repositoryId` and `baseBranch`. Copy the message exactly: never compose, edit, or append to it. For Claude it spells a skill with hyphens, such as `/trackbed:deps-audit`, because Claude Code does not expand the colon form in a message sent from another chat. It arrives as the user's own message, which is how a user-only skill can run there, so it may hold only what the user approved.
3. When the call returns the workspace, record `created`. When it returns an error, record `rejected` with the error. When it times out or returns nothing usable, call it once more with the same three IDs; that returns what the first call created. If that also fails, record `unknown`.
4. Stop at the first entry that is not `created`, and record every later one as `not_started`.

`CreateWorkspace` returns before setup finishes. After the last call, read the created workspaces' state once with `GetWorkspaces` when it is present. Record `failed` with its `failureReason`, and treat an ID in `missingIds` as a failed startup. Never create a `failed` or `unknown` entry again in this run.

## Report

```text
Investigations: {created} of {picked} started
| Investigation | Workspace | Outcome |
| --- | --- | --- |
```

- Link each workspace through its `appUrl` or `deepLink`.
- `unknown`: the workspace may exist; check Conductor before starting it again.
- `rejected`, `failed`: give the reason and say that nothing ran.
- `not_started`: name the earlier failure that stopped the run.

Say that an investigation can stop to ask a question in its own workspace, and that several end by offering a next step there, which the user can ignore until the results are merged. Close with `$trackbed:workflow:plan-investigations --collect`, to run when they finish. Suggest a new chat for it, and suggest archiving the workspaces only after collecting.
