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

The simulation recognizes one replacement in the supplied source, where `return discounted || listPrice;` replaces `return discounted ?? listPrice;`. It compares both statements literally after trimming outer whitespace. To propose a finding, it needs the matching file path, the exact checkout function and the free-order assertion shown in the example. A missing match for that replacement makes coverage incomplete. It reports only the first matching location. It cannot detect other bugs. It reads only the named JSON file and never opens paths from the snapshot or runs the supplied code.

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

## Development

From a source checkout, run `npm test` in `review/` without installing dependencies. Run `npm ci` here to install the optional development tools, then `npm run typecheck`. The private package sits outside the plugin source. Its `.npmignore` excludes this directory from the root installer, while its own package uses the `files` list in `package.json`.
