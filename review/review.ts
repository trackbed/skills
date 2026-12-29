import {
  hasTestAssertion,
  validateReviewFindings,
  type ReviewCandidate,
} from "./finding-validation.ts";

function object(value: unknown, field: string): Record<string, unknown> {
  if (!value || typeof value !== "object" || Array.isArray(value)) {
    throw new Error(`${field} must be an object`);
  }
  return value as Record<string, unknown>;
}

function text(value: unknown, field: string) {
  if (typeof value !== "string" || !value.trim()) {
    throw new Error(`${field} must be a nonempty string`);
  }
  return value;
}

function excerpt(value: unknown, field: string) {
  if (value === undefined) return;
  const entry = object(value, field);
  return {
    path: text(entry.path, field + ".path"),
    text: text(entry.text, field + ".text"),
  };
}

export function parseSnapshot(value: unknown) {
  const input = object(value, "snapshot");
  if (input.version !== 1) throw new Error("Expected snapshot version 1");
  const diff = input.diff === undefined ? [] : input.diff;
  if (!Array.isArray(diff)) throw new Error("diff must be an array");
  if (!Array.isArray(input.omittedFiles))
    throw new Error("omittedFiles must be an array");

  const snapshot = {
    caller: excerpt(input.caller, "caller"),
    guard: excerpt(input.guard, "guard"),
    description:
      input.description === undefined
        ? undefined
        : text(input.description, "description"),
    target: text(input.target, "target"),
    mergeBase: text(input.mergeBase, "mergeBase"),
    head: text(input.head, "head"),
    omittedFiles: input.omittedFiles.map((path, i) =>
      text(path, `omittedFiles[${i}]`),
    ),
    source: excerpt(input.source, "source"),
    test: excerpt(input.test, "test"),
    diff: diff.map((item, i) => {
      const field = `diff[${i}]`;
      const { path, line, before, after } = object(item, field);
      if (typeof line !== "number" || !Number.isSafeInteger(line) || line < 1) {
        throw new Error(`${field}.line must be a positive integer`);
      }
      return {
        path: text(path, field + ".path"),
        line,
        before: text(before, field + ".before"),
        after: text(after, field + ".after"),
      };
    }),
  };
  const paths = new Set(snapshot.diff.map((change) => change.path));
  if (snapshot.omittedFiles.some((path) => paths.has(path))) {
    throw new Error("omittedFiles cannot include a path in diff");
  }
  return { ...snapshot, reviewedFiles: [...paths] };
}

export type Snapshot = ReturnType<typeof parseSnapshot>;

// A scripted proposal for the invented store. Never execute snapshot text.
function simulateReview({ diff, source, test }: Snapshot): {
  gaps: string[];
  findings: ReviewCandidate[];
} {
  const gaps: string[] = [];
  const candidates = diff.filter(
    ({ before, after }) =>
      before.trim() === "return discounted ?? listPrice;" &&
      after.trim() === "return discounted || listPrice;",
  );
  const change = candidates.find(({ path }) => path === source?.path);
  const expectedSource = `export function checkout(listPrice: number, coupon: string) {
  const discounted = coupon === "FREE" ? 0 : null;
  return discounted || listPrice;
}`;
  const expectedTest = 'assert.equal(checkout(40, "FREE"), 0);';
  if (
    !source ||
    (candidates.length && (!change || !source.text.includes(expectedSource)))
  ) {
    gaps.push("source");
  }
  if (
    !test ||
    (candidates.length && !hasTestAssertion(test.text, expectedTest))
  ) {
    gaps.push("test");
  }
  if (!change || !test || gaps.length) return { gaps, findings: [] };
  return {
    gaps,
    findings: [
      {
        location: { path: change.path, line: change.line },
        assessment: "regression",
        before: change.before.trim(),
        after: change.after.trim(),
        assertion: expectedTest,
        consequence: "The customer is charged for a free order.",
        symbol: "checkout",
        severity: "Important",
        cause:
          "The || fallback treats a discounted price of zero as a missing price.",
        trigger: 'checkout(40, "FREE")',
        expected: "Charge $0 for the free order.",
        observed: "The customer pays the full $40.",
        evidence: [change.path, test.path],
        suggestedFix:
          "Use discounted ?? listPrice to preserve zero and fall back on null.",
      },
    ],
  };
}

type Finding = {
  location: { path: string; line: number };
  symbol: string;
  severity: string;
  cause: string;
  trigger: string;
  expected: string;
  observed: string;
  evidence: string[];
  suggestedFix: string;
};

export function reviewResult<T extends Finding>(
  snapshot: Snapshot,
  gaps: string[],
  findings: T[],
) {
  const { target, mergeBase, head, reviewedFiles, omittedFiles } = snapshot;
  if (omittedFiles.length && !gaps.includes("omittedFiles")) {
    gaps.push("omittedFiles");
  }
  return {
    version: 1,
    target,
    mergeBase,
    head,
    coverage: {
      status: gaps.length ? "incomplete" : "complete",
      reviewedFiles,
      omittedFiles,
      gaps,
    },
    findings,
  };
}

export function replayReview(value: unknown) {
  const snapshot = parseSnapshot(value);
  const review = simulateReview(snapshot);
  const { coverage, findings, exclusions } = validateReviewFindings(
    snapshot,
    review.findings,
    review.gaps,
  );
  return {
    ...reviewResult(snapshot, coverage.gaps, findings),
    exclusions,
  };
}
