# Shared working tree

The orchestrator supplies `REPORT_NAME` and passes the reviewer rules below to each reviewer. Parallel reviewers share one working tree, often with uncommitted work. An edit can become false evidence for another reviewer and produce a finding citing a real file and line.

## Reviewer rules

**Every spawned reviewer is read-only.**

- Never create, edit, delete, move, or rename working-tree files. Never mutate Git state, including by staging, committing, stashing, resetting, switching branches, or applying a patch.
- Never run commands that write into the shared tree, including formatters, linters with `--fix`, codemods, dependency installs, builds, and tests that update snapshots, fixtures, or golden files.
- Use read-only verification such as reading files, Git inspection commands, and search tools.
- Put scratch files in a fresh `mktemp -d` directory outside the repository and leave it there. The plugin's `block-rm-rf` hook blocks recursive forced deletion.
- Keep screenshots, recordings, and traces in the browser tool's own storage or outside the repository. Describe that evidence in the finding.
- Put recommended code changes in the finding text. Applying them is `/trackbed:pr:resolve-review`'s job.
- If verification requires a command that writes into the tree, run it separately or in an isolated worktree, outside the parallel review batch.

## Working-tree integrity check

### Capture the baseline

Before launching reviewers, create a temporary file outside the repository with `mktemp`. Keep its absolute path as `TREE_MANIFEST_FILE` across shell calls. Run `"$TREE_FINGERPRINT" capture > "$TREE_MANIFEST_FILE"` and stop before launch if it fails.

Each manifest begins with one `@head<TAB><commit>` record containing the full commit OID. Sorted `<state><TAB><path>` records follow for tracked paths differing from that commit and untracked, non-ignored paths. The state is the blob OID, `absent`, `symlink:<target>`, `nonfile`, or `unreadable`. Capture fails when HEAD changes during collection.

Ignored, untracked paths such as build output, caches, and screenshots are outside the comparison.

### Compare with the baseline

At each integrity checkpoint, run `"$TREE_FINGERPRINT" compare "$TREE_MANIFEST_FILE"` using the recorded path. The helper validates both HEAD records and checks for a commit change before diffing the paths. Remove the temporary file after the final checkpoint or on early exit. Use the comparison exit status to decide how to proceed.

- **0** means the manifests match. Continue collecting or aggregating findings.
- **1** means path records changed. Collect the differing paths from the diff on stdout as `MUTATED_PATHS`. Re-read those paths, re-verify the findings that cite them against the current text, and drop every finding that no longer reproduces. Name the paths in `## Coverage Status` using the review's report format. Leave the files as they are. In Team Mode, also name the teammate when the task log identifies whose task window contained the mutation. If the mutated paths cover most of the review scope, stop without writing `REPORT_NAME` and report the mutation.
- **2** means comparison failed. Stop without aggregating or writing `REPORT_NAME` and report the diagnostic.
- **3** means HEAD changed since capture. Discard the entire finding batch, stop without writing `REPORT_NAME`, and require a fresh scope capture and review. Keep the commit change separate from reviewer mutations.
