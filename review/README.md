# Trackbed Review

Replay an invented checkout change with a simulated reviewer. A free coupon used to set the price to zero. The change makes the checkout charge $40 instead.

Use Node.js 24 from this directory. Replays need no install, network access or credentials.

```sh
node replay.ts examples/checkout.json
node replay.ts examples/clean.json
node replay.ts examples/incomplete.json
node replay.ts examples/malformed.json
```

The first command always prints the same proposal. The second prints a complete review with no findings. The third reports missing coverage. All three write JSON to stdout and exit 0. Check `coverage.status` before treating an empty list as clean. The fourth exits 1 with a diagnostic on stderr identifying the invalid line number.

The simulation recognizes one replacement in the supplied source, where `return discounted || listPrice;` replaces `return discounted ?? listPrice;`. It compares both statements literally after trimming outer whitespace. To propose a finding, it needs the matching file path, the exact checkout function and the free-order assertion shown in the example. A missing match for that replacement makes coverage incomplete. The literal assertion check skips quoted strings and line and block comments in the example snippets. It does not parse arbitrary TypeScript or establish whether a test runs. The simulator reports only the first matching location. It cannot detect other bugs. It reads only the named JSON file and never opens paths from the snapshot or runs the supplied code.

## Snapshot version 1

Start with [checkout.json](examples/checkout.json). Supply a JSON object with the following fields.

| Field | Value |
| --- | --- |
| `version` | The number `1` |
| `target`, `mergeBase`, `head` | Nonempty strings identifying the change and its base and reviewed revisions |
| `diff` | Array of replacements with a file `path`, positive one-based `line` at head, and `before` and `after` text |
| `source`, `test` | One selected excerpt each with a `path` and `text` |
| `omittedFiles` | Array of changed paths excluded from the diff, empty for full coverage |

Paths and text must be nonempty strings. A missing or empty diff, absent source or test excerpt, or any omitted file makes coverage incomplete. Invalid JSON, unsupported versions, malformed fields and paths listed in both `diff` and `omittedFiles` fail the command.

## Result version 1

The result repeats `version`, `target`, `mergeBase` and `head`. Its `coverage` object gives the `status` (`complete` or `incomplete`), distinct diff paths in `reviewedFiles`, the supplied `omittedFiles` and the fields responsible for any `gaps`. Coverage describes the supplied snapshot only.

Each proposal in `findings` gives the changed `location` (path and line), affected `symbol`, `cause`, triggering input in `trigger`, `expected` and `observed` behavior, source and test paths in `evidence`, `severity` and `suggestedFix`.

### Finding validation

The simulator passes its proposals and coverage gaps to `validateReviewFindings` before replay returns a result. The validator keeps only Important or Critical regressions. It checks the changed path and line, compares the quoted `before` and `after` lines with the diff, and looks for the changed line and symbol in the source and the literal `assertion` in the test. Quote the trigger verbatim inside the assertion or as the right-hand expression in a separate `setup` citation. The latter must be an immediately preceding `const` or `let` assignment whose variable is the first assertion argument. A missing link leaves an evidence gap. It requires different expected and observed behavior, a concrete `consequence`, a cause and a suggested fix. The reviewer supplies the semantic assessment, including whether a defect predates the change or evidence refutes it. Validation checks those fields and citations without executing code or interpreting prose.

Each retained finding has an `id` derived from the file path, symbol and cause, ignoring outer whitespace in the symbol and normalizing whitespace in the cause. Line numbers and severity do not affect identity. Among matching candidates, Critical wins and ties use the serialized proposal text. The `exclusions` array records the location, cause and short reason for each discarded proposal, including duplicates.

A material claim with an invalid anchor or missing evidence adds `location` or `evidence` to `coverage.gaps` even if another candidate survives. Filtering preserves all prior gaps. Only a complete review with no findings counts as clean.

## Optional OpenAI review

For a paid review of a snapshot you are authorized to share with OpenAI, import the adapter in a trusted Node.js 24 process. Keep the API key outside the snapshot. The `node replay.ts` command and automated tests never make this call.

```ts
import { reviewWithOpenAI } from "./openai-review.ts";

const result = await reviewWithOpenAI(snapshot, { apiKey });
```

Version 1 also accepts an optional nonempty `description` and one optional `caller` and `guard` excerpt each, with the same fields as `source`. The adapter sends the description, replacements and available roles to the [Responses API](https://developers.openai.com/api/docs/guides/structured-outputs). The model can read a role or search for literal text in the four supplied excerpts. Matches return the entire excerpt. Paths are labels. The adapter never opens them or runs code. It sends no other snapshot fields and disables response storage with `store: false`.

The adapter pins [GPT-5.4 mini](https://developers.openai.com/api/docs/models/gpt-5.4-mini) to `gpt-5.4-mini-2026-03-17` and adapts [Trackbed review guidance](../trackbed/skills/pr:code-review/references/review-discipline.md) at `d5c99a25`. The model decides whether a failure is reachable. The adapter discards candidates marked unsupported and maps accepted locations and evidence back to snapshot entries. These are proposals for review.

Each run allows 60 seconds, eight requests and 64,000 combined tokens. Before each request the adapter reserves one token per serialized byte plus 1,024 for framing, which can reject a large input early. Output is limited to 4,096 tokens per request within the remaining budget. Exhaustion, unread excerpts, denied tools, provider errors and invalid replies leave coverage incomplete. The `run` field records model and guidance versions, elapsed milliseconds and the sum of reported input and output tokens. Failed requests may have no usage data. The adapter logs nothing. Keep results private because findings may quote code.

## Blinded trial

Use two separate steps so a maintainer can grade the saved proposals without rerunning the model. Keep snapshots, runs and grades private and outside version control. From this directory, run the offline checkout simulation with Node.js 24.

```sh
node trial.ts replay snapshots.json > runs.json
node trial.ts score runs.json grades.json
```

For a paid trial, first confirm permission to send each excerpt to OpenAI. Set `OPENAI_API_KEY` outside the files and use `node trial.ts replay snapshots.json --openai > runs.json`. This runs the pinned adapter sequentially. The adapter asks for the original lines, test assertion and consequence so the trial can apply the same finding validation as the simulator.

Each paid result is saved before the next request in a private file beside the input (`snapshots.json.checkpoint`). After an interruption, run `node trial.ts replay snapshots.json --openai --resume > resumed.json` with the same snapshots and reviewer versions. This reuses all saved cases, including incomplete reviews. A request interrupted before saving may be billed again. Run only one process per checkpoint. To start fresh, move the checkpoint aside or use another input filename. Keep the checkpoint as private as the runs.

A supported response with a blank consequence produces an `invalidResponse` gap. Paid trials also report a `source:<path>` gap for each changed path without a matching source excerpt, even when the model proposes nothing.

### Prepare the inputs

Put 20 version 1 snapshots with distinct `head` revisions in a JSON array. Choose ten known regressions and ten controls. Include only code, tests and paths available at review time. Check the excerpts yourself for later fixes, answer keys, human comments and ratings. The command cannot distinguish them inside code. It drops descriptions and unknown fields before review. The model sees only the diff, available roles and requested excerpts. Replay never opens the grading file.

Keep the original runs file. Each entry identifies the change, base and head, model, guidance revision, trial rules version (`rulesVersion` covers the prompt, response schema and finding validation), duration in milliseconds, coverage and retained proposals. In a separate grading file, give each revision one row in `cases`. This example shows two of the twenty rows. Copy each run's `gradeKey` into its row, including controls. The key binds the target, merge base, head and exact saved proposals. Regrade changed proposals even if their finding IDs match. Replace the example ID with a finding's full `id` from that revision.

```json
{
  "cases": [
    {
      "head": "revision-1",
      "gradeKey": "first-run-key",
      "kind": "regression",
      "caughtBy": "finding-id",
      "priorCaught": false,
      "ratings": { "finding-id": true }
    },
    { "head": "revision-2", "gradeKey": "second-run-key", "kind": "control", "ratings": {} }
  ],
  "costUsd": 4
}
```

For each regression, set `caughtBy` to the finding that describes the known defect or `null` for a miss. Include `priorCaught` only if the previous review outcome is known. Rate each proposed comment on either kind of change with `true` for useful or `false` otherwise. Omit `costUsd` unless you know the total cost of all 20 reviews.

### Read the report

Detection counts matched regressions out of ten. Each retained comment on a control counts as a false report. Usefulness divides useful comments by all proposals. With seven matches and eight useful comments among ten proposals, the report shows `7/10` and `80%`. It sums review durations, lists prior misses by revision and keeps incomplete cases and their coverage gaps in the totals.

Missing ratings or no proposals make usefulness and cost per useful finding `unknown`. Cost per useful finding also stays `unknown` without total cost or any useful findings. The advisory `meetsTargets` flag requires complete coverage, at least seven matches and at least 80% usefulness with all proposals rated. A maintainer decides whether to proceed. Scores never affect the command's exit status. Invalid inputs exit 1.

## Development

From a source checkout, run `npm test` in `review/` without installing dependencies. Run `npm ci` here to install the optional development tools, then `npm run typecheck`. The private package sits outside the plugin source. Its `.npmignore` excludes this directory from the root installer, while its own package uses the `files` list in `package.json`.
