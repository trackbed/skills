# Let a Skill Plan, Start, and Merge Investigations

- Status: PROPOSED
- Date: 2026-12-22
- Deciders: repository maintainer (the goal was requested; the design choices below were made while building it)
- Extends: [2026-11-19-local-conductor-orchestration.md](2026-11-19-local-conductor-orchestration.md)

## Context

Six chats in six repositories opened by asking which investigations to run with spare tokens. No trackbed skill ran in any of them, and three went on to start 13 workspaces with hand-written prompts. By a rough keyword sort, six of the 13 were about bugs or reliability, three about tests, one about architecture, and three about something else. The counts come from 137 chats on one Mac over about 27 unusually busy hours on 2026-12-21 and 2026-12-22, so they show that the need exists, not how common it is.

The README lists 11 audit skills. Six of them are user-only, and none hunts for bugs across a codebase. The 2026-11-19 record lets named skills start local workspaces after the user approves, and this one is not among them.

## Decision

1. **A new user-only skill.** `trackbed:workflow:plan-investigations` surveys the repository, offers a ranked shortlist, and starts the entries the user picks, each in its own local workspace. Without `CreateWorkspace`, it prints the commands.
2. **User-only audits run as first messages.** The skill never calls one through the Skill tool, so no audit's `disable-model-invocation` changes and the orchestration-children exceptions stay as they are. The user's reply that picks an entry, after seeing its exact command, is the request to run it. `trackbed:pr:review-queue` starts `trackbed:pr:github-review` the same way.
3. **The helper builds each message.** It fills a shipped table with one validated repository path. The model copies the message and never edits it.
4. **Bug hunts use the skill's own brief.** The brief is sent in full, covers one area, changes no code, and reports in the breakdown-ready format.
5. **Merging is a separate run.** `--collect` reads the finished reports, keeps findings that hold at one commit, removes duplicates, and writes `INVESTIGATION_FINDINGS.md`. A script checks the file's fields and locations.
6. **One follow-up message.** Several audits reply only in chat, and Conductor's chat reader cuts long text. When collecting, the skill may send one fixed message to an idle investigation it started, asking it to save its report under the ignored `.context/`. The offer says so before the user picks, and a chat that did not create the workspace asks again before sending. It sends nothing else, and it never cancels or archives.

`trackbed:code:audit-practice` is left out, because it reviews how the user works, not the repository. `trackbed:discovery:strategic-inquiry` is left out, because it produces questions, not findings.

## Consequences

- One yes can start several expensive runs. The offer shows an estimated cost per entry; the estimates come from how many agents each skill launches and have not been measured.
- The table repeats each audit's arguments and report file name. A test compares both with the audit skills, so a renamed flag or report fails there.
- Collecting finds workspaces by name, so a renamed workspace has to be named by the user.
- Tests cannot prove that the model copies a message unchanged. The Conductor transcript records each one.

## Alternatives Considered

### Extend `trackbed:workflow:suggest-next`

Rejected. That skill is model-invocable because it runs and writes nothing. Creating workspaces would end that guarantee or need a user-only mode with different inputs, outputs, and safety gates.

### Extend `trackbed:discovery:strategic-inquiry`

Rejected. Its filter drops anything an audit could find, which is what this skill is for.

### Make the user-only audits model-invocable

Rejected. It would let the model start expensive audits in any chat to solve a problem only this launcher has.

### Wait for the investigations and merge in the same run

Rejected. Conductor's wait call returns after at most 50 seconds, so an hour of waiting is more than 70 turns that each re-read the chat.

### Add a separate bug-hunting skill

Deferred. If bug hunts turn out to be the most used entry, the brief can become its own skill.
