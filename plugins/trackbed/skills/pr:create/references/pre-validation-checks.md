# Pre-Validation Checks

**ALWAYS perform these checks before proceeding. Abort on any failure.**

`scripts/pr-create-preflight.py` performs the repository and change detection checks in its single Step 1–4.5 call and reports the first failure as a `blocked` reason. Use this reference to explain a blocker from Step 1 or Steps 4.1–4.3.

## 1.1 GitHub CLI Check

```bash
if ! command -v gh > /dev/null; then
  echo "MISSING REQUIREMENT: gh CLI not installed. Install from https://cli.github.com." >&2
  exit 1
fi
ORIGIN_URL=$(git remote get-url origin 2> /dev/null || true)
case "$ORIGIN_URL" in
  https://*)
    GH_HOST=${ORIGIN_URL#https://}
    GH_HOST=${GH_HOST%%/*}
    ;;
  http://*)
    GH_HOST=${ORIGIN_URL#http://}
    GH_HOST=${GH_HOST%%/*}
    ;;
  git@*:*)
    GH_HOST=${ORIGIN_URL#git@}
    GH_HOST=${GH_HOST%%:*}
    ;;
  ssh://git@*)
    GH_HOST=${ORIGIN_URL#ssh://git@}
    GH_HOST=${GH_HOST%%/*}
    ;;
  *) GH_HOST=github.com ;;
esac
GH_HOST=${GH_HOST##*@}
if ! env GH_PROMPT_DISABLED=1 gh auth status --active --hostname "$GH_HOST" > /dev/null 2>&1; then
  echo "MISSING REQUIREMENT: gh CLI not authenticated for $GH_HOST. Run \`gh auth login --hostname $GH_HOST\` first." >&2
  exit 1
fi
```

**If either check fails:** Abort immediately. Do not invoke `trackbed:git:recreate-commits`, rewrite history, push, or create a PR until `gh` is installed and authenticated.

## 1.2 Git Repository Check

```bash
git rev-parse --is-inside-work-tree 2> /dev/null
```

**If this fails:**

```
Error: Not inside a git repository.

Navigate to a git project directory and run $trackbed:pr:create again.
```

**Action:** Abort immediately.

## 1.3 Merge Conflict Check

```bash
git ls-files -u
```

**If output is non-empty (conflicts exist):**

```
Error: Merge conflict detected.

Conflicted files:
  - [list files from output]

Please resolve these conflicts before creating a PR:
  1. Edit the conflicted files to resolve markers (<<<<<<<, =======, >>>>>>>)
  2. Stage resolved files: git add <resolved-files>
  3. Complete the merge: git commit

Then run $trackbed:pr:create again.
```

**Action:** Abort.

## 1.4 Unfinished Git Operation Check

On `operation_in_progress`, name the operations in `details.operations` and ask the user to finish or abort the operation before running `$trackbed:pr:create` again. Use `git <operation> --continue` or `git <operation> --abort` for merge, rebase, cherry-pick, revert, and am. For a bisect, use `git bisect reset`. If the check reports only `sequencer`, use `git status --long`. If Git gives no operation name, report that the sequencer is still present.

## 1.5 Remote Configuration Check

```bash
git remote get-url origin 2> /dev/null
```

**If no remote configured:**

```
Error: No remote 'origin' configured.

Add a remote first:
  git remote add origin <repository-url>

Then run $trackbed:pr:create again.
```

**Action:** Abort.

## Step 4: Changes Detection

The helper runs Steps 4.1–4.3 after pinning `{base-ref}` and before selecting `{feature-branch}`. Use the helper's `worktree_status` and `ahead_count` facts.

### 4.1 Check for Uncommitted Changes

```bash
git status --porcelain --untracked-files=all
```

The explicit `--untracked-files=all` overrides a local `status.showUntrackedFiles=no` setting. If Git cannot inspect the worktree, stop and report the failure.

### 4.2 Check for Commits Ahead of Base

```bash
git rev-list --count "{base-ref}..HEAD"
```

### 4.3 Validation

When `worktree_status` is empty and `ahead_count` is zero, the helper blocks with `no_changes`. Report that there are no uncommitted changes or commits ahead of `{base-branch}`. Ask the user to make changes before running `$trackbed:pr:create` again.
