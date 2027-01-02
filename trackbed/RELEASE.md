# Release Process

This document describes how to release a new version of the trackbed plugin.

Run the commands in this document from the plugin root (`trackbed/`). In this file, `.claude-plugin/plugin.json` is the plugin manifest and `package.json` is the plugin package. The repository-root `package.json` is the npm installer entrypoint and is not bumped by the plugin release flow.

## Version Numbering

- **Patch** (0.2.0 → 0.2.1): Bug fixes, documentation updates, minor improvements
- **Minor** (0.2.0 → 0.3.0): New commands, agents, skills, or hooks
- **Major** (0.2.0 → 1.0.0): Breaking changes

## Saved command checklist

Before choosing a version, compare the last plugin tag with the candidate. A saved command can still parse and do different work.

1. **Check the old invocation.** Compare the same arguments on both versions, including omitted flags. Check defaults and flag precedence on both hosts for direct requests and delegated calls separately.
2. **Compare effects.** Which issues or files qualify? Who confirms edits, deletion, launch or publication? Check referenced inventories too. Which reviewers still run, and can a downstream reader find the same report, headings and finding IDs?
3. **Classify the change.** Mark a removed spelling or an incompatible change in scope, approval, side effects, promised coverage or output as breaking. An opt-in addition that leaves existing calls unchanged needs only an ordinary note.
4. **Show how to preserve intent.** Give the affected versions, old behavior, new effect and a [saved command example](docs/renamed-and-removed-commands.md#saved-commands) for Claude Code and Codex. Include any reader changes and a way to check the result. If the user must choose a scope or authorize new work, explain where to stop.

Before merging, check the target section of [CHANGELOG.md](CHANGELOG.md). The generator uses commit text and leaves `Unreleased` in place. Move applicable drafts into the numbered section, merging each with its generated entry. Start each breaking entry with `- **BREAKING:**` so the startup hook can count it once. Replace the corresponding “unreleased” labels in the guide with the verified plugin version.

## Release Preflight

Both script-driven paths — the GitHub Actions workflow and `scripts/release.py` — run the same read-only preflight before editing any file, and refuse when:

- A local `release/vX.Y.Z` branch already exists.
- A `release/vX.Y.Z` branch already exists on `origin`.
- Git cannot be inspected. A failed lookup of `origin`, the local refs, or the index is a blocker rather than proof that the condition is absent, so an unreachable or unauthenticated remote refuses the release.
- Anything outside the plugin's `.claude-plugin/plugin.json`, `package.json`, and `CHANGELOG.md` is staged. These paths are relative to the plugin root. Commit or unstage any changes to the repository-root `package.json` before starting a release.

The Manual Release steps at the end of this document bypass the preflight entirely; check for leftovers yourself before following them.

A refusal prints `Release preflight refused:` and never rewrites your index. The preflight that runs before any edit changes nothing at all.

The release re-checks the local conditions once more just before creating the branch, because `make check-deps`, `make verify`, and — interactively — the confirmation prompt all run in between. A refusal there ends one of two ways:

- `Aborting after restoring release files.` (exit 1) — the version and changelog edits were undone.
- `Aborting with incomplete rollback.` (exit 2) — some edits are still on disk. The run names those files; restore them yourself. Your index is left untouched either way.

The release never deletes, replaces, or force-pushes a branch. A run that fails after creating `release/vX.Y.Z` names the branch it left behind and prints the cleanup command. A successful rollback rewinds that branch to the pre-release commit but does not remove it, so clear it before retrying:

```bash
git branch -D release/vX.Y.Z
git push origin --delete release/vX.Y.Z
```

For a staged-content refusal, commit, `git restore --staged <path>`, or stash the unrelated paths.

Content in the release's own files is different: the release re-reads those files from disk and commits whatever it finds, so unstaging does not keep an edit out of the release. Revert it with `git restore --source=HEAD --staged --worktree <path>`, commit it separately, or stash it first. Plain `git restore <path>` restores the working tree _from the index_, so a staged edit survives it.

Script-driven releases and dry runs require notes for the target version. The script generates them from changelog-worthy commits since the latest tag or uses a populated version section already in `CHANGELOG.md`. Missing or empty notes stop preparation before the script runs `make verify` or creates a release branch.

## Automated Release

### Option 1: GitHub Actions (Recommended)

Trigger a release from the GitHub UI:

1. Go to **Actions** → **Release**
2. Click **Run workflow**
3. Select version type (patch/minor/major)
4. Optionally enable dry run to preview changes
5. Click **Run workflow**

The workflow will:

- Run tests
- Bump version in the plugin manifest `.claude-plugin/plugin.json` and plugin package `package.json`
- Create a release branch and commit
- Push that branch to `origin` (the only automated push of the release branch)
- Create a Pull Request to main
- After PR merge, automatically create git tag and GitHub Release
- Publish the generated Codex marketplace for that exact release tag
- Deploy the documentation site by triggering its Vercel Deploy Hook, when the `VERCEL_DEPLOY_HOOK_URL` repository secret is set

### Option 2: Local Script

Run the release script locally:

```bash
# Patch release (0.2.0 → 0.2.1)
python scripts/release.py patch

# Minor release (0.2.0 → 0.3.0)
python scripts/release.py minor

# Major release (0.2.0 → 1.0.0)
python scripts/release.py major

# Explicit version
python scripts/release.py 1.0.0

# Preview without making changes
python scripts/release.py patch --dry-run
```

The script will:

- Run the release preflight and refuse before changing anything if it fails
- Check release verification dependencies
- Prompt for confirmation
- Bump version in the plugin manifest `.claude-plugin/plugin.json` and plugin package `package.json`
- Generate the changelog entry, then run `make verify` before creating any branch
- Create a release branch and commit locally

Local preparation writes nothing to the remote. It reads `origin` to detect an existing release branch — including under `--dry-run`, which otherwise reports only the local steps it would take. Pushing is yours to do:

```bash
git push origin release/vX.Y.Z
gh pr create --base main --head release/vX.Y.Z
```

After the PR is merged, the tag and GitHub Release will be created automatically.

## Manual Release

If you prefer manual control:

### 1. Prepare

```bash
git checkout main
git pull
make test
```

### 2. Update Changelog and Migration Guide

For incompatible changes, follow the [saved command checklist](#saved-command-checklist). Update the numbered section in `CHANGELOG.md` and replace the corresponding “unreleased” labels in `docs/renamed-and-removed-commands.md`. For other changes, changelog entries are optional.

### 3. Create Release Branch

```bash
git checkout -b release/vX.Y.Z
```

### 4. Bump Version

Update the plugin manifest `.claude-plugin/plugin.json` and plugin package `package.json`:

```json
{
  "version": "X.Y.Z"
}
```

### 5. Commit and Push

```bash
git add .claude-plugin/plugin.json package.json CHANGELOG.md docs/renamed-and-removed-commands.md
git commit -m "Release vX.Y.Z"
git push origin release/vX.Y.Z
```

### 6. Create Pull Request

```bash
gh pr create --base main --head release/vX.Y.Z --title "Release vX.Y.Z"
```

### 7. After PR Merge

The tag and GitHub Release will be created automatically by the `release-tag.yml` workflow. The same workflow then publishes the Codex marketplace and deploys the documentation site.

To create manually:

```bash
git checkout main
git pull
git tag vX.Y.Z
git push origin vX.Y.Z
gh release create vX.Y.Z --title "vX.Y.Z" --generate-notes
gh workflow run deploy-docs-site.yml
```

The last command deploys the documentation site, which only the `release-tag.yml` workflow does automatically.

## After Release

Once the release Pull Request merges, the version on `main` changes. Claude Code users who enabled marketplace auto-update can receive the release in the background. The [update-check hook](docs/hooks.md#update-check) checks for a newer version at session startup at most once a day. It links to the changelog on `main`. Claude Code can show a count of marked entries after an update. Codex packages omit the changelog, so they omit the count.

GitHub generates its release notes separately. For a breaking change, check that readers can reach the versioned migration from those notes.

Users update inside a Claude Code session via:

```bash
/plugin marketplace update trackbed
```

Or from a terminal:

```bash
claude plugin update trackbed@trackbed
```

Or for git installs:

```bash
claude /plugin install git+https://github.com/trackbed/skills
```
