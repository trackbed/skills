# Eval Suites

Tests check the scripts and the written instructions. These suites check how a model behaves when it follows them. Paths are relative to this directory, and commands run from the repository root.

**Offline suites** need no model or credentials:

| Suite | What it checks | Command |
| --- | --- | --- |
| [`skill-review/`](skill-review/README.md) | Checks phrases in recorded reviews. Use the [manual review exercise](skill-review/README.md#manual-review-exercise) to compare human judgments of diagnoses and fixes. | `make -C trackbed skill-eval-skill-review` |
| [`skill-runs/`](skill-runs/README.md) | How large the converted instructions are. Its `cases.json` also describes manual run comparisons | `make -C trackbed skill-footprint` |
| [`review-completion/`](review-completion/README.md) | Scores saved observations of whether a review ran every stage it claimed. Collecting them needs live runs by hand | `node --test trackbed/tests/node/review-completion-eval.test.js` |

**Skill-change suites** run real Claude Code sessions through `trackbed/scripts/skill-eval-compare.js` and spend model usage, so no verification gate starts them. Each compares a base commit with your working tree. The [development guide](../docs/development.md#skill-change-evals) explains the options, the report, and how to add a case.

| Suite | What it checks | Cost of a full run |
| --- | --- | --- |
| `pr-generate-description/` | Pull Request descriptions for seven invented changes | 42 sessions, about $28 on 2026-11-11 |
| `decision-requests/` | Whether a workflow asks for a decision clearly, and only when it must | 24 sessions, about $7 on 2026-11-13 |
| [`refactor-opportunities/`](refactor-opportunities/README.md) | Refactoring findings for four invented code samples | 24 sessions |
| [`hooks-toggle/`](hooks-toggle/README.md) | Replies to a malformed hook state and to an unconfirmed request to disable a guardrail | 12 sessions; its guide runs each case once |

Run one with `make -C trackbed skill-eval-compare SUITE=<folder>`. `make -C trackbed test-bats-file BATS_TEST_FILE=tests/skill-eval-suites.bats` checks every case and fixture without starting a model.

**Live adapters and tooling:**

| Folder | Purpose |
| --- | --- |
| [`skill-review/`](skill-review/README.md#live-provider-adapters) | Also runs live against Claude and OpenAI in an opt-in scheduled workflow. `make -C trackbed test-skill-review-live-eval` tests the adapters with fakes |
| [`skillopt/`](skillopt/README.md) | Local bridge from the `skill-review` split to an external SkillOpt checkout |
| `_lib/` | `git-fixture.sh`, which builds the invented repositories for the skill-change suites |
