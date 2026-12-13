# Standalone publication after Step 4 validation

- **Commit the fixes** — Skip this bullet when `IMPLEMENT_ONLY=true`, because the delegating parent owns commits, or when no fix file changed. Commit only when the outcome above is `passed` or `pre-existing-failure`; otherwise report the fix files as uncommitted. When `GRANULAR_COMMITS=false`, make one commit that stages only the files the fixes changed:
  - `git add -- <files the fixes changed>`
  - `git commit -m "review: <brief summary of the fixes>"`

  When `GRANULAR_COMMITS=true`, make one commit per finding in implementation order, staging only that finding's own files with the same `git add --` form; include repair-attempt files in the commit of the finding they repair. If two findings change the same file, combine them into one commit and name both findings in its message.

  In both modes, never stage with `git add -A`. If `git commit` fails, unstage that commit's files with `git restore --staged -- <files>`, make no further commit, and report the remaining fix files as uncommitted. If a hook changes files, record the SHA of any commit still created and report the changed files as uncommitted. After the last commit, `git status --porcelain` must list only workflow artifacts; report any other path as uncommitted. Record each commit SHA for the summary.

- **Update your own Pull Request's description** — Skip this bullet when `IMPLEMENT_ONLY=true` or Step 2d selected no own-PR description update. Run it after the commit bullet so the text describes the committed branch, and make one edit that covers every selected finding. When a fix file changed and the validation outcome above is neither `passed` nor `pre-existing-failure`, make no edit: the fixes the text would describe are uncommitted and may be rolled back. Defer the findings through the Step 2d proposal flow instead. Otherwise set `PR_REF` to the Pull Request number Step 2d resolved, then re-read it just before editing:
  - `PR_JSON=$(gh pr view "$PR_REF" --json number,url,state,author,body,headRefOid) || exit 1`
  - `VIEWER_LOGIN=$(gh api graphql -f query='query { viewer { login } }' --jq .data.viewer.login) || exit 1`

  If either lookup fails, or the Pull Request is no longer open or no longer yours, make no edit. Defer the findings through the Step 2d proposal flow and name the reason in **Action taken**. Otherwise start from the current body and change only the passages the findings concern, checked against the branch diff and commit log. Keep every other line verbatim, including linked issues, images, and attribution lines. Write the new text from the code yourself; never paste wording from the review. Save it to the body file and apply it:
  - `PR_BODY_FILE=".context/resolve-review/pr-body-${PR_REF}.md"`
  - `gh pr edit "$PR_REF" --body-file "$PR_BODY_FILE" || exit 1`

  Re-read the body and confirm the change landed. This skill never pushes, so when `headRefOid` differs from `git rev-parse HEAD`, the new text describes commits the Pull Request does not show yet; say so in the summary and tell the user to push. Then mark each finding `Resolution status: addressed` with `Action taken: Addressed — updated the description of your own Pull Request.` and a **Decision outcome** naming the changed passages and the Pull Request URL. If the edit fails, keep each finding `deferred`. Record **Selected resolution** and a **Process handoff** that names the `gh pr edit` command, the body file, and the error.
