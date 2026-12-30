import { createHash, randomUUID } from "node:crypto";
import { lstatSync, readFileSync, renameSync, writeFileSync } from "node:fs";
import { pathToFileURL } from "node:url";
import { validateReviewFindings } from "./finding-validation.ts";
import { guidance, model, reviewWithOpenAI } from "./openai-review.ts";
import { parseSnapshot, replayReview } from "./review.ts";

function check(ok: unknown, message: string): asserts ok {
  if (!ok) throw new Error(message);
}

function label(value: unknown): value is string {
  return typeof value === "string" && !!value.trim();
}

// Bump when the trial prompt, response schema or validation rules change.
const rulesVersion = "trial-v2";

function record(value: unknown): value is Record<string, unknown> {
  return !!value && typeof value === "object" && !Array.isArray(value);
}

function batch<T>(
  input: unknown,
  parse: (row: Record<string, unknown> & { head: string }) => T,
) {
  check(Array.isArray(input) && input.length === 20, "Expected 20 cases");
  const heads = new Set<string>();
  return Array.from(input, (row, index) => {
    try {
      check(
        label(row?.head) && !heads.has(row.head),
        "Missing or duplicate head",
      );
      heads.add(row.head);
      return parse(row);
    } catch (error) {
      throw new Error(
        `Case ${index + 1}: ${error instanceof Error ? error.message : String(error)}`,
        { cause: error },
      );
    }
  });
}

function digest(value: unknown) {
  return createHash("sha256").update(JSON.stringify(value)).digest("hex");
}

type PaidOptions = Parameters<typeof reviewWithOpenAI>[1];

async function reviewCase(
  snapshot: ReturnType<typeof parseSnapshot>,
  options?: PaidOptions,
) {
  const value = { ...snapshot, version: 1, description: undefined };
  if (!options) {
    const start = performance.now();
    const result = replayReview(value);
    return {
      ...result,
      run: {
        rulesVersion,
        model: "checkout-simulator-v1",
        guidance: "checkout-rules-v1",
        durationMs: Math.ceil(performance.now() - start),
      },
    };
  }
  const result = await reviewWithOpenAI(value, options);
  const { coverage, findings, exclusions } = validateReviewFindings(
    snapshot,
    result.findings,
    [
      ...result.coverage.gaps,
      ...snapshot.reviewedFiles
        .filter((path) => path !== snapshot.source?.path)
        .map((path) => "source:" + path),
    ],
  );
  return {
    ...result,
    coverage: { ...result.coverage, ...coverage },
    findings,
    exclusions,
    run: { ...result.run, rulesVersion },
  };
}

type TrialResult = Awaited<ReturnType<typeof reviewCase>> & {
  gradeKey: string;
};

function gradeKey({
  target,
  mergeBase,
  head,
  findings,
}: {
  target: unknown;
  mergeBase: unknown;
  head: unknown;
  findings: unknown;
}) {
  return digest([target, mergeBase, head, findings]);
}

function checkpoint(path: string, resume: boolean, inputKey: string) {
  function serialize() {
    return JSON.stringify({ signature: digest([inputKey, results]), results });
  }
  const results: TrialResult[] = [];
  if (resume) {
    const stat = lstatSync(path);
    check(
      stat.isFile() && !(stat.mode & 0o077),
      "Expected a private checkpoint file",
    );
    const saved = read(path);
    check(
      record(saved) &&
        saved.signature === digest([inputKey, saved.results]) &&
        Array.isArray(saved.results) &&
        saved.results.length <= 20,
      "Checkpoint does not match these snapshots or reviewer",
    );
    for (const result of saved.results) {
      check(result?.gradeKey === gradeKey(result), "Invalid checkpoint result");
      results.push(result);
    }
  } else {
    writeFileSync(path, serialize(), { flag: "wx", mode: 0o600 });
  }
  return {
    results,
    save() {
      const temp = path + "." + randomUUID();
      writeFileSync(temp, serialize(), { flag: "wx", mode: 0o600 });
      renameSync(temp, path);
    },
  };
}

export async function replayTrial(
  input: unknown,
  options?: PaidOptions,
  progress?: { path: string; resume: boolean },
) {
  const snapshots = batch(input, parseSnapshot);
  const saved =
    options && progress
      ? checkpoint(
          progress.path,
          progress.resume,
          digest([model, guidance, rulesVersion, snapshots]),
        )
      : undefined;
  const results: TrialResult[] = saved?.results ?? [];
  for (const snapshot of snapshots.slice(results.length)) {
    const result = await reviewCase(snapshot, options);
    results.push({ ...result, gradeKey: gradeKey(result) });
    saved?.save();
  }
  return results;
}

function measure(value: unknown): value is number {
  return typeof value === "number" && Number.isFinite(value) && value >= 0;
}

export function scoreTrial(input: unknown, key: unknown) {
  check(
    key && typeof key === "object" && "cases" in key,
    "Expected a grading key",
  );
  const cost = "costUsd" in key ? key.costUsd : undefined;
  check(cost === undefined || measure(cost), "Invalid costUsd");
  const grades = new Map(batch(key.cases, (row) => [row.head, row] as const));
  let proposed = 0,
    useful = 0,
    unrated = 0,
    falseReports = 0,
    caught = 0,
    controls = 0,
    durationMs = 0;
  const priorMisses: string[] = [];
  const cases = batch(
    input,
    ({ version, head, mergeBase, target, coverage, run, findings }) => {
      const grade = grades.get(head);
      check(
        grade && (grade.kind === "regression" || grade.kind === "control"),
        "Missing or invalid case grade",
      );
      check(
        version === 1 &&
          label(mergeBase) &&
          label(target) &&
          record(run) &&
          label(run.model) &&
          label(run.guidance) &&
          label(run.rulesVersion) &&
          measure(run.durationMs),
        "Invalid review metadata",
      );
      check(
        record(coverage) &&
          Array.isArray(coverage.gaps) &&
          coverage.gaps.every(label) &&
          coverage.status ===
            (coverage.gaps.length ? "incomplete" : "complete"),
        "Invalid coverage",
      );
      check(Array.isArray(findings), "Expected findings");
      check(
        grade.gradeKey === gradeKey({ head, mergeBase, target, findings }),
        "Grade does not match saved change or proposals",
      );
      const ids = new Set<string>();
      for (const finding of findings) {
        check(
          label(finding?.id) && !ids.has(finding.id),
          "Missing or duplicate finding ID",
        );
        ids.add(finding.id);
      }
      const ratings = grade.ratings === undefined ? {} : grade.ratings;
      check(record(ratings), "Invalid ratings");
      for (const [id, rating] of Object.entries(ratings)) {
        check(
          ids.has(id) && typeof rating === "boolean",
          "Invalid or unmatched rating",
        );
        if (rating) useful++;
      }
      proposed += ids.size;
      unrated += ids.size - Object.keys(ratings).length;
      durationMs += run.durationMs;
      let outcome;
      if (grade.kind === "control") {
        check(
          grade.caughtBy === undefined && grade.priorCaught === undefined,
          "Unexpected control match",
        );
        controls++;
        falseReports += ids.size;
        outcome = ids.size ? "false report" : "control";
      } else {
        check(
          grade.caughtBy === null ||
            (label(grade.caughtBy) && ids.has(grade.caughtBy)),
          "Expected a matched finding ID or null",
        );
        check(
          grade.priorCaught === undefined ||
            typeof grade.priorCaught === "boolean",
          "Invalid baseline",
        );
        if (grade.priorCaught === false) priorMisses.push(head);
        if (grade.caughtBy !== null) caught++;
        outcome = grade.caughtBy === null ? "missed" : "caught";
      }
      return {
        head,
        mergeBase,
        target,
        model: run.model,
        guidance: run.guidance,
        rulesVersion: run.rulesVersion,
        durationMs: run.durationMs,
        status: coverage.status,
        gaps: coverage.gaps,
        outcome,
        proposed: ids.size,
        priorCaught: grade.priorCaught ?? "unknown",
      };
    },
  );
  check(controls === 10, "Expected ten regressions and ten controls");
  const rated = proposed > 0 && unrated === 0;
  const incomplete = cases.filter((c) => c.status === "incomplete").length;
  return {
    caught,
    missed: 10 - caught,
    detection: `${caught}/10`,
    falseReports,
    useful,
    proposed,
    unrated,
    usefulness: rated
      ? `${Number(((100 * useful) / proposed).toFixed(2))}%`
      : "unknown",
    incomplete,
    durationMs,
    costUsd: cost ?? "unknown",
    costPerUsefulUsd:
      cost !== undefined && rated && useful > 0 ? cost / useful : "unknown",
    priorMisses,
    meetsTargets:
      rated && caught >= 7 && useful / proposed >= 0.8 && !incomplete,
    cases,
  };
}

function read(path: string): unknown {
  return JSON.parse(
    new TextDecoder("utf-8", { fatal: true }).decode(readFileSync(path)),
  );
}

if (
  process.argv[1] &&
  import.meta.url === pathToFileURL(process.argv[1]).href
) {
  try {
    const [mode, file, arg, ...extra] = process.argv.slice(2);
    let result;
    if (
      mode === "replay" &&
      file &&
      (!arg || arg === "--openai") &&
      (!extra.length ||
        (arg === "--openai" && extra.length === 1 && extra[0] === "--resume"))
    ) {
      const apiKey = process.env.OPENAI_API_KEY;
      if (arg) check(label(apiKey), "--openai requires OPENAI_API_KEY");
      result = await replayTrial(
        read(file),
        arg ? { apiKey: apiKey! } : undefined,
        arg
          ? { path: file + ".checkpoint", resume: extra.length === 1 }
          : undefined,
      );
    } else if (mode === "score" && file && arg && !extra.length) {
      result = scoreTrial(read(file), read(arg));
    } else
      throw new Error(
        "Usage: node trial.ts replay <snapshots.json> [--openai [--resume]] | score <runs.json> <grades.json>",
      );
    writeFileSync(1, JSON.stringify(result, null, 2) + "\n");
  } catch (error) {
    console.error(
      "Cannot run trial:",
      error instanceof SyntaxError ? "invalid JSON" : String(error),
    );
    process.exitCode = 1;
  }
}
