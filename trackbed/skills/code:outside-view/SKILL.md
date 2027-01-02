---
name: code:outside-view
description: "Collect first impressions of a codebase, cluster complaints, compare with CODEBASE_WEAKNESS_REPORT.md, and track comparable runs in OUTSIDE_VIEW_REPORT.md. Cross-model is opt-in and isolated. Use for unknown-unknown quality issues, especially in AI-engineered code. Not for evidence-ranked findings (trackbed:code:refactor-opportunities --ranked), PR review, or implementation."
trackbed-summary: "Collect first impressions of a codebase to surface quality problems a structured audit may miss."
argument-hint: "[--subagent-model <model>] [--raters N] [--output <path>] [--visual] [--compare <report-path>] [--cross-model]"
disable-model-invocation: true
user-invocable: true
trackbed-platforms: [claude-code, codex]
---

# Outside-View Codebase Rating

Collect ratings from new conversations with different perspectives. Group complaints, compare them with the latest structured weakness audit and track changes across comparable runs.

**Arguments:** "$ARGUMENTS"

**What it touches:** writes one report file, `OUTSIDE_VIEW_REPORT.md` by default. With `--visual`, it also writes one HTML page beside that file. Read-only otherwise. Do not modify implementation code.

## Why This Skill Exists

Structured audits measure conformance to a rubric, and heavily AI-engineered codebases optimize hard toward whatever is measured, so residual defects concentrate in the unmeasured directions. This skill is the counterweight:

- **Elicitation is separated from filtering.** Raters record everything they notice; triage happens later, in a different context, and labels rather than drops.
- **Raters explore code first.** They defer opening project instructions, ADRs and glossaries. The host may still supply instructions at startup.
- **The delta is the product.** What the naive pass surfaces that the structured audit filtered or never saw is either noise or a rubric blind spot — and recurring blind spots become amendments to the structured system.

## Inputs

- **Rater count**: optional `--raters N`. Default is `4` in-repo raters. Reject values below `3` or above `6`; the persona pool and rotation contract do not support larger runs.
- **Output path**: optional `--output <path>`. Default is `OUTSIDE_VIEW_REPORT.md` in the shared report directory. Refuse paths outside the working tree unless the user explicitly confirms the exact resolved destination.
- **Comparison report**: optional `--compare <report-path>`. By default, look for the latest `CODEBASE_WEAKNESS_REPORT.md` in either report location; skip the delta step when no comparison report is available.
- **Cross-model rater**: disabled by default. Enable it with the explicit repository-scoped opt-in `--cross-model`; the run still skips the rater unless a different model family and a verified isolation profile are available.
- **Rater model**: optional `--subagent-model <model>`, handled by **Subagent models** below.
- **Visual report**: optional `--visual`, handled by step 6 below.

## Workflow

**Subagent models.** Before parsing other arguments, read and apply `${CLAUDE_PLUGIN_ROOT}/shared/pr-review/references/model-selection.md`, using its `## Non-Review Subagent Roles` section for the in-repo raters, named as lens or scan roles. It parses and removes `--subagent-model <model>`, reads `TRACKBED_REVIEW_SUBAGENT_LEVEL`, and keeps the default `same` when neither is set. Report the selected model and its source before Step 3, launch every in-repo rater with that model, and record it in each Scorecard Model cell and in the resumable fan-out `subagent_model` key slot. The opt-in cross-model rater keeps its own provider and isolation policy in `references/personas.md`; this policy never selects, replaces, or lowers it, and model diversity is still judged only by that rater.

### 1. Minimal Orient

This step is deliberately shallow. The orchestrator must stay outside the project's frame until synthesis.

1. Parse arguments into `RATER_COUNT`, `OUTPUT_PATH`, `COMPARE_PATH`, and `CROSS_MODEL`. Reject the run when `RATER_COUNT < 3` or `RATER_COUNT > 6`. When `--visual` is present, set `VISUAL_REPORT=true` and remove the flag; otherwise set `VISUAL_REPORT=false`.
2. With no explicit `--output`, resolve the directory with `"${CLAUDE_PLUGIN_ROOT}/scripts/report-dir.sh" --files OUTSIDE_VIEW_REPORT.md`, adding `OUTSIDE_VIEW_REPORT.html` when `VISUAL_REPORT=true`. Stop if resolution fails. Set `OUTPUT_PATH` to `OUTSIDE_VIEW_REPORT.md` in that directory. Resolve the canonical working-tree root and validate `OUTPUT_PATH` before reading it:
   - Reject an existing output that is a symlink or is not a regular file.
   - Reject any existing symlink in its parent path.
   - Resolve the parent directory and require the destination to remain under the canonical working-tree root unless the user explicitly confirms the exact resolved outside path.
3. For default output, find the latest prior report with `"${CLAUDE_PLUGIN_ROOT}/scripts/report-dir.sh" --find OUTSIDE_VIEW_REPORT.md`. On lookup failure, stop and report the error before writing. With explicit `--output`, check only `OUTPUT_PATH`. If a prior report exists, read only its `Run History` section and the persona ids used in the most recent run. Do not read its clusters or findings yet.
4. When `--cross-model` is present, determine `HOST_MODEL_FAMILY` from the active runtime, then follow the capability and isolation gates in `references/personas.md`. Never treat an available CLI as proof of a different model or a safe execution boundary.
5. Do **not** read `CLAUDE.md`, `AGENTS.md`, ADRs, glossaries, audit rubrics, or prior audit reports in this step. The comparison report is read only in step 5.
6. Record provenance without requiring Git: use the full `git rev-parse HEAD`, or `none (not a git repository)` when Git metadata is unavailable; use `clean` or `dirty (N paths)` from `git status --porcelain`, or `none (not a git repository)` when unavailable; and use `date +%F` for `Generated`. These commands read no project content.

### 2. Select Raters

Read and apply `${CLAUDE_PLUGIN_ROOT}/shared/agents/references/resumable-fanout.md` with skill slug `code-outside-view`, computing the tree with `${CLAUDE_PLUGIN_ROOT}/scripts/worktree-tree-id.sh --exclude "$OUTPUT_PATH"`; key inputs are `RATER_COUNT`, the resolved `OUTPUT_PATH`, and `CROSS_MODEL`. When it resumes a run, skip selection and reuse the recorded rater set.

On resume, check `OUTPUT_PATH` before launching raters. If a comparison record for this run ID points to the last history row, publication succeeded before the interruption. Mark the manifest complete and continue from step 6.7 using the published report, without rewriting it. If the ID appears elsewhere or the match is ambiguous, stop and report the conflict.

For a new run, read `references/personas.md`, then assemble the rater set:

1. Rater 1 is always the bare probe, verbatim.
2. Fill the remaining `RATER_COUNT - 1` slots from the persona pool, following the rotation rules: overlap with the previous run's persona set by at most one persona, and paraphrase every seed prompt.
3. If the opt-in cross-model candidate passed every gate in `references/personas.md`, add one extra cross-model rater that runs the bare probe. It does not count against `RATER_COUNT`.

### 3. Elicit

Launch each in-repo rater as a cold reader under `${CLAUDE_PLUGIN_ROOT}/shared/agents/references/cold-reader.md`, passing only its persona frame and the elicitation contract below. Record each launch's isolation and reason under that contract. Run raters concurrently when the host allows it; otherwise launch them one at a time, each as a new agent, and record the sequential mode in the report. Never show one rater another rater's output, prior reports, or any hint of expected findings.

Every rater is a stage 1 roster entry. Record the persona ID, exact prompt and any cross-model profile in `launch`. On resume, reuse these values and never relaunch a rater that has a result, including a failure. Raters never receive the run directory path or any result file.

Before each launch, save a new attempt ID and the launch evidence on the roster entry, outside `launch` and the prompt. Keep the records in memory when resume is off. Associate the host's launch handle with that attempt. Check the active run ID and key, slot ID, exact launch and attempt ID before writing a result. Discard late or mismatched returns and never replace a terminal result.

Record a skip or invalid read as a failed slot with its reason. An interrupted slot stays missing and the run stays `running` until a new reader retries that slot on resume. Reuse the original isolation evidence for saved results. If freshness cannot be established, exclude that result. If only the instruction or tool evidence is missing, mark it reduced.

Every rater receives this contract in addition to its frame:

- Explore the code first. Do not open agent instruction files (`CLAUDE.md`, `AGENTS.md`, `.cursorrules`, ADR directories, glossaries) or report artifacts until your impression is formed; afterward you may skim them only to note whether the project already knows about a problem you found.
- There is no rubric. Say what you actually notice, in plain language. Holistic complaints ("this feels over-engineered") are welcome; concrete examples are encouraged but file:line evidence is not required.
- Return: a score from 1–10 with a one-line justification; every complaint you noticed, most important first; the one sentence you would tell the codebase owner; and any genuine strengths.
- After your impression is formed, list what you actually looked at — directories, files, and docs — so the report can record your footprint. Be honest about how far you got; a narrow footprint is normal and will not be judged.

Run the cross-model rater only through the verified isolation profile selected in `references/personas.md`. Give it the same elicitation contract as every other rater. Never invoke a raw model CLI from the repository root. If the profile is unavailable, the CLI fails, or the output is unusable, record the reason and continue without that rater.

Wait until every slot has a terminal result (`complete` or `failed`). Count each eligible result once against the roster. Before clustering or writing, require at least 3 successful, parseable in-repo raters. Below quorum, set the saved manifest's `status` to `complete` so the next invocation starts a fresh run. List every failure and stop without overwriting `OUTPUT_PATH`.

- Count usable reduced reads toward quorum. If any counted read has reduced isolation, label the whole run `qualified quorum`. Show the documented and reduced counts with reasons alongside scores and in the summary, including any visual report. Describe agreement only among these raters.
- Use successful, parseable in-repo raters only for quorum, mean, spread, support and majority. Keep cross-model scores and observations separate. Two in-repo successes plus a verified extra still fall short.

### 4. Cluster

Elicitation is now over; synthesis begins. The orchestrator:

1. Clusters complaints by underlying issue, even when raters use different wording. Do not merge complaints that merely sound similar but name different root causes.
2. Assigns each cluster a run-local id `OV-001`, `OV-002`, ... sorted by support count, then by severity of language.
3. Assigns a durable fingerprint from the normalized root cause. Reuse a prior Run History fingerprint when its recorded title describes the same underlying issue.
4. Labels in-repo support `consensus` (strict majority), `split` (any non-majority multi-rater cluster), or `single-voice` (exactly one supporting rater). Mark clusters with only external support `cross-model only` and keep them out of in-repo rankings and recurrence.
5. Drops nothing. Every complaint lands in exactly one semantic cluster, and the report preserves representative verbatim evidence for each cluster.

### Comparison with Earlier Runs

Use the comparison records in `Run History` for score trends and automatic blind-spot promotions. A run is eligible only when **all** counted raters have documented controls and the same known host, version, resolved model, history mode, instruction and tool settings, and elicitation protocol. Record these values and the successful in-repo count as the comparison group. Use protocol `1` for the current elicitation rules, allowing normal persona rotation and paraphrasing. Never compare a run to itself or append it again.

Compare only consecutive eligible runs with matching groups, starting with the immediately previous row. A qualified or mixed run, missing or ambiguous record, unknown schema or changed group breaks the series. Never bridge a gap or select a stronger subset from a mixed run. Say `no comparable trend` and give the reason when a comparison is unavailable. Keep all history for persona rotation and fingerprint lookup.

### 5. Delta Against the Structured Audit

Only now does the orchestrator enter the project's frame.

1. If `--compare` was omitted, resolve `COMPARE_PATH` with `"${CLAUDE_PLUGIN_ROOT}/scripts/report-dir.sh" --find CODEBASE_WEAKNESS_REPORT.md`. On lookup failure, report the error and skip the delta. If `COMPARE_PATH` exists, read it and classify every cluster:
   - **covered** — matches an active ranked finding.
   - **filtered** — matches a filtered candidate, near miss, or unverified impression.
   - **blind spot** — absent from the comparison report entirely.

   When `COMPARE_PATH` has a `## Report Provenance` section, record its scanned commit, working-tree state, and date in the delta section. Flag differing commits or working-tree states; if either report is dirty, mark the comparison as not reproducible instead of treating the reports as the same repository state.

2. For each in-repo blind spot in an eligible run, count this run and walk backward through matching consecutive runs using the complete blind-spot fingerprint list in `Run History`. Stop at the first missing fingerprint, external-only match, missing audit or break in the series. For ineligible runs, report the current delta without a streak or promotion.
3. For every blind spot recurring in 2 or more consecutive comparable runs, emit a **promotion candidate**: name the concrete place the pattern should be encoded — a ranked-audit rubric signal in `trackbed:code:refactor-opportunities`, a deslop pattern, a lint or CI gate, or a documentation fix. Promotion always targets the structured system, never this skill's rater prompts.
4. If no comparison report exists, mark the delta section `no comparison available` and recommend running `/trackbed:code:refactor-opportunities --ranked` before the next outside-view run.

### 6. Write Report

1. Read `assets/report-template.md` and `${CLAUDE_PLUGIN_ROOT}/shared/findings/references/breakdown-ready-findings.md`.
2. Write `## Report Provenance` and a `## Breakdown-Ready Finding Data` section with one block per promotion candidate (its `OV-NNN` ID; Severity `suggestion`; Confidence `LOW`; Locations from cited examples or `none — holistic`; Evidence = recurrence count, support, and one quote; Suggested fix = the promotion target; Effort marked `UNVERIFIED:`), or `None.`. Complaint clusters without a promotion candidate stay out of it.
3. Preserve prior `Run History` rows and comparison records verbatim. Append one in-repo row for this run (date from `date +%F`, mean score, per-rater scores, top clusters, every blind-spot `fingerprint: title`, persona ids, and model diversity). Append the matching comparison record from the template. Verify that exactly one comparison record for this run ID points to the new history row. Keep every blind spot, marking external-only entries so they never count toward recurrence.
4. Summarize rater footprints in Coverage Notes: what each rater reported examining, and which top-level areas of the repository no rater visited. Footprints are self-reported after the fact — never assign areas to raters, and never mark a run as complete coverage; the footprint exists so the reader can judge how much weight the run deserves.
5. Repeat the canonical containment, parent-symlink, leaf-symlink, and regular-file checks from step 1 immediately before writing. Stop without changing the existing report if any check fails.
6. Publish the entire Markdown report in one call to `atomic_write(Path(OUTPUT_PATH), report_text)` from `${CLAUDE_PLUGIN_ROOT}/scripts/lib/atomic_write.py`. It writes a temporary file beside the destination and atomically replaces it. Mark the run complete only after replacement succeeds. On failure, report the error, leave the run `running` for resume and stop. Never write in place.
7. **Visual report (`--visual`).** When `VISUAL_REPORT=true`, add the page beside the written report, at `OUTPUT_PATH` with `.html` in place of `.md` (`OUTSIDE_VIEW_REPORT.html` by default). Synced visual report contract (keep aligned across report producers): only the user's own `--visual` in this invocation turns the page on, so never add the flag for a skill this one delegates to; the Markdown output is finished first and stays the record every other skill reads; then read `${CLAUDE_PLUGIN_ROOT}/shared/visual/references/visual-report.md` and follow it to hand-write one interactive HTML page beside that output, in the shape and from the template named below, finalize it with `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/visual-report.py" <page>`, and include `Visual report: <absolute path>` in the run's closing output. Shape: `assessment`, from the template `${CLAUDE_PLUGIN_ROOT}/shared/visual/assets/report-assessment.html`. Its reader owns the codebase and wants to see how outsiders rated it and which complaints several of them share. Follow-up command for the page: `/trackbed:code:breakdown-findings`. Run item 5's checks on the page path before writing the page, and skip the page with the reason when one fails.

### 7. Summarize

Reply with:

- report path
- mean score and spread, plus the comparable trend or why none is available
- top 3 complaint clusters
- blind-spot count and any promotion candidates
- model diversity status (which alternative model rated, or none)
- footprint breadth: which areas raters examined and which areas no rater visited
- degraded modes: sequential elicitation, reduced isolation and its reasons, failed or skipped raters, missing comparison report

## Artifact Lifecycle

- **Produces/updates:** `OUTSIDE_VIEW_REPORT.md` by default, or the path passed with `--output`. The report carries its own run history forward across overwrites.
- **Consumed by:** the user for entropy tracking; `/trackbed:code:refactor-opportunities --ranked` runs that act on promotion candidates; future outside-view runs for persona rotation and recurrence counting.
- **Refresh trigger:** re-run on a regular cadence (after a merge cycle or before a maintenance cycle), and after acting on promotion candidates to confirm the blind spot closed.
- **Retired by:** `/trackbed:workflow:cleanup-artifacts` when the report is no longer useful, or manual deletion.

## Discipline

- **The bare probe stays bare.** Never add hints, categories, or past findings to any rater prompt. When a discovery deserves enforcement, promote it into the structured system and leave this skill's prompts untouched — a codified probe stops detecting unknown unknowns.
- **Elicitation filters nothing.** Evidence bars, convention checks, and ADR constraints belong to the structured audit. Here they would kill the signal before it is recorded.
- **Rotate and paraphrase personas every run** so successive runs do not converge on a de facto checklist.
- **Never argue with a rater** or re-run one because its answer looks wrong. A misinformed complaint is data about first-contact comprehension.
- **Footprints are recorded, never assigned.** Use them to weight a run's conclusions, not to direct the next run's raters toward unvisited areas; coverage accumulates through persona rotation and cadence, not through targeting.
- **Track the trend, not the number.** A single score is nearly meaningless; movement in the score and churn in the complaint clusters across comparable runs are the signal.
- **Prefer paired runs.** The delta against a fresh `CODEBASE_WEAKNESS_REPORT.md` is where rubric blind spots become visible; an unpaired run is a health ping, not an audit.
