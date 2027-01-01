# product:investigation-prompts

Turn an open product question into a ranked set of prompts for separate sessions. Use it when you want independent answers to related decisions or need to revise an existing collection.

**What this changes:** Creates a private local JSON draft, a new directory of Markdown files and a build record for each revision. Overlap review alone is read-only. Export can add a local ZIP. Nothing launches, sends, publishes or changes tracked product files.

## Before you run it

Provide the question, constraints and any baseline cases you want agents to share. Identify restricted sources and an approved private destination. The collection helper needs Python 3.9 or later.

Say whether Claude Code or Codex will run the prompts. Each one then starts with the [workflow:sustain-work](workflow-sustain-work.md) command, which keeps the session from finishing early. The plugin must be installed where the prompts run. In Codex, trust its hooks first.

For “What does the kiosk API guarantee?” use [research](research.md). For “Which repository audits should we start?” use [workflow:plan-investigations](workflow-plan-investigations.md).

## Arguments

Describe the question or point to a draft and ask to add topics, review overlap, revise or export. Specify a count, scope and budget if they matter. Otherwise the skill proposes a size and time estimate based on the decisions.

## Options

| Option | Effect |
| --- | --- |
| `--deep` | Plan 12 active hours per prompt, including presentation and verification. Asks which agent will run the prompts if you have not said. |
| `--zip` | Create or verify a ZIP of the catalogue and prompts after checking the Markdown. |

## Examples

```text
/trackbed:product:investigation-prompts Can our tool library open its pickup pilot? Prepare two prompts for Codex --deep
/trackbed:product:investigation-prompts Review pickup-r1.json for overlapping decisions and repeated cases
/trackbed:product:investigation-prompts Revise pickup-r1.json to add an offline pickup topic and allow 90 minutes per prompt
/trackbed:product:investigation-prompts Export pickup-r2.json --zip
```

## What you get

The catalogue lists the recommended order, planned agent-hours and how to reconcile later findings. Two deep prompts budget 24 agent-hours. Each numbered file can travel alone within the approved audience. Send the whole file as the first message of a new session, so its first line starts the sustained run. Keep the draft for future changes and the `.record.json` file beside it for later checks and exports. IDs stay with decisions even when priority changes.

Choosing a file starts nothing. When separately run, each investigation calls for a verified interactive Conductor Artifact with permission, or a portable offline demo.
