# Instruction Prune Report

- **Date:** {TODAY}
- **Repository:** {repo name} at `{full HEAD SHA}` ({clean | dirty (N paths)})
- **Scope:** {whole repository | paths}
- **Eval directory:** `{eval-dir}`
- **Stopped at:** {Step N, with the reason | completed}

## Outcome

{Two or three sentences: agent-facing text before and after in bytes, how many rules became checks, what the ablation decided, and what was deleted.}

| Measure                  | Before | After |
| ------------------------ | -----: | ----: |
| Agent-facing text files  |    {n} |   {n} |
| Bytes, `auto` reach      |    {n} |   {n} |
| Bytes, `listed` reach    |    {n} |   {n} |
| Bytes, `on-demand` reach |    {n} |   {n} |
| Checks added             |        |   {n} |

## Claim Ledger

| Class | Claims | Deleted | Became checks | Kept |
| --- | --: | --: | --: | --: |
| restates | {n} | {n} |  |  |
| enforceable | {n} | {n} | {n} | {n, each with the reason it stayed} |
| judgment | {n} | {n} |  | {n} |

The full ledger is `{eval-dir}/ledger.md`.

## Rules Now Enforced

| Claim | Source line | Check | Wiring | Red run | Green run |
| --- | --- | --- | --- | --- | --- |
| {CLM-NNN} | `{path:line}` | {file and rule} | {command and CI job} | {command, exit, diagnostic excerpt} | {command, exit} |

## Pre-Registration

- **Lock:** `{eval-dir}/prereg.lock.json`, plan `{sha256}`, written {timestamp}, before the first run.
- **Tasks:** {id: one line, base commit, why it is representative, probes and points}.
- **Conditions:** A = {text set}; B = {text set}; C = {text set}. Snapshots differ only in the text under test (checked by `build`).
- **Prune rule:** {verbatim from the plan, in words}.
- **Agent model:** {model}. **Judge model:** {model}. **Replicates:** {n} per condition per task.

## Scorecard

{Paste the `score` output.}

## Leak Audit

| Run                 | Finding                | Disposition                |
| ------------------- | ---------------------- | -------------------------- |
| {task/condition/rN} | {leak line from audit} | {rerun as rN, or excluded} |

{Or: "No leaks in N runs." Always state the positive control: the skills the A runs listed at start.}

## What Agents Actually Read

| Text     | Reach   | Opened in A runs | Invoked                    |
| -------- | ------- | ---------------- | -------------------------- |
| `{path}` | {reach} | {k of n}         | {skill invocations or n/a} |

**No observed open:** {paths excluding possible preloads}.

**Possible preloads:** {root files and imports with unverified load status}.

## Where Text Helped or Hurt

{Per comparison: the per-task deltas, the decision, and, for any delta below zero, what the transcripts and bundles show the extra text caused.}

## Deletions Applied

| Text | Rule outcome | Action |
| --- | --- | --- |
| `{path}` | {comparison and decision} | {deleted, reduced to the minimal root, or kept} |

**Selected tested condition:** {condition and any later drop verdict the scorecard left unapplied}.

## Failure Modes Turned into Checks

| Failure seen in runs | Runs     | Check added | Red run            |
| -------------------- | -------- | ----------- | ------------------ |
| {pattern}            | {k of n} | {check}     | {command and exit} |

## Cost and Coverage

- Agent attempts: {n} ({invalid} invalid, {k} retries). Judge attempts: {n}. Reported estimated spend: {USD}. Reserved for attempts without a cost estimate: {USD}. Approved scheduling budget: {USD}.
- Degraded modes: {for example, a single task, a probe that could not run, a judge reply rerun}.

## Follow-Ups

- {Claims that need a stronger rung or a refactor, with `$trackbed:code:encode-constraint` or `$trackbed:code:refactor-opportunities`}
- {Text the rule kept but that no run opened}
