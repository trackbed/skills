# workflow:cleanup-artifacts

Find disposable reports, plans, evidence under `.context/`, and pages under `~/.trackbed/diagrams/` after a workflow finishes.

**What this changes:** Lists files and asks before deletion. `--auto` removes disposable project artifacts without asking. SIW specs require a separate choice.

Only `--siw` offers the local SIW log, open-issues overview, issue directory, and QA intake directory for deletion.

## Before you run it

- Install `trash` so deleted files can be restored from the system Trash. Without it, files are deleted permanently after a second confirmation and directories are skipped.
- Cleanup selects `REBUILD_ASSESSMENT.md` and `INVESTIGATION_FINDINGS.md` only when they carry their producer's report marker below the title. This check also applies in `--auto` mode.

## Options

| Option | Effect |
| --- | --- |
| `--auto` | Delete this project's disposable files without asking, keeping SIW specifications, shared diagrams, and reusable PR media. It needs `trash` and stops when a tracked artifact has uncommitted changes. `trackbed:linear:issue-to-pr --ship` passes it when it delegates. |
| `--siw` | Retire the local `siw/` workspace instead. Only files under `siw/` are offered, including the discovery brief and strengthening plan that a plain run leaves alone. It runs only when you ask for it yourself, always asks first, and cannot be combined with `--auto`. See the [SIW guide](../siw.md#cleanup). |

## Examples

```text
# List the artifacts found and choose what to delete
/trackbed:workflow:cleanup-artifacts

# Delete this project's disposable artifacts without a prompt
/trackbed:workflow:cleanup-artifacts --auto

# Retire the SIW workspace after its issues were moved to Linear
/trackbed:workflow:cleanup-artifacts --siw
```

## What you get

- A list of the files found, with a warning for tracked files that have uncommitted changes, and a choice: delete the artifacts, delete the artifacts and the SIW specifications, or cancel.
- The chosen files and directories deleted. Only files the run found are touched.
- A report of what was deleted and whether it went to the Trash or is gone for good, what could not be deleted, and what was skipped.
- `No artifact files found.` when there is nothing to delete.
- With `--siw`, leftover issue-publication locks and ID reservations cleared, and the `siw/` directory itself removed once it is empty. If another workflow still holds the publication lock, the run asks before it abandons that publication and deletes nothing if you decline.
