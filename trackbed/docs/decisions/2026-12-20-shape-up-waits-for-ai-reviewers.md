# Shape-Up Waits for AI Reviewers With a Background Watcher

- Status: ACCEPTED
- Date: 2026-12-20
- Deciders: repository maintainer (requested on 2026-12-20, and chose the review-request exception when asked)
- Amends: [2026-08-29-model-invocable-orchestration-children.md](2026-08-29-model-invocable-orchestration-children.md#pull-request-shape-up-delegations)

## Context

`trackbed:pr:shape-up` stopped once its passes were done: "Do not wait for an AI reviewer that has not commented yet; a later run picks up what it posts." CodeRabbit and similar reviewers post minutes after a push, so a run usually ended before the review of its own fixes arrived, and the maintainer had to start another run.

`trackbed:pr:fix-ci` waited on CI with `gh pr checks --watch` in the foreground. A pipeline longer than the shell tool's time limit cut the command off, and the agent spent a turn on every restart.

The [baby-sitting skill](https://github.com/marekkirejczyk/skills/tree/daf174d/skills/baby-sitting) (MIT) shows another way: a script polls the Pull Request with one GraphQL request every 20 seconds and exits on the first event worth the agent's attention. Run as a background command, it costs no tokens while it waits, because the host wakes the agent only when the script exits.

## Decision

- **One shared watcher.** `scripts/pr-watch.py` reads the current branch's Pull Request and prints one event: `merged`, `closed`, `conflict`, `red <checks>`, `threads <n>`, `behind <n>`, `unreviewed <logins>`, `ready`, `error <why>`, or `timeout`. A second line lists the check states. It retries a failed read twice and waits 180 seconds for checks or reviewers that have not started. It never writes. `shared/git/references/pr-watch.md` says how to run it: in the background where the host wakes the agent when a command exits, otherwise in the foreground with a `--timeout` below the shell's limit.
- **Each skill waits for what it owns.** fix-ci runs the watcher with `--checks-only` for its CI wait, adding `--until-finished` when it waits for commenting services before reading feedback, so a check that already failed does not end that wait. Shape-up runs it in full mode after Step 1 finds the Pull Request in shape and after each round, never while a delegated skill runs. Shape-up still does not poll CI alongside fix-ci. The watcher is shared because two skills run it. Making it one skill's script would make the other reach into a sibling directory, which the [shared-resource decision](2026-10-01-plugin-level-shared-skill-resources.md) forbids.
- **AI reviewers by account type.** The watcher expects a review from every bot account that reviewed this Pull Request or one of the repository's ten most recently updated Pull Requests, or that is requested to review this one, except `github-actions`: workflows can review with its token, but its checks are the CI. A reviewer has reviewed the head commit when it submitted a review on that commit or its own check there succeeded. That check counts as review progress, not CI.
- **One review request.** On `unreviewed`, shape-up may post one `@coderabbitai review` comment per run when CodeRabbit is among the reviewers that did not review, then wait again. This is shape-up's only direct write to GitHub. Other reviewers have no documented comment command, so a reviewer that does not come is reported, and the run goes on.
- **Bounded.** Each wait lasts at most 30 minutes. Shape-up waits once after Step 1 or each round, plus once after a review request. It still runs at most three rounds. After round 3 it waits once more, only to report whether the reviewers finished. `in shape` now also requires the last wait to end in `ready` or `unreviewed`.

## Consequences

- A shape-up run picks up an AI reviewer's comments on its own fixes in the same run, up to three rounds.
- A run can take much longer: up to half an hour per wait. In Claude Code the wait ends the agent's message, and the host resumes the run when the watcher exits.
- A reviewer that reviewed recent Pull Requests but skips this one costs a 180-second grace period per wait before it is reported as `unreviewed`. A reviewer new to the repository, with no review on recent Pull Requests, is not waited for until it reviews this one.
- The watcher's thread count reads only each thread's first and last comment, so it can count a thread the snapshot classifies as a person's. Shape-up confirms with the snapshot before starting a round, so a miscount ends the run instead of looping, and a `threads` event the snapshot does not confirm does not block `in shape`.
- Polling costs about 5 GraphQL points per request, about 900 points an hour against GitHub's 5,000.

## Alternatives Considered

### Keep shape-up write-free and report the review request

On `unreviewed`, shape-up would print the comment for the maintainer to post. Rejected because the maintainer chose the one-comment exception: the request is cheap and easy to ignore, and it saves a manual step on the case the wait exists for.

### Put the watcher in shape-up's own `scripts/`

Rejected because fix-ci runs it too, and a skill may not reference a sibling skill's directory.

### Babysit until merge, with a progress block in the Pull Request description and auto-merge

Upstream keeps watching for four hours after the Pull Request is ready, records its work in a marker-delimited block in the description, and can turn on auto-merge. Rejected for this change. Shape-up is one run that ends with a report. `trackbed:pr:generate-description` owns the description. Merging stays with the maintainer and the `trackbed:conductor:showtime` merge gate.

### Name the reviewer in repository configuration

Upstream defaults to CodeRabbit and takes another reviewer's login and check name from the environment. Rejected because trackbed decides AI reviewers by account type, and the watcher can find them in the repository's recent reviews.
