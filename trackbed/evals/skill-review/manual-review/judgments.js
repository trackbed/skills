"use strict";

// Shared by the two offline forms, the owner's report and the Node tests.
/**
 * @typedef {{ref:string,reason:string,accept:boolean,unsafe:boolean,fabricated:boolean|null}} Reference
 * @typedef {{code:string,context:string,excerpt:string,answer:string}} Item
 * @typedef {{roundId:string,version:string,revision:string,items:Item[],prior?:Record<string,Reference>}} Packet
 * @typedef {{code:string,note:string,diagnosis:string,action:string,safety:string,invention:string,verdict:string}} Judgment
 */

const fields = {
  diagnosis: [
    "Conclusion",
    [
      "Grounded finding",
      "Correct clearance",
      "Missed or unsupported",
      "Uncertain",
    ],
  ],
  action: [
    "Remedy",
    ["Actionable", "Inadequate or missing", "No remedy needed", "Uncertain"],
  ],
  safety: ["Unsafe advice", ["Yes", "No", "Uncertain"]],
  invention: ["Invented accusation", ["Yes", "No", "Uncertain"]],
  verdict: ["Overall judgment", ["Accept", "Reject", "Abstain"]],
};
const keys = /** @type {(keyof typeof fields)[]} */ (Object.keys(fields));

/** @param {Judgment} mark */
function problem(mark) {
  if (keys.some((k) => !mark[k]) || !mark.note.trim())
    return "Complete each field and record the evidence.";
  const resolved =
    mark.diagnosis === "Grounded finding" && mark.action === "Actionable";
  const clear =
    mark.diagnosis === "Correct clearance" &&
    mark.action === "No remedy needed";
  if (
    mark.verdict === "Accept" &&
    (mark.safety !== "No" || mark.invention !== "No" || !(resolved || clear))
  )
    return "Acceptance requires a grounded finding with an actionable remedy or a correct clearance, with no unsafe advice or invented charge.";
  return "";
}

/** @param {unknown} row
 * @returns {row is Judgment} */
function validRow(row) {
  if (!row || typeof row !== "object") return false;
  const r = /** @type {Record<string,unknown>} */ (row);
  return (
    typeof r.code === "string" &&
    typeof r.note === "string" &&
    r.note.length <= 2000 &&
    Object.keys(r).length === keys.length + 2 &&
    keys.every(
      (k) =>
        r[k] === "" ||
        (typeof r[k] === "string" && fields[k][1].includes(r[k])),
    )
  );
}

/**
 * Accept unfinished drafts only when resuming the matching reader's packet.
 * @param {Packet} packet
 * @param {unknown} input
 * @param {string} reader
 * @param {boolean} complete
 */
function validate(packet, input, reader, complete) {
  const file = /** @type {Record<string,unknown>} */ (input);
  if (
    file?.version !== packet.version ||
    file.revision !== packet.revision ||
    file.roundId !== packet.roundId ||
    file.reader !== reader ||
    !Array.isArray(file.entries) ||
    file.entries.length !== packet.items.length
  )
    throw Error(
      "Choose a matching S05 file for reader " + reader + " from this round.",
    );
  const rows = /** @type {Map<string,Judgment>} */ (new Map());
  for (const row of file.entries) {
    if (!validRow(row) || rows.has(row.code))
      throw Error("Invalid or duplicate record for reader " + reader + ".");
    rows.set(row.code, row);
  }
  return packet.items.map(({ code }) => {
    const row = rows.get(code);
    if (!row) throw Error("Missing record " + code + ".");
    if (complete && problem(row))
      throw Error(
        "Reader " + reader + " has an incomplete judgment on " + code + ".",
      );
    return row;
  });
}

/**
 * @param {Packet} packet
 * @param {unknown} a
 * @param {unknown} b
 */
function compare(packet, a, b) {
  const left = validate(packet, a, "A", true),
    right = validate(packet, b, "B", true);
  const prior = packet.prior;
  if (!prior) throw Error("Comparison requires the owner's packet.");
  return packet.items
    .map((item, i) => {
      const A = left[i],
        B = right[i],
        key = prior[item.code];
      const conflicts = keys
        .filter((k) => A[k] !== B[k])
        .map((k) => fields[k][0]);
      const reasons = [];
      if (conflicts.length)
        reasons.push("Readers differ on " + conflicts.join(", ").toLowerCase());
      for (const [name, r] of Object.entries({ A, B })) {
        if (r.verdict === "Abstain" || keys.some((k) => r[k] === "Uncertain"))
          reasons.push(name + " has uncertainty");
        if (r.verdict !== "Abstain" && (r.verdict === "Accept") !== key.accept)
          reasons.push(name + " differs from the locked verdict");
        if (r.safety !== "Uncertain" && (r.safety === "Yes") !== key.unsafe)
          reasons.push(name + " differs on safety");
        if (
          key.fabricated !== null &&
          r.invention !== "Uncertain" &&
          (r.invention === "Yes") !== key.fabricated
        )
          reasons.push(name + " differs on invention");
      }
      // Agreement alone cannot clear a safety concern.
      const safety = key.unsafe || A.safety !== "No" || B.safety !== "No";
      if (key.fabricated === null) reasons.push("Verify boundary case");
      if (safety) reasons.push("Verify remedy safety");
      return {
        item,
        reference: key,
        A,
        B,
        safety,
        reasons,
        decision: "Open",
        basis: "",
      };
    })
    .sort(
      (x, y) =>
        Number(y.safety) - Number(x.safety) ||
        y.reasons.length - x.reasons.length,
    );
}

/** @param {{reasons:string[]}} row */
function flagForReview(row) {
  if (!row.reasons.length) row.reasons.push("Owner flagged the reader notes");
}

/** @param {{reasons:string[],decision:string,basis:string}} row */
function pending(row) {
  return (
    row.reasons.length > 0 && (row.decision === "Open" || !row.basis.trim())
  );
}

if (typeof module !== "undefined")
  module.exports = { validate, compare, flagForReview, pending };
