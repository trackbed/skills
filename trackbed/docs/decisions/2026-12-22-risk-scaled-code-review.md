# Scale Code Review to the Deterministic Risk Floor

- Status: PROPOSED
- Date: 2026-12-22
- Deciders: repository maintainer (pending)
- Decision review: 2027-01-20

## Context

`trackbed:pr:code-review` runs every applicable reviewer on every default review. The [execution evidence record](2026-09-08-review-execution-evidence.md) requires that, because models had been shortening reviews on their own judgment. The [risk-routed convergence record](2026-10-20-risk-routed-review-convergence.md) kept it for each review while it reduced how often convergence reviews.

In 137 chats on one Mac on 2026-12-21 and 2026-12-22, about 27 busy hours on plugin v1.6.0:

- `pr:code-review` ran in 21 chats and started 292 reviewer agents, about 14 per chat.
- The user never typed the command. In 15 chats they used Conductor's Review button, which usually answered in about 3 minutes without subagents.
- At least 18 of the 21 runs came from inside `pr:github-review`.

These counts show what happened in a short window. They are not a trend, and they do not measure what the extra reviewers found.

## Decision

A default review runs at a level that a script chooses from the risk floor.

- **Same signals.** At `init`, `review-execution.js` runs `review-level.py`, which uses `risk-signals.py` and the floor-to-profile mapping review convergence uses. Repository policy comes only from the default branch.
- **Whole scope.** Code review also covers uncommitted work. The script measures `HEAD`, the index, and the working tree, and keeps the highest floor.
- **What each level leaves out.** `light` (low floor) leaves out `slop`, `types`, `architecture`, `lean`, `refactor`, and `simplify`. `balanced` (medium floor) leaves out `slop`, `lean`, `refactor`, and `simplify`. `full` (high floor) leaves out nothing. A path that signals a public interface or API contract already scores medium, which keeps `types` and `architecture`.
- **What always runs.** The `code` and `errors` reviewers, and the `tests`, `comments`, `removal`, `performance`, and `security` reviewers when they apply. `comments` stays because a documentation-only change scores low whatever its size.
- **Only upward.** `--depth balanced|full` raises the level, and so does asking for a full review or typing the aspect `all`. `--team` and an explicit aspect list run everything they select. A dimension the user names or emphasizes is never left out. If the signals cannot be read, the review runs at `full` and says why.
- **Disclosure is enforced.** A reduced review opens with a line that says it is not a full review and names each skipped reviewer and the reason. The helper writes that line and refuses to seal a report without it. `check --aspects all` rejects a reduced review unless the consumer names the lower level it accepts.
- **Callers keep the full set.** `pr:github-review` and `pr:review-convergence` pass `--depth full`, so what they run does not change. `pr:triage-risk` passes the tier it reached as `--depth`.

## Open Question

Should `pr:github-review` scale too? It started most of the measured runs, so with this record alone the measured cost hardly changes.

| Option | Effect |
| --- | --- |
| Keep the full set (built) | Reviews of other people's Pull Requests stay as thorough as today, and as costly. |
| Scale report-only and confirmed reviews, keep `--auto` full | Cuts cost where most runs happen. A person still reads the result before it is posted. The review report must carry the disclosure line. |
| Scale every GitHub review | Cuts the most. `--auto` could then approve a Pull Request after a reduced review that nobody read. |

The second option is the recommended next step. The skipped reviewers mostly produce optional suggestions, which are also the least useful comments on someone else's Pull Request.

## Consequences

- A low-risk review starts up to four fewer reviewers, and a medium-risk review up to two fewer. The relevance and slop meta-review stages are unchanged, so this does not match the Review button's speed.
- Some findings will be missed. The skipped reviewers sometimes report real defects, such as a type that allows an invalid state.
- The floor has false negatives: risky logic outside recognized paths scores low. Repositories whose Markdown carries behavior, such as this one, score low for it unless `.github/pr-risk.json` on the default branch lists those paths. This repository has no such file.
- When a reduced review validates a Critical finding, the report recommends a `--depth full` rerun. It does not start one.
- Measuring uncommitted work can write unreferenced Git objects, which Git later removes. It changes no ref, index, or file.

If accepted, add an amendment to the execution evidence record, whose rule that a default review runs every applicable reviewer would then hold per level.

## Alternatives Considered

### Let the model judge that a change is small

Rejected. The branch's author controls its text and could argue for a lighter review, and models shortened reviews without being asked.

### Scale only when asked, with a flag

Rejected because the user did not type the command in any measured run, so a flag would go unused.

### Leave out the security, performance, or test reviewers on low-risk changes

Rejected. They look for defects, and they already run only when the diff touches what they cover.
