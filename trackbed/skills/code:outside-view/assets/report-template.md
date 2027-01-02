# Outside View Report Template

Use this structure when writing `OUTSIDE_VIEW_REPORT.md` or a custom `--output` path. Replace all placeholders. Carry the previous report's `Run History` rows forward verbatim before appending the current run.

```markdown
# Outside View Report

**Date:** {YYYY-MM-DD} **Project:** {project} **Raters:** {successful / planned in-repo} **Model diversity:** {alternative model id | none + reason} **Output:** {path}

## Report Provenance

- **Producer:** trackbed:code:outside-view
- **Scope:** full repository
- **Scanned commit:** {full git rev-parse HEAD at run start, or none (not a git repository)}
- **Working tree:** {clean / dirty (N paths) / none (not a git repository)}
- **Base branch:** none
- **Generated:** {YYYY-MM-DD}
- **Schema:** breakdown-ready-findings v1

## Scorecard

**Quorum:** {documented controls / qualified quorum} — {D} documented, {R} reduced. {Reasons by affected rater.}

| Rater | Frame        | Model   |  Score | One sentence to the owner |
| ----- | ------------ | ------- | -----: | ------------------------- |
| 1     | bare probe   | {model} | {n}/10 | {sentence}                |
| 2     | {persona id} | {model} | {n}/10 | {sentence}                |

**Mean:** {mean}/10 **Spread:** {min}–{max} **Trend:** {vs matching previous run, or no comparable trend and reason}

**Cross-model observation:** {separate score and notes or skip reason, excluded from in-repo totals}

## Complaint Clusters

### OV-001: {Cluster title}

- **Support:** {k} of {N successful in-repo raters} ({consensus | split | single-voice | cross-model only})
- **Fingerprint:** {durable normalized root-cause fingerprint}
- **Raters:** {rater numbers / persona ids}
- **Representative quotes:** {one or two verbatim complaint excerpts}
- **Examples cited:** {files or areas raters pointed at, or "none — holistic"}

{Repeat for each cluster. Drop nothing; single-complaint clusters are normal.}

## Strengths

{What raters genuinely praised. Keeps the score interpretable and guards against reading every run as bad news.}

## Delta vs Structured Audit

**Compared against:** {report path + its date + its scanned commit (flag when it differs from this run's), or "no comparison available — run /trackbed:code:refactor-opportunities --ranked before the next outside-view run"}

| Cluster | Status | Structured-audit reference |
| --- | --- | --- |
| OV-001 | {covered / filtered / blind spot} | {WA-### / filtered-candidate note / —} |

## Rubric Blind Spot Candidates

{Show all blind spots. Give a streak only for eligible in-repo observations. Otherwise explain why no promotion applies.}

- **OV-00N ({title})** — {seen in k consecutive comparable runs / no streak and reason}. {Promotion candidate: name the concrete target — a ranked-audit rubric signal in `trackbed:code:refactor-opportunities`, a deslop pattern, a lint or CI gate, or a documentation fix — or "watch: first appearance, no promotion yet".}

## Breakdown-Ready Finding Data

{One block per promotion candidate above, or "None.". Complaint clusters without a promotion candidate stay out of this section.}

### OV-00N: {title}

- **Severity:** suggestion
- **Confidence:** LOW
- **Locations:** {examples cited, as path or path:line; …, or none — holistic}
- **Evidence:** {recurrence count, support, and one representative quote}
- **Suggested fix:** {the promotion target}
- **Effort:** UNVERIFIED: {S / M / L}

## Coverage Notes

- **Elicitation mode:** {concurrent subagents | sequential}
- **Rater isolation:** {documented controls or reduced isolation with each affected rater and reason}
- **Failed or skipped raters:** {none | which and why}
- **Cross-model rater:** {ran via {cli} | unavailable | failed: reason}
- **Rater footprints (self-reported):**
  - Rater 1 ({frame}): {directories, files, and docs it reported examining}
  - Rater 2 ({frame}): {...}
- **Unvisited areas:** {top-level areas no rater reported touching, or "none — every major area touched by at least one rater"}
- **Footprint caveat:** footprints are self-reported after impressions formed; this run samples salience, it does not certify coverage. Weight conclusions accordingly.

## Run History

| Date | Mean | Scores | Top clusters | Blind spots | Personas | Model diversity |
| --- | --: | --- | --- | --- | --- | --- |
| {YYYY-MM-DD} | {mean} | {comma-separated} | {top 3 cluster titles} | {every `fingerprint: title`, or none} | {persona ids} | {model \| none + reason} |

### Comparison records

- v1 — row {1-based history data row}, run {run ID}, revision {commit and tree state}, group {host, version, model, history mode, instruction setting, tool limits, protocol, success count / ineligible and reason}, audit {available / missing}
  - {slot ID} — {host and version}, {history basis}, {instruction exposure}, {tool limits}, {documented / reduced / skipped / failed and reason}
```

Append one comparison record per new history row with one detail line per in-repo slot. Use the fan-out run ID or a unique local ID when resume is off. Keep earlier rows and records unchanged. Never infer a legacy row's group from today's host. The complete `Blind spots` cell is the source for recurrence counting across comparable rows. Mark external-only fingerprints explicitly. Persona ids remain the source for rotation.
