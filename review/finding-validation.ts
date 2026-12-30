import { createHash } from "node:crypto";
import type { Snapshot } from "./review.ts";

export type ReviewCandidate = {
  location: { path: string; line: number };
  symbol: string;
  severity: "Critical" | "Important" | "Suggestion" | "FYI";
  cause: string;
  trigger: string;
  expected: string;
  observed: string;
  evidence: string[];
  suggestedFix: string;
  assessment: "regression" | "pre-existing" | "preference" | "contradicted";
  before: string;
  after: string;
  assertion: string;
  setup?: string;
  consequence: string;
};

function findingId({ location, symbol, cause }: ReviewCandidate) {
  const key = [location.path, symbol.trim(), cause.trim().replace(/\s+/g, " ")];
  return createHash("sha256").update(JSON.stringify(key)).digest("hex");
}

// The replay uses literal assertions. Skip quoted examples and comments as
// whole tokens so a URL inside a string cannot hide the following assertion.
export function hasTestAssertion(text: string, assertion: string) {
  const tokens =
    /"(?:\\[\s\S]|[^"\\])*"|'(?:\\[\s\S]|[^'\\])*'|`(?:\\[\s\S]|[^`\\])*`|\/\/.*|\/\*[\s\S]*?(?:\*\/|$)|(?<identifier>[A-Za-z_$][\w$]*)/g;
  for (const token of text.matchAll(tokens)) {
    if (token.groups?.identifier && text.startsWith(assertion, token.index))
      return true;
  }
  return false;
}

// Accept only a local binding immediately followed by an assertion on its result.
function citesTrigger(
  text: string,
  assertion: string,
  trigger: string,
  setup = "",
) {
  if (!setup.trim()) return assertion.includes(trigger);
  const assignment =
    /^(?:const|let)\s+([A-Za-z_$][\w$]*)\s*=\s*([\s\S]+?)\s*;?$/.exec(
      setup.trim(),
    );
  if (!assignment || assignment[2] !== trigger) return false;
  const argument = /^[\w$.]+\(\s*([\w$]+)\s*[,)]/.exec(assertion);
  if (argument?.[1] !== assignment[1]) return false;
  for (
    let start = text.indexOf(setup);
    start !== -1;
    start = text.indexOf(setup, start + 1)
  ) {
    const end = start + setup.length;
    const rest = text.slice(end).trimStart();
    if (
      rest.startsWith(assertion) &&
      hasTestAssertion(
        text,
        text.slice(start, text.length - rest.length + assertion.length),
      )
    )
      return true;
  }
  return false;
}

function exclusionReason(
  snapshot: Snapshot,
  candidate: ReviewCandidate,
  gaps: Set<string>,
) {
  const { location, assessment, severity, evidence, before, after, assertion } =
    candidate;
  if (severity !== "Important" && severity !== "Critical")
    return "below Important";
  if (assessment === "pre-existing" || assessment === "preference")
    return assessment;

  const { diff, source, test } = snapshot;
  const matches = diff.filter(
    (item) => item.path === location?.path && item.line === location.line,
  );
  const [change] = matches;
  if (
    !change ||
    change.before === change.after ||
    matches.some(
      ({ before, after }) => before !== change.before || after !== change.after,
    )
  ) {
    gaps.add("location");
    return "invalid location";
  }
  if (
    !source ||
    !test ||
    source.path !== change.path ||
    !evidence?.includes(source.path) ||
    !evidence.includes(test.path) ||
    evidence.some((path) => path !== source.path && path !== test.path) ||
    !before?.trim() ||
    !after?.trim() ||
    !candidate.symbol?.trim() ||
    !assertion?.trim()
  ) {
    gaps.add("evidence");
    return "missing evidence";
  }
  if (assessment !== "regression") return "contradicted";
  const {
    symbol,
    cause,
    trigger,
    expected,
    observed,
    consequence,
    suggestedFix,
  } = candidate;
  if (
    ![cause, trigger, expected, observed, consequence, suggestedFix].every(
      (field) => field?.trim(),
    )
  ) {
    return "unsupported failure path";
  }
  if (change.before.trim() === change.after.trim()) return "pre-existing";
  if (
    before.trim() !== change.before.trim() ||
    after.trim() !== change.after.trim()
  ) {
    return "contradicted";
  }
  if (
    !source.text.split("\n").some((line) => line.trim() === after.trim()) ||
    !source.text.includes(symbol.trim()) ||
    !hasTestAssertion(test.text, assertion.trim())
  ) {
    gaps.add("evidence");
    return "missing evidence";
  }
  if (
    !citesTrigger(
      test.text,
      assertion.trim(),
      trigger.trim(),
      candidate.setup?.trim(),
    )
  ) {
    gaps.add("evidence");
    return "missing evidence";
  }
  if (expected.trim() === observed.trim()) return "contradicted";
}

export function validateReviewFindings(
  snapshot: Snapshot,
  candidates: ReviewCandidate[],
  priorGaps: string[] = [],
) {
  const gaps = new Set(priorGaps);
  if (!snapshot.diff.length) gaps.add("diff");
  if (!snapshot.source) gaps.add("source");
  if (!snapshot.test) gaps.add("test");
  if (snapshot.omittedFiles.length) gaps.add("omittedFiles");

  const findings = new Map<string, ReviewCandidate & { id: string }>();
  const exclusions: {
    location: ReviewCandidate["location"];
    cause: string;
    reason: string;
  }[] = [];

  // Resolve ties by content so reviewer order never selects the published wording.
  const ordered = candidates.toSorted((a, b) => {
    if (a.severity !== b.severity) return a.severity < b.severity ? -1 : 1;
    const left = JSON.stringify(a);
    const right = JSON.stringify(b);
    return left < right ? -1 : left > right ? 1 : 0;
  });
  for (const candidate of ordered) {
    const { location, cause } = candidate;
    const reason = exclusionReason(snapshot, candidate, gaps);
    if (reason) {
      exclusions.push({ location, cause, reason });
      continue;
    }
    const id = findingId(candidate);
    if (findings.has(id)) {
      exclusions.push({ location, cause, reason: "duplicate" });
    } else {
      findings.set(id, { ...candidate, id });
    }
  }
  return {
    findings: [...findings.values()],
    exclusions,
    coverage: {
      status: gaps.size ? "incomplete" : "complete",
      gaps: [...gaps].sort(),
    },
  };
}
