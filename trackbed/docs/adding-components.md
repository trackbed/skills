# Adding a Skill, Agent, or Hook

## Before You Edit

Use the rows that match your change. Revisit your answers only if the scope changes.

| If your change… | Ask before editing | Follow up |
| --- | --- | --- |
| Writes a report or other fixed output | What path does the skill write? Should cleanup offer to remove it? Should the commit hook protect it? | [Artifact catalog](../shared/workflow-artifacts/references/workflow-artifacts.json) (step 9) and [generated protection list](#5-generate-the-derived-files) (step 18) |
| Uses a shared file or a host-specific feature | Which skills must declare the shared path? Which test covers any difference between Claude Code and Codex? | [Shared paths](../../CONTRIBUTING.md#change-guidelines) and [portability](agent-portability.md) (step 10) |
| Adds or changes a command | Which neighboring skills should point to it? If users can invoke it, which usage guide needs to change? | Neighbors (step 8), [documentation](#4-document-it) (steps 15–16), and [renames and removals](renamed-and-removed-commands.md) |
| Draws on outside work | Where will you declare and credit the source? Did you retain any text, code, or assets? | [Source and licensing rules](../../CONTRIBUTING.md#external-sources-and-rights) (step 6) |
| Adds or changes behavior | Which suite reads the file? Which assertion would fail if the behavior broke? Which generated files depend on the change? | Scripts (step 4), [tests](#3-test-it) (steps 11–13), and [derived files](#5-generate-the-derived-files) (step 18) |

Compare each fixed output with the catalog by hand. The generated protection list can match the catalog even when both omit a new report.

Start at step 1 for a new component, step 2 for a skill rename, or [step 3](#2-write-the-source) for other edits. Follow the applicable steps in order. **Generated** marks files that a command writes, so do not edit them by hand.

## 1. Decide and Set Up

1. **All:** Set up the tools with [Local Setup](../../CONTRIBUTING.md#local-setup), and read the component rules in [AGENTS.md](../../AGENTS.md#adding-components).
2. **Skills:** Check the [catalog decision](decisions/2026-07-29-skill-catalog-shape.md) before choosing a name or domain. It says when a skill should be a mode of an existing one, and which evidence the Pull Request must record. Update its tables when the skill overlaps another one or changes which domains hold a single skill.

## 2. Write the Source

3. **All:** Create or edit the source file.

   | Component | Source | Frontmatter or registration |
   | --- | --- | --- |
   | Skill | `trackbed/skills/<domain>:<skill-name>/SKILL.md` | `name`, `description`, `disable-model-invocation`, `user-invocable`, and `trackbed-summary` are required. The [frontmatter guide](../skills/skill:create/references/frontmatter-guide.md) covers the rest. |
   | Agent | `trackbed/agents/<agent-name>.md` | `name`, `description`, `model: inherit`, `color`, and `trackbed-summary` are required. Agents that report findings also need the read-only settings in [AGENTS.md](../../AGENTS.md#adding-components). |
   | Hook | A launcher at `trackbed/hooks/<hook-name>.sh`, with its handler in the [Python hook runtime](../hooks/lib/README.md#python-hook-runtime) | Register it in [`hooks.json`](../hooks/hooks.json). Events: `PreToolUse`, `PostToolUse`, `UserPromptSubmit`, `SessionStart`, `Stop`. |

   `/trackbed:skill:create` scaffolds a skill, and `/trackbed:skill:review` reviews one. The creator checks four fields for every plugin. Trackbed also requires `trackbed-summary` for the README (step 14).

4. **Components with scripts:** Give each new script test coverage, as the [development guide](development.md#running-tests) describes. A shell script needs a Bats suite that runs it. Only a JavaScript or Python file that the unit tests cannot measure needs an entry in the [coverage inventory](../config/coverage-production-sources.json). For a top-level file in `trackbed/scripts/`, follow the [add-a-script checklist](../scripts/README.md#adding-a-script) instead. Check that `make -C trackbed suites-for FILE=<path>` lists the script's suites. The [code map](code-map.md#where-to-start) needs a row only when the script opens a new area or needs a check that is not a test suite.
5. **Skills with shell blocks:** Move multi-step shell into a script. If a block has to stay, add its count to [`shell-block-baseline.json`](../config/shell-block-baseline.json).
6. **Components with outside sources:** Record each source in `references/sources.yaml` under the [source and licensing rules](../../CONTRIBUTING.md#external-sources-and-rights), and credit it in [attribution.md](attribution.md). For copied material, also ship the license notice and add an entry to [THIRD_PARTY_NOTICES.md](../../THIRD_PARTY_NOTICES.md).
7. **Skills with shared wording:** If the skill repeats a sentence or script call that a contract in [`synced-contracts.yaml`](../scripts/synced-contracts.yaml) keeps identical across skills, add its path to that contract. Then update any test that lists the same paths.
8. **Skills next to an existing one:** Update the neighbor's description, body, and usage guide where they should send people to the new skill.
9. **Skills that write a report or other fixed output file:** Register its `id`, `path`, and `producer` in the [workflow artifact catalog](../shared/workflow-artifacts/references/workflow-artifacts.json). Follow the [development guide](development.md#pre-pr-verification) to configure cleanup, commit protection, and next-step suggestions independently.
10. **Components that behave differently in Codex:** Update the [portability guide](agent-portability.md) and add a contract test.

## 3. Test It

11. **Skills:** Add a suite at `trackbed/tests/<name>-guidance.bats`. The contract linter fails for a skill that no suite covers. [Writing guidance tests](development.md#writing-guidance-tests) shows which helpers to use.
12. **Agents:** Test the skills that launch the agent, and extend their suites if the launch rules changed.
13. **Hooks:** Add a Bats suite for the hook. Cover the disabled toggle as well as the hook's own behavior. A hook on the Python runtime must also pass `make -C trackbed test-python38-compatibility`.

## 4. Document It

14. **All:** Write the one-line summary that the README shows.
    - For a skill or agent, set `trackbed-summary` in its frontmatter. It holds at most 160 characters. Quote it, because an unquoted colon followed by a space makes the frontmatter invalid YAML.
    - For a hook, add an entry to `descriptions` in `readme_hook_sync` in [`synced-contracts.yaml`](../scripts/synced-contracts.yaml).

15. **Skills:** Add a row to the matching table under [User-Invocable Skills](../../README.md#user-invocable-skills) or [Background Skills](../../README.md#background-skills) in the README. Only the skill name has to be right, because step 18 fills in the other cells: ``| `/trackbed:<domain>:<skill-name>` | | | |``. Drop the leading `/` for a background skill. If people would look for the skill by task, also add it to [Find a Skill by Task](../../README.md#find-a-skill-by-task).
16. **User-invocable skills:** Write a usage guide at `trackbed/docs/usage/<name>.md`, with `:` in the skill's name replaced by `-`. The Docs site job fails without it. The [site guide](../../site/README.md#usage-guides) lists the required headings.
17. **Hooks:** Describe the hook in the [hook reference](hooks.md), and add it to the table in [`hooks:toggle`](../skills/hooks:toggle/SKILL.md), to the hook names in its [usage guide](usage/hooks-toggle.md), and to the module map in the [hook library README](../hooks/lib/README.md).

## 5. Generate the Derived Files

18. **All:** Run both commands from the repository root, in this order, because the second reads what the first writes:

    ```bash
    python3 trackbed/scripts/generate-frontmatter-manifest.py --write
    python3 trackbed/scripts/generate-component-reference.py --write
    ```

    | Generated | Written by |
    | --- | --- |
    | [`frontmatter-manifest.json`](frontmatter-manifest.json) | The first command, from skill and agent frontmatter |
    | [`component-catalog.json`](component-catalog.json) | The second command |
    | README agent and hook tables, and the cells of each skill row | The second command |

    If you changed which files the workflow artifact catalog protects, also run `python3 trackbed/scripts/generate-protected-artifacts.py --write`. It writes the list in [`confirm-review-artifacts.txt`](../hooks/confirm-review-artifacts.txt).

    Commit the results. `make -C trackbed skill-contracts` fails when they are out of date.

## 6. Verify and Open the Pull Request

19. **All:** Run `make -C trackbed format`, `make -C trackbed test-changed`, and `make -C trackbed lint`, and fix what they report.
20. **Skills and shared resources:** Run `make -C trackbed skill-security-changed`, which needs a separate [SkillSpector](development.md#skill-security-scans) installation. Fix or triage each finding as that guide describes.
21. **All:** Run the [documentation site checks](../../CONTRIBUTING.md#documentation-site). CI requires them, and `pr-verify` does not include them.
22. **All:** Run `make -C trackbed pr-verify BATS_JOBS=8` in the background, because it outlasts most command timeouts. Leave out `BATS_JOBS` if GNU parallel is not installed.
23. **All:** Open the Pull Request with a [Conventional Commits title](../../README.md#pr-title-format), such as `feat(linear): report stalled issues`. Branch commits use plain English.
