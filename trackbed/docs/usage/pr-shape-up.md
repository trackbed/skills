# pr:shape-up

Get your open Pull Request ready to merge in one run. For comments from people use `trackbed:pr:github-review-reply`.

**What this changes:** Can rebase and force-push with a lease, push CI fixes, and reply to AI reviewers on GitHub without prompting. When CodeRabbit has not reviewed the latest commit, it can post one `@coderabbitai review` comment. Never replies to people.

## Before you run it

- The current branch has an open Pull Request.
- Your checkout matches the Pull Request branch on GitHub: push your local commits, and pull any pushed from elsewhere, such as a merge from GitHub's **Update branch** button. If the branch was force-pushed, for example by **Update with rebase**, reset to it instead of pulling. The Pull Request may be behind its target branch; the skill rebases it.
- `gh` is installed and authenticated, and `python3` is available.
- Invoke Shape-Up directly or start it through Conductor Showtime. A relayed command must come from a verified Showtime run.

## Examples

```text
# Get the current branch's open Pull Request ready to merge
/trackbed:pr:shape-up

# Run it again after a timeout, or for comments posted after the run ended
/trackbed:pr:shape-up
```

## What you get

- Up to three rounds. If the same target branch gains commits while checks run, Shape-Up rebases again without asking and checks the new head, even if the previous head was green. If the Pull Request URL, head branch name, or target branch name changes, Shape-Up stops and reports the change.
- A wait for AI reviewers. After each round, and when the Pull Request is already in shape, Shape-Up waits until every AI reviewer has reviewed the latest commit, then starts another round for its comments. The wait costs no tokens and lasts at most 30 minutes. If CodeRabbit has not started within three minutes, Shape-Up asks it once with `@coderabbitai review`. A reviewer that never comes is reported.
- Fixes pushed as `[FIX PIPELINE]` commits and replies to AI reviewers. Shape-Up resolves the threads those replies settle.
- A confirmed flaky test can be fixed directly. A workflow rerun can still require separate approval under repository rules.
- A closing report that says `PR shape: in shape` or `needs attention`, followed by the state of the rebase, CI, AI review comments, and AI reviewers, and the number of rounds.
- A "Left for you" list when something remains: blockers, risky conflicts the rebase resolved that you should check, threads it left open and why, the number of open threads from people, and AI reviewers that never reviewed the latest commit.
- A Pull Request that is already in shape gets the wait for AI reviewers and the report.

The CI pass checks all review feedback on the Pull Request, so it may also fix a valid request from a person. The [shipping guide](../shipping.md#shaping-up-an-open-pull-request) describes each pass.
