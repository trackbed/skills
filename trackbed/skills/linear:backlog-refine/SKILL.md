---
name: linear:backlog-refine
description: "Requires Linear MCP. Grades a team's backlog for clarity, scope, agent-readiness, freshness and resolution evidence. Groups related work, flags conflicts and proposes completions, cancellations, merges, splits, rewrites or questions. Read-only unless --apply and each batch is approved. Use for backlog grooming. For work selection use trackbed:linear:next, for one issue use trackbed:linear:issue-define and for blockers use trackbed:linear:dependency-map."
trackbed-summary: "Grade a Linear team's open backlog and propose completing, cancelling, merging, splitting, or rewriting issues. Read-only unless `--apply`."
argument-hint: "[team] [--project <name>] [--label <name>] [--stale-days <n>] [--limit <n>|--all] [--apply]"
disable-model-invocation: true
user-invocable: true
---

# Refine Linear Backlog

Grade a Linear team's backlog so that as many issues as possible reach a state where an autonomous agent (for example `trackbed:linear:issue-to-pr`) can pick them up and deliver quality work without a human in the loop: a clear problem, a bounded scope, verifiable acceptance criteria, and no undecided questions. Issues that cannot reach that bar are still kept clear, correctly sized, and still worth doing for humans. The skill reads the backlog, scores each issue against `references/refinement-rubric.md`, clusters related issues, searches for issues that contradict each other or pull in different directions, and proposes one action per issue. Nothing in Linear changes unless the user passed `--apply` and approves a batch.

A grade is where the work on an issue starts. For every issue that falls short of `agent-ready`, close the gaps from Linear and the repository first, and bring a person only the questions that evidence cannot answer.

## Boundaries

- **Team dependencies:** For a map of blockers across all open issues, point to `trackbed:linear:dependency-map`.
- **Do:** inspect backlog issues, grade clarity, scope, and agent-readiness, detect duplicates, conflicting issues, oversized items, and stale issues, close agent-readiness gaps from Linear and repository evidence, and produce a refinement plan with a concrete action per issue.
- **Do not:** implement issues, change assignees or priorities without an approved `--apply` batch, delete issues, create issues from scratch, answer a product question on the owner's behalf, or settle a conflict between issues on the owner's behalf.
- **Handoff:** for a `rewrite` that needs a full interview, point to `trackbed:linear:issue-define {IDENTIFIER}`; for picking work after refinement, point to `trackbed:linear:next`.

## Arguments

Parse `$ARGUMENTS` before Step 1.

- Bare text is the team name, key, or ID unless it follows a flag.
- `--project <name>`: filter to a project.
- `--label <name>`: filter to a label.
- `--stale-days <n>`: days without any update before an issue is flagged stale. Default 90.
- `--limit <n>`: cap collected backlog issues. Default 200, maximum 400.
- `--all` collects and grades every matching backlog issue without a cap. The team, backlog state, project, and label filters still apply.
- `--apply`: enable the write phase. Without it the skill is read-only and ends after the report.

Reject `--all` combined with `--limit` before Step 1 and ask the user to choose one. Reject unknown flags and repeated flags with one short message naming the offending token.

## Workflow

1. **Check prerequisites.** Read `${CLAUDE_PLUGIN_ROOT}/shared/linear/references/mcp-operations.md`, which matches the operations named here to the connected tools. If Linear MCP operations are unavailable by its rule, stop with `MISSING REQUIREMENT: Linear MCP is required to refine the backlog`.

2. **Resolve the team.**
   - If a team argument was provided, resolve it with Linear MCP `get_team`.
   - If no team was provided, call Linear MCP `list_teams`. Use the only team if exactly one is available; otherwise ask one short plain-text question for the target team.
   - If the team cannot be resolved, stop and show the team value that failed.

3. **Resolve backlog states.**
   - Call Linear MCP `list_issue_statuses` for the team.
   - Treat an issue as backlog when its state type is `backlog`, or `unstarted` with a name that implies triage, backlog, or icebox rather than a committed queue.
   - Exclude started, completed, canceled, duplicate, and archived issues. Do not refine issues someone is already working on.
   - If status metadata is unavailable, fetch team issues and filter locally by state name with the same exclusions.

4. **Fetch the backlog.**
   - Call Linear MCP `list_issues` with the team, backlog state filters, optional `project`, and optional `label`, ordered by least recently updated first.
   - Dedupe by issue identifier or UUID. Without `--all`, follow cursors until the matching backlog is exhausted or the collection cap is reached. If the cap leaves matching issues or pages uncollected, report that and suggest `--all`, raising `--limit`, or narrowing by project or label.
   - With `--all`, read `references/full-backlog-report.md` before fetching and use its batching and reporting rules through the end of the run. Follow every cursor for every selected backlog state. When filtering locally because state metadata is unavailable, page through the team results until exhausted and keep only matching backlog issues.
   - Full coverage requires exhausting every matching backlog page and grading and recording every collected match. If pagination fails, report the incomplete coverage and the error. If no issues were collected, stop and report whether the filters returned no matches or the fetch failed.

5. **Enrich issues that need it.**
   - Call Linear MCP `get_issue` with `includeRelations: true` for every issue, so blockers, duplicates, parents, and sub-issues are visible.
   - Call Linear MCP `list_comments` when the issue is a candidate for `agent-ready`, or when a comment may show that the requested outcome shipped, one of the issue's explicitly permitted resolutions occurred, the work was superseded or abandoned, or the grade is borderline between `keep`, `complete`, and `cancel`.
   - Title and description are sufficient for preliminary triage only. Before assigning `agent-ready`, inspect required linked inputs or repository context to verify they are reachable, and check for unresolved blockers and decisions that supersede the description. Reuse evidence already fetched in this run; a clear description never exempts an issue from this promotion check.
   - When delivery evidence points to repository changes, a Pull Request, or acceptance coverage, inspect the referenced evidence rather than inferring completion from matching words or a closed relation.
   - Keep the full issue set; never drop an issue because enrichment failed. Record the failing operation and its error as the gap; a fetch failure is unknown evidence, not a specification gap, and never justifies a `rewrite`, `complete`, `cancel`, or `merge` proposal. Grade from what is available.
   - Record a source and a short evidence statement for each passing readiness item, and the gap for each failing or unknown item. Missing required evidence prevents promotion. Check that the proposed verification method is available and has an expected result; executing the implementation tests is not required during refinement.

6. **Grade each issue.** Read `references/refinement-rubric.md` and the agent-readiness contract in `${CLAUDE_PLUGIN_ROOT}/shared/linear/references/agent-readiness.md`, and apply both. Produce for every issue:
   - `clarity`: `clear`, `vague`, or `empty`.
   - `scope`: `pr-sized`, `oversized`, or `unknown`.
   - `freshness`: `active` or `stale` (no update within `--stale-days`). Freshness never determines whether delivered work was completed or unwanted work was canceled.
   - `resolution-evidence`: `delivered` when the requested outcome is demonstrably delivered, `cancel-supported` when the work was superseded, abandoned, or has no remaining relevance, or `none`. Record the concrete evidence, not only the label.
   - `agent-readiness`: `agent-ready`, `needs-refinement`, or `human-only`, using the contract's checklist. `agent-ready` means the specification passes every checklist item. A missing answer or input that would enable implementation is `needs-refinement`; use `human-only` when human judgment or access is itself the required work, and name that work as the grade's evidence. Bounded investigations can qualify under the contract.
   - For each `agent-ready` issue, report startability separately: `ready-to-start`, `awaiting-prerequisite` with identifiers, or `unknown` with the missing evidence. An unresolved prerequisite does not become resolved because its identifier appears in the description.
   - `duplicate-of`: the identifier of a clearly overlapping issue, or none.
   - For every issue that is not `agent-ready`, record the specific failing checklist items; they drive the `rewrite` and `ask` drafts.
   - Before assigning `delivered` to a parent, verify that its requested outcome or acceptance criteria are delivered and every required child is complete. A child does not block completion only when the parent explicitly identifies it as optional, a follow-up, or out of scope. If requiredness is ambiguous, do not propose `complete`; use `ask` or another nonterminal action.

7. **Cluster related issues.**
   - Group issues that share the same problem statement, affected area, or user outcome, using titles, descriptions, labels, project, and explicit `related`/`duplicate` relations.
   - Inside a cluster, pick the canonical issue: the clearest description, then the most recent activity, then the oldest identifier.
   - Label inferred overlap as an inference and name the evidence; only explicit Linear relations count as certain.

8. **Search for conflicts.** Explicitly search the graded set for issues that contradict each other or pull in different directions, whether from a product or a technical perspective, using the rubric's conflict rules. Start from the clusters, but compare across them too; conflicting issues often sit in different clusters.
   - For each issue, note the surface it changes (a behavior, flow, default, policy, API or data contract, component, or dependency), the direction of the change (add, expand, restrict, remove, replace, or reverse), and any goal, target user, or tradeoff it states.
   - Compare every pair of issues that change the same surface, share a cluster or relation, reference each other, or state opposing goals for the same users or system quality, such as latency, privacy, or cost. Include a parent and its children.
   - Treat an issue graded `delivered` as current behavior and one graded `cancel-supported` as no longer a side. An open issue outside the graded set that a fetched relation links to, such as started work, can be a side: fetch it, but never grade it or propose an action for it.
   - When a conflict depends on current behavior or structure, check the repository when it is available and cite what it shows; drop the conflict when the issues turn out to change different things.
   - Before calling a conflict unresolved, read the comments of every issue it involves, reusing comments already fetched; a recorded decision may already resolve it.
   - Give each unresolved conflict a stable key such as `C1`, grouping pairwise findings that turn on the same decision under one key, and record its issues, type, perspective, basis, and each issue's conflicting statement.
   - Before choosing actions, record every unresolved `contradiction` as a failing `Decisions are made` item on each issue whose outcome it contests, naming the conflict key. An `agent-ready` issue it contests becomes `needs-refinement`, and its startability becomes `n/a`. Carry these findings into later re-grades until evidence resolves them. Use Step 11's rules for answers given in the session.

9. **Close readiness gaps.** Apply the rubric's `Closing Gaps` section to every issue that is `needs-refinement` and is not `delivered`, `cancel-supported`, a duplicate, or contested by an unresolved `contradiction`. Take each failing or unknown checklist item and try to close it from evidence before concluding that a person must.
   - Reconsider each `human-only` grade first. An issue that needs one decision or one input before an agent could implement the rest is `needs-refinement` and gets this pass.
   - Check Linear first: the issue's comments, its parent, children, and siblings, the issues it relates to, and linked documents and Pull Requests. Then read the repository when it holds the affected area: current behavior, existing tests and verification commands, contracts, and recorded decisions. Read an area once per cluster and reuse it.
   - Give each item one of the rubric's results: closed, needs a person, or still unknown. Evidence closes an item; a plausible guess does not. An item needs a person only after its sources were checked.
   - For an `oversized` issue, close the gaps of the children it will be split into.
   - Repeat Step 8 for any issue whose new evidence adds or changes a surface, outcome, requirement, or decision. Compare it against the entire collected set, including other batches, and update the conflict register and affected grades before choosing actions. Reuse existing conflict keys when the decision is the same.

10. **Propose one action per issue.** Choose from:
    - `complete`: the requested outcome or acceptance criteria are demonstrably delivered, including when one of multiple explicitly permitted resolutions shipped. For a parent, its own requested outcome or acceptance criteria and every required child must be complete. Explicitly optional, follow-up, or out-of-scope children do not block this action. State the evidence.
    - `cancel`: the work was superseded, abandoned, or is no longer relevant, including a stale issue with evidence that it has no remaining value. State the reason. Age alone is never enough. Three grading errors to avoid:
      - Canceling delivered work, including a parent whose requested outcome is delivered and whose only unfinished child is explicitly optional, a follow-up, or out of scope.
      - Proposing `cancel` just because an issue is old while it carries priority, a customer need, or blocks other work.
      - Canceling one side of an unresolved conflict because of the conflict.
    - `merge`: duplicate of a canonical issue. Propose moving any unique detail into the canonical issue and marking this one as a duplicate. A competing approach to the same outcome is unique detail; carry it over as an open decision.
    - `split`: oversized. Propose 2-5 PR-sized child issues with full descriptions following the rubric's child brief contract. Give each child a stable draft key so dependencies between proposed children can be named before Linear identifiers exist. Each child must have its own verifiable outcome; state any prerequisites explicitly. The original becomes the parent.
    - `rewrite`: keep the issue but draft a clearer title and description whose goal is to make the issue `agent-ready`. Build it from the items Step 9 closed: confirm the behavior in the affected area, name the modules involved, and turn implied expectations into verifiable acceptance criteria. Propose it whenever evidence closes at least one item, unless an open question decides the problem or outcome itself; that issue is an `ask`. When an item still needs a person, carry it in the draft as an open decision and list its question under `Open questions`; the issue stays `needs-refinement` until the answer is recorded. Include the draft in the report and state which checklist items it closes; hand off to `trackbed:linear:issue-define` when what remains needs an interview rather than one answer. Never invent acceptance criteria or product decisions the issue never implied in order to reach `agent-ready`; missing decisions are an `ask`, not a guess, whether the question stands alone or rides on a rewrite.
    - `ask`: value or relevance cannot be judged from Linear; or the issue is `needs-refinement`, the missing information (a decision, a design, an expected behavior) exists only with a person, and either Step 9 closed nothing or the answer decides the problem or outcome itself, so no draft would hold. Name the single question whose answer would make the issue `agent-ready` and the person who can answer it when the issue records an owner. Say what was checked, and offer the options the evidence supports with what each would change, so one line answers it. An unresolved `contradiction` is such a decision; ask it once for the whole conflict. For every unresolved contradiction that is not independently `delivered`, `cancel-supported`, or a duplicate being merged, `ask` takes precedence over `split`, `rewrite`, and `keep`. Resume drafting once the decision is recorded in Linear or an owner settles it in the session under Step 11.
    - `keep`: `agent-ready`, or `human-only` and clear for the person who will do it; PR-sized and still relevant. No change. A `needs-refinement` issue is a `keep` only when no item could be closed and every open item is still unknown; name what a rerun must reach.

    Use the rubric's first-match order: delivered work is `complete`, cancellation-supported work is `cancel`, then duplicates are `merge`; for every remaining issue in an unresolved contradiction, use the conflict-wide `ask` before `split`, `rewrite`, or `keep`. Ask about any other decision that determines the problem or outcome before drafting a split or rewrite, regardless of clarity or size. Check the relevance of a stale issue with no value signal before using the unknown-evidence `keep` rule. Never route an issue with `resolution-evidence = delivered` to `cancel`.

    Follow the rubric's drafting rules for every `rewrite` and `split`: lead with the problem and outcome, give acceptance criteria an agent can verify by running something, state explicit non-goals and decisions already made, and avoid file paths, line numbers, and internal helper names.

11. **Validate drafts and report the plan.** Re-grade the exact final description of every rewrite and split child against every readiness item, retaining the evidence and any open gaps. When the re-grade finds an item that evidence already gathered would close, revise the draft and re-grade it once more; record any other open item with what would close it. Unsupported assumptions and unanswered questions never count as closed gaps. Compute projected readiness only from drafts that pass this final check; a proposed action alone is not evidence of readiness.

    Count retained implementation issues once, replace split parents with their children, and exclude completed, canceled, merged-away, and tracking-only parent issues from projected readiness. Show the identifiers or draft keys behind each count, distinguish existing issues from new children, and keep awaiting-prerequisite and unknown startability separate from ready-to-start. Label projections as conditional on applying the drafts and persisting their relations; do not assume prerequisites will complete. Account for every retained issue the drafts leave `needs-refinement`: count it once, under the first that applies of a conflict decision, an answer from a person, or evidence this run could not reach. Use this structure inline for capped runs or across the index and batch files for `--all`:

    ```text
    Backlog refinement: {team} ({n} issues graded, {m} need action)
    Coverage: {full matching backlog | partial with reason and affected scope}
    Agent-ready now (verified specifications): {a} | projected after applying validated drafts: {b} | human-only: {c}
    Needs refinement after the drafts: {s} | waiting on a conflict decision {k} | on an answer {q} | on evidence this run could not reach {e}
    Startability now: ready-to-start {r} | awaiting-prerequisite {w} | unknown {u}
    Projected startability: ready-to-start {pr} | awaiting-prerequisite {pw} | unknown {pu}
    Count basis: {existing identifiers and proposed child keys, with exclusions}
    Unresolved conflicts: contradiction {x} | divergence {y}

    Summary:
    | Action | Count |
    | --- | --- |
    | complete | ... |
    | cancel | ... |
    | merge | ... |
    | split | ... |
    | rewrite | ... |
    | ask | ... |
    | keep | ... |

    Proposed actions:
    | Issue | Action | Clarity | Scope | Freshness | Resolution evidence | Agent-readiness | Startability | Why |
    | --- | --- | --- | --- | --- | --- | --- | --- | --- |
    | ... | ... | ... | ... | ... | ... | ... | ... | ... |

    Conflicts:
    {for each unresolved conflict: key, issues, type, perspective, basis, each issue's conflicting statement and its source, the decision needed and the option each side represents, evidence bearing on it, who can decide, and what becomes agent-ready once decided}
    {search scope: what the search compared and what it could not, such as issues outside the filters or beyond the cap}

    Drafts:
    {for each rewrite: issue, proposed title, proposed description, checklist items closed and the source for each, items still open}
    {for each split: parent issue, child draft keys, titles, full descriptions, dependency mapping, final readiness and startability per child}
    {for each merge: duplicate -> canonical, unique detail to carry over}

    Readiness evidence:
    {for each current or projected agent-ready issue: checklist item, source, evidence; for others: each open item, what was checked, and what would close it}

    Open questions:
    {for each ask, rewrite, or split child that carries a question, most issues made agent-ready first: issue identifier or child draft key, question, options and what each would change, what was checked, who can answer, what the answer would unblock; for an ask raised by a conflict, the conflict key, because its question appears under Conflicts}

    Next: {"answer an open question here to have its draft completed" | "rerun the same command with --apply to apply approved batches" | "handoff lines"}
    ```

    In inline reports, omit the `keep` rows from `Proposed actions` when more than 20 issues were graded; list their identifiers in one line instead. Omit empty sections except `Conflicts`, so an empty conflict result is distinguishable from a skipped search. Name the conflict key beside every issue a conflict involves, in its `Why` cell or in the `keep` identifier line. Leave `Startability` as `n/a` for any issue that is not `agent-ready`; only `agent-ready` rows contribute to the startability counts, which sum to the agent-ready count rather than the graded count. For picking autonomous implementation work, hand off to `trackbed:linear:next {team} --agent-ready`; only issues that are also ready to start are candidates. Selection rechecks live evidence rather than trusting this report. With that handoff, list the issues in an unresolved `contradiction` (link to the list for `--all`) and say not to pick them until the decision is recorded in Linear, because selection judges each issue on its own.

    When the user answers an open question in the session, re-grade the affected issues, reconsider their actions, and update their rows and counts. Fold an answer for a child draft key into the parent's split proposal and revalidate the affected child briefs and dependencies. Put the answer in the draft as a decision already made, with who answered and the date. Repeat the conflict check for outcomes or decisions the answer changes.

    When an owner's answer settles a conflict, use the rubric's resolved-conflict rules for each side in the revised plan. The answer lifts the conflict-wide `ask` for draft generation. Keep the conflict and affected issues flagged in the current Linear grades and implementation handoff until read-back verifies that the approved writes have recorded the decision and reconciled the conflicting issues. An answer reaches Linear only through a batch approved under `--apply`. Say which answers are still pending in Linear, including answers that produce no write. With `--all`, save and verify answer-driven revisions using the full-backlog report rules before building any affected approval batch.

12. **Apply approved changes (`--apply` only).**
    - Resolve the team's state whose type is `completed` and the state whose type is `canceled` before presenting terminal batches. If either needed state cannot be resolved unambiguously, do not apply that action; report the missing state. A `complete` action may use only the completed state, and a `cancel` action may use only the canceled state.
    - Group proposed changes into batches by action type in this order: `merge`, `complete`, `cancel`, `rewrite`, and `split`. `keep` and `ask` never write.
    - When a canonical issue also has its own proposed action, apply its incoming `merge` actions first. After a merge changes the canonical issue, re-fetch and re-grade it, replace its grading snapshot, and present its recomputed action in a new batch for fresh confirmation. Do not carry an earlier approval for that issue forward or treat the intentional merge change as a concurrent edit.
    - Present one batch at a time and ask for explicit confirmation with the exact issues listed. Apply a batch only after an explicit yes; a partial answer such as "all except X" is a confirmation for the remaining issues only.
    - Writes per action, using Linear MCP `save_issue` (Claude Code `mcp__linear__save_issue`; Codex `save_issue`):
      - `complete`: immediately before changing state, re-fetch the issue with relations and re-fetch the comments. Re-verify the cited delivery evidence, the issue's acceptance criteria, and the status of every required child; repeat any cited repository or Pull Request check. If the evidence is missing, changed, incomplete, or ambiguous, skip the issue. Otherwise add a comment summarizing the verified completion evidence, then move the issue to the team's completed state.
      - `cancel`: add a comment stating the supersession, abandonment, or no-remaining-value reason, then move the issue to the team's canceled state. Never move an issue with verified delivery evidence to the canceled state.
      - `rewrite`: update only `title` and `description` on the existing issue.
      - `split`: use the approved full child descriptions. Create each child with `parentId` set to the original and the team, project, and labels inherited. Map draft keys to returned Linear identifiers, then persist every approved prerequisite as a `blockedBy` relation on the dependent child using `save_issue`'s `blockedBy` field, including dependencies on existing issues. Relation fields are append-only and this workflow never removes a relation, so a wrong-direction edge is permanent. If relation writes are unsupported, create no relation, keep the prerequisite as tracker-native description text, and report the relation as unapplied. Replace draft keys in descriptions with those identifiers. Do not report a split as fully applied until all children and dependency relations have been read back successfully and each read-back confirms the dependent child is the blocked side; if creation or linking fails, report the created identifiers and missing work, retain the drafts, and never blindly recreate a child on retry. Update the parent's description with a one-line tracking note only after the split is fully applied.
      - `merge`: append the duplicate's unique detail to the canonical issue's description, then move the duplicate to the team's `duplicate` or `canceled` state and add a comment naming the canonical issue. Never delete.
    - Before each write, re-fetch the issue and abort that write when its state, title, or description changed since grading; report the skipped issue and continue with the rest of the batch.
    - After each batch, read back every touched issue and report `applied`, `partially applied`, `skipped (changed since grading)`, or `failed ({error})` per issue. A failed write keeps the proposed draft in the report so nothing is lost.
    - For split children, use each successful read-back as the snapshot for the next dependent write; expected writes in this batch must not mask unrelated concurrent changes. Before reporting confirmed readiness, re-grade persisted descriptions, relations, relevant comments, and required inputs using the same promotion check. Keep projected gains separate from confirmed results; failed or skipped writes and incomplete dependency links never count as confirmed gains.
    - The workflow does not perform a Linear archive operation. Reports and confirmations must name the actual `complete`, `cancel`, or `merge` state transition.
    - After the last batch, report the confirmed `agent-ready` count and repeat the open questions that still hold issues back, with who can answer each.
    - Stop after the last batch. Do not start implementing any issue.
