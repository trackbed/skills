# The root README is the entry point; deep usage reference lives in docs guides

- Status: ACCEPTED
- Date: 2026-10-28
- Amended: 2026-12-22, 2026-12-24
- Deciders: repository maintainer (explicit implementation request)

## Context

The settled rule kept install, usage, component listings, and testing documentation in the root `README.md`. Under that rule the README grew from about 61 KB in June 2026 to 134 KB in October, and 160 commits touched it between August and October. Every behavior change added a clause to the README as well as to the owning `SKILL.md`, and Bats tests and synced contracts pinned the README wording, so the README became a second specification.

The result was hard to read. Getting Started held 23 KB of reference material, and the four-command review flow first appeared on line 315. One paragraph describing `trackbed:linear:issue-to-pr` ran to 5,245 characters, and another ran migration notes for 16 renamed commands together into 4,830 characters. Thirteen migration notes about removed or moved commands sat between the tables of live skills. The skill and agent tables showed full routing descriptions, written for model routing rather than for people, of up to 879 characters per cell. `docs/siw.md` and `docs/hooks.md` already showed the alternative: the README summarizes a workflow and links a guide.

## Decision

- The root `README.md` stays the canonical entry point. It holds what the plugin is, a quick start, requirements, install and update, short workflow guides, a configuration table, the skill, agent, and hook reference, renamed and removed commands, and contributor entry points.
- Deep usage reference lives in linked guides under `trackbed/docs/`: `review.md` for review workflows, `shipping.md` for implementing and publishing, plus the existing `siw.md`, `hooks.md`, `agent-portability.md`, and `development.md`. The owning `SKILL.md` remains the contract.
- Skill and agent table rows show a one-line summary of at most 160 characters from `summaries` in `readme_skill_sync` and `readme_agent_sync` in `scripts/synced-contracts.yaml`. The full description stays in the component source. The README sync check fails when a component lacks a summary, a summary names an unknown component, or a summary exceeds the limit.
- `lint-skill-contracts.py` warns on README paragraphs and list items of 500 characters or more. The warning is a burndown queue, like the long-skill and long-description warnings.
- Tests pin behavior wording in the owning `SKILL.md` or the docs guide that documents it. They pin the README only for component existence, generated rows, migration entries, and links.

## Alternatives and consequences

- **Keep everything in the README behind collapsible `<details>` sections.** This would have kept the old rule and the pinned phrases in place, but the README would have stayed a second specification, kept growing, and hidden content from search.
- **A summary field in each component's frontmatter.** Summaries would sit next to their descriptions, but the change would touch 105 shipped files and need schema and converter changes. A central map follows the precedent of hook descriptions, which already live in the registry. Adding a skill or agent now also means adding its summary there; the README sync check enforces that.
- **Derive summaries from the first sentence of each description.** Many descriptions open with a requirement or a trigger list, such as "Requires Linear MCP.", so a derived summary would often say nothing useful.

The README shrank from about 134 KB to about 78 KB, and its paragraphs over 500 characters fell from 26 to none. Readers who need full behavior follow one more link than before. The docs guides now carry the detailed wording that tests pin, so they can grow the way the README did; their owners should keep them structured with headings, lists, and tables.

## Amendment: attribution and renamed commands (2026-12-22)

By December the README had grown back from about 78 KB to about 103 KB. Attribution had grown from 9.6 KB to about 19 KB, and Renamed and Removed Commands from 9 KB to about 12 KB. Both are reference lists that gain entries as skills change, and few readers need them on the entry page.

- Credits now live in [`attribution.md`](../attribution.md) and renamed and removed commands in [`renamed-and-removed-commands.md`](../renamed-and-removed-commands.md). New entries go there, not in the README.
- The README keeps a short section under each old heading that links to the guide, because installed versions and outside pages may link to those anchors. The site leaves these two sections out and serves the guides at the same URLs as before.
- Tests pin migration entries and credits in these guides, not in the README. The rest of the decision is unchanged.

The move cut the README to about 73 KB. Deep links to the subheadings of the moved sections, such as `README.md#removed`, no longer resolve.

## Amendment: summaries in frontmatter (2026-12-24)

This amendment adopts the alternative that the decision rejected, a summary field in each component's frontmatter. The central map made every new or reworded skill edit `scripts/synced-contracts.yaml`, a file that many changes touch. In the 30 days before this amendment, 49 of 172 merged changes edited that file, some of them for other contracts in it. The two costs named in October were small in practice: the 113 files were changed once by a script, and the converter needed no change.

- Each skill and agent sets its summary in `trackbed-summary`. The name follows `trackbed-platforms`, the existing custom key. The README sync check fails when a component has no summary or the summary exceeds `max_summary_chars`, still 160.
- Hook descriptions stay in `readme_hook_sync`, because hooks have no frontmatter.
- The README rows and the docs site read the summary from the frontmatter manifest.
- The summary adds nothing to what a host loads for a skill. Claude Code [ignores frontmatter fields it does not recognize](https://code.claude.com/docs/en/skills), and in recorded sessions the text it loaded for an invoked skill left the frontmatter out. The Codex converter writes only the fields it knows; `tests/node/converter-build.test.js` checks that the summary is dropped. An agent that opens a source `SKILL.md` as a file does see the line.
- The line and character budgets for instructions skip the summary line.
