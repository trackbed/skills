// @ts-check
/*
 * Visual report runtime.
 * scripts/visual-report.py copies this file into the page's runtime script element.
 * Never paste it into a page by hand. The page contract is in
 * shared/visual/references/visual-report.md.
 *
 * The page it runs in is a snapshot of a Markdown report. Its job is to help a
 * person read that report: an outline of every entry, ways to move from one
 * entry to the next, filters that narrow what is shown, and a triage prompt to
 * hand the reader's decisions back. Everything here reads the page, never the
 * network: the injected Content-Security-Policy allows no requests, and triage
 * decisions stay in this browser's localStorage.
 */
"use strict";

(function () {
  /**
   * @typedef {{ path: string, line: number | null }} ReportLocation
   * @typedef {{ decision: "accept" | "dismiss", note: string, updatedAt?: string }} Decision
   * @typedef {{ decisions: Record<string, Decision>, cleared: Record<string, string> }} TriageState
   * @typedef {{
   *   id: string,
   *   title: string,
   *   facets: Record<string, string>,
   *   location: string,
   *   removes?: string[],
   *   text: string,
   *   order: number,
   *   triageable: boolean,
   *   reference: boolean,
   * }} EntryData
   * @typedef {{
   *   acceptLabel: string,
   *   dismissLabel: string,
   *   acceptedLabel: string,
   *   dismissedLabel: string,
   *   acceptedPhrase: string,
   *   dismissedPhrase: string,
   * }} DecisionLabels The words on the buttons, on a decided entry, and after a count
   * @typedef {{
   *   shape?: string,
   *   runId?: string,
   *   producer: string,
   *   source: string,
   *   generated: string,
   *   commit: string,
   *   root: string,
   *   facets: string[],
   *   followups: string[],
   *   nounOne?: string,
   *   nounMany?: string,
   * } & DecisionLabels} ReportMeta
   * @typedef {{ theme: "auto" | "light" | "dark", editor: string, custom: string, keys: boolean }} Settings
   */

  const SEVERITIES = ["critical", "high", "medium", "low", "suggestion"];
  const TRIAGE_FACET = "triage";
  const TRIAGE_VALUES = ["accepted", "dismissed", "undecided"];
  /** @type {Record<string, { label: string, template: string }>} */
  const EDITORS = {
    vscode: { label: "VS Code", template: "vscode://file{path}:{line}" },
    cursor: { label: "Cursor", template: "cursor://file{path}:{line}" },
    zed: { label: "Zed", template: "zed://file{path}:{line}" },
    windsurf: { label: "Windsurf", template: "windsurf://file{path}:{line}" },
  };
  const BLOCKED_SCHEMES = ["javascript", "data", "vbscript", "blob"];
  const SETTINGS_KEY = "trackbed-report:settings";
  const UNSAVED_NOTICE =
    "Not saved: this browser is not storing decisions. Copy the prompt before you close this page.";

  // ---------- Pure helpers (exported for tests) ----------

  /**
   * @param {string} value
   * @returns {string}
   */
  function label(value) {
    return value.replace(/[-_]+/g, " ").trim();
  }

  /**
   * @param {string} value
   * @returns {string}
   */
  function titleCase(value) {
    const text = label(value);
    return text.charAt(0).toUpperCase() + text.slice(1);
  }

  /**
   * Reads `path`, `path:line`, `path:start-end`, or `path:line:column`.
   * @param {string} text
   * @returns {ReportLocation | null}
   */
  function parseLocation(text) {
    const value = text.trim();
    if (!value) return null;
    const match = /^(.*?):(\d+)(?:[-:]\d+)*$/.exec(value);
    if (match && match[1]) return { path: match[1], line: Number(match[2]) };
    return { path: value, line: null };
  }

  /**
   * @param {string} template
   * @returns {boolean}
   */
  function isEditorTemplate(template) {
    const match = /^([a-z][a-z0-9+.-]*):\/\//i.exec(template.trim());
    if (!match) return false;
    return (
      !BLOCKED_SCHEMES.includes(match[1].toLowerCase()) &&
      template.includes("{path}")
    );
  }

  /**
   * @param {string} template
   * @param {string} root
   * @param {ReportLocation | null} location
   * @returns {string | null}
   */
  function editorUrl(template, root, location) {
    if (!location || !root || !isEditorTemplate(template)) return null;
    const isAbsolute =
      location.path.startsWith("/") || /^[A-Za-z]:[\\/]/.test(location.path);
    const joined = isAbsolute
      ? location.path
      : `${root.replace(/[\\/]+$/, "")}/${location.path}`;
    // Every editor template expects the path to start with one slash, including `C:/...`.
    const absolute = `/${joined.replace(/\\/g, "/").replace(/^\/+/, "")}`;
    const encoded = encodeURI(absolute).replace(/[?#]/g, (ch) =>
      encodeURIComponent(ch),
    );
    return template
      .trim()
      .replace(/\{path\}/g, encoded)
      .replace(/\{line\}/g, String(location.line ?? 1));
  }

  /**
   * @param {string} a
   * @param {string} b
   * @returns {number}
   */
  function compareText(a, b) {
    const left = Number(a.replace(/[,%\s]/g, ""));
    const right = Number(b.replace(/[,%\s]/g, ""));
    if (a.trim() && b.trim() && Number.isFinite(left) && Number.isFinite(right))
      return left - right;
    return a.localeCompare(b, undefined, {
      numeric: true,
      sensitivity: "base",
    });
  }

  /**
   * @param {string} value
   * @returns {number}
   */
  function severityRank(value) {
    const rank = SEVERITIES.indexOf(value);
    return rank === -1 ? SEVERITIES.length : rank;
  }

  /**
   * @param {EntryData} a
   * @param {EntryData} b
   * @param {string} key `order`, `location`, or a facet name
   * @returns {number}
   */
  function compareEntries(a, b, key) {
    let result = 0;
    if (key === "severity") {
      result =
        severityRank(a.facets.severity ?? "") -
        severityRank(b.facets.severity ?? "");
    } else if (key === "location") {
      result = compareMissingLast(a.location, b.location);
    } else if (key !== "order") {
      result = compareMissingLast(a.facets[key] ?? "", b.facets[key] ?? "");
    }
    return result || a.order - b.order;
  }

  /**
   * @param {string} a
   * @param {string} b
   * @returns {number}
   */
  function compareMissingLast(a, b) {
    if (!a || !b) return a === b ? 0 : a ? -1 : 1;
    return compareText(a, b);
  }

  /**
   * @param {Decision | undefined} decision
   * @returns {string}
   */
  function triageValue(decision) {
    if (!decision) return "undecided";
    return decision.decision === "accept" ? "accepted" : "dismissed";
  }

  /**
   * Values within one facet are alternatives; facets and search terms all have to match.
   * @param {EntryData} entry
   * @param {Record<string, string[]>} filters
   * @param {string} query
   * @param {Decision | undefined} decision
   * @returns {boolean}
   */
  function matches(entry, filters, query, decision) {
    for (const [facet, selected] of Object.entries(filters)) {
      if (selected.length === 0) continue;
      // An entry with triage off has no decision to filter by, not an undecided one.
      if (facet === TRIAGE_FACET && !entry.triageable) return false;
      const value =
        facet === TRIAGE_FACET
          ? triageValue(decision)
          : (entry.facets[facet] ?? "");
      if (!selected.includes(value)) return false;
    }
    const terms = query.toLowerCase().split(/\s+/).filter(Boolean);
    return terms.every((term) => entry.text.includes(term));
  }

  /**
   * @param {EntryData[]} entries
   * @param {string} facet
   * @returns {[string, number][]} in severity order for `severity`, otherwise in report order
   */
  function countBy(entries, facet) {
    /** @type {Map<string, number>} */
    const counts = new Map();
    for (const entry of entries) {
      const value = entry.facets[facet];
      if (value) counts.set(value, (counts.get(value) ?? 0) + 1);
    }
    const pairs = [...counts.entries()];
    if (facet === "severity")
      pairs.sort((a, b) => severityRank(a[0]) - severityRank(b[0]));
    return pairs;
  }

  /**
   * The next shown entry in one direction, or `current` when there is none.
   * Positions follow the order entries have on the page.
   * @param {boolean[]} shown
   * @param {number} current -1 when the reader is on no entry yet
   * @param {1 | -1} direction
   * @returns {number}
   */
  function stepIndex(shown, current, direction) {
    for (
      let index = current + direction;
      index >= 0 && index < shown.length;
      index += direction
    ) {
      if (shown[index]) return index;
    }
    return current;
  }

  /**
   * Where the reader lands when a filter hides the entry they are on: that
   * entry when it is still shown, else the next shown one, else the previous
   * shown one, else -1.
   * @param {boolean[]} shown
   * @param {number} current
   * @returns {number}
   */
  function nearestShownIndex(shown, current) {
    if (current < 0 || current >= shown.length) return -1;
    if (shown[current]) return current;
    const after = stepIndex(shown, current, 1);
    if (after !== current) return after;
    const before = stepIndex(shown, current, -1);
    return before !== current ? before : -1;
  }

  /**
   * The next shown entry that still needs a decision, wrapping past the end, or -1.
   * @param {boolean[]} waiting whether each position is shown, triageable, and undecided
   * @param {number} current
   * @returns {number}
   */
  function nextWaitingIndex(waiting, current) {
    for (let offset = 1; offset <= waiting.length; offset += 1) {
      const index = (current + offset + waiting.length) % waiting.length;
      if (waiting[index]) return index;
    }
    return -1;
  }

  /**
   * @param {string} pathname
   * @param {string} generated
   * @returns {string}
   */
  function storageKey(pathname, generated) {
    return `trackbed-report:v1:${pathname}:${generated}`;
  }

  /** @param {unknown} value @returns {value is string} */
  function isTimestamp(value) {
    if (typeof value !== "string" || value.length !== 24) return false;
    const time = Date.parse(value);
    return Number.isFinite(time) && new Date(time).toISOString() === value;
  }

  /**
   * Stored triage, reduced to well-formed decisions and the time each cleared
   * entry was cleared. A clear is stored as a null decision with its time;
   * runtimes from before clears were stored ignore it on read and drop it on
   * write. A decision stored without a time is older than any edit.
   * @param {unknown} raw
   * @returns {TriageState}
   */
  function sanitizeTriage(raw) {
    /** @type {TriageState} */
    const state = { decisions: {}, cleared: {} };
    if (!raw || typeof raw !== "object") return state;
    for (const [id, value] of Object.entries(raw)) {
      if (!value || typeof value !== "object") continue;
      const { decision, note, updatedAt } =
        /** @type {Record<string, unknown>} */ (value);
      if (decision === "accept" || decision === "dismiss") {
        state.decisions[id] = {
          decision,
          note: typeof note === "string" ? note : "",
          ...(isTimestamp(updatedAt) ? { updatedAt } : {}),
        };
      } else if (decision === null && isTimestamp(updatedAt))
        state.cleared[id] = updatedAt;
    }
    return state;
  }

  /**
   * Fold another copy of the triage into this one, keeping the later edit of
   * each entry, whether a decision, a note, or a clear.
   * @param {TriageState} current
   * @param {TriageState} incoming
   * @returns {TriageState}
   */
  function mergeTriage(current, incoming) {
    /** @type {TriageState} */
    const merged = {
      decisions: { ...current.decisions },
      cleared: { ...current.cleared },
    };
    /** @param {string} id */
    const held = (id) =>
      Object.hasOwn(merged.decisions, id) || Object.hasOwn(merged.cleared, id)
        ? (merged.decisions[id]?.updatedAt ?? merged.cleared[id] ?? "")
        : null;
    for (const [id, decision] of Object.entries(incoming.decisions)) {
      const time = held(id);
      if (time === null || (decision.updatedAt ?? "") > time) {
        merged.decisions[id] = decision;
        delete merged.cleared[id];
      }
    }
    for (const [id, cleared] of Object.entries(incoming.cleared)) {
      const time = held(id);
      if (time === null || cleared > time) {
        merged.cleared[id] = cleared;
        delete merged.decisions[id];
      }
    }
    return merged;
  }

  /**
   * A tab owns its decisions and merges other tabs' edits before each write.
   * Resolve storage on each access because even the getter can be blocked.
   * @param {string} key
   * @param {() => Pick<Storage, "getItem" | "setItem"> | null} getStorage
   */
  function createTriage(key, getStorage) {
    let lastStamp = 0;
    let saved = true;
    let state = sanitizeTriage(readStore(getStorage(), key));
    /** @param {TriageState} next */
    function adopt(next) {
      state = next;
      for (const { updatedAt } of Object.values(state.decisions))
        if (updatedAt) lastStamp = Math.max(lastStamp, Date.parse(updatedAt));
      for (const time of Object.values(state.cleared))
        lastStamp = Math.max(lastStamp, Date.parse(time));
    }
    adopt(state);

    // Every local edit follows all observed edits, even after clock rollback.
    function stamp() {
      lastStamp = Math.max(Date.now(), lastStamp + 1);
      return new Date(lastStamp).toISOString();
    }

    function save() {
      const storage = getStorage();
      saved = storage !== null;
      if (storage)
        adopt(
          syncTriage(storage, key, state, () => {
            saved = false;
          }),
        );
    }

    return {
      get state() {
        return state;
      },
      // False while the browser has not kept the latest edit.
      get saved() {
        return saved;
      },
      /** @param {string} id @param {Decision["decision"]} decision */
      decide(id, decision) {
        const { decisions, cleared } = state;
        if (decisions[id]?.decision === decision) {
          delete decisions[id];
          cleared[id] = stamp();
        } else {
          decisions[id] = {
            decision,
            note: decisions[id]?.note ?? "",
            updatedAt: stamp(),
          };
          delete cleared[id];
        }
        const dismissed = decisions[id]?.decision === "dismiss";
        save();
        return dismissed;
      },
      /** @param {string} id @param {string} note */
      setNote(id, note) {
        const held = state.decisions[id];
        if (!held) return false;
        state.decisions[id] = { ...held, note, updatedAt: stamp() };
        save();
        return true;
      },
      clear() {
        const now = stamp();
        for (const id of Object.keys(state.decisions)) state.cleared[id] = now;
        state.decisions = {};
        save();
      },
      // Storage events already represent a write. Never echo one back.
      /** @param {string | null} changedKey @param {string | null} raw */
      receive(changedKey, raw) {
        if (changedKey !== key) return false;
        let stored;
        try {
          stored = raw ? JSON.parse(raw) : null;
        } catch {
          return false;
        }
        adopt(mergeTriage(state, sanitizeTriage(stored)));
        return true;
      },
    };
  }

  /**
   * @param {Pick<Storage, "getItem"> | null} storage
   * @param {string} key
   * @returns {unknown}
   */
  function readStore(storage, key) {
    try {
      const raw = storage?.getItem(key);
      return raw ? JSON.parse(raw) : null;
    } catch {
      return null;
    }
  }

  /**
   * The one way triage reaches this browser's storage. Another tab may have
   * written since this page last looked, so read what is stored, merge both
   * ways, write the result, and hand it back for the page to show. Storage that
   * refuses leaves the page working for this visit and calls `onRefused`.
   * @param {Pick<Storage, "getItem" | "setItem">} storage
   * @param {string} key
   * @param {TriageState} state
   * @param {() => void} [onRefused]
   * @returns {TriageState}
   */
  function syncTriage(storage, key, state, onRefused) {
    const stored = readStore(storage, key);
    const merged = mergeTriage(state, sanitizeTriage(stored));
    /** @type {Record<string, unknown>} */
    const out = {};
    for (const [id, time] of Object.entries(merged.cleared))
      out[id] = { decision: null, updatedAt: time };
    Object.assign(out, merged.decisions);
    try {
      storage.setItem(key, JSON.stringify(out));
    } catch {
      // Private browsing or a full quota.
      onRefused?.();
    }
    return merged;
  }

  /**
   * @param {string} text
   * @returns {string}
   */
  function oneLine(text) {
    const flat = text.replace(/\s+/g, " ").trim();
    return flat.length > 160 ? `${flat.slice(0, 157)}...` : flat;
  }

  /**
   * The text the reader pastes back to the agent. It names entries; the Markdown
   * report stays the record for what each entry says.
   * @param {ReportMeta} meta
   * @param {EntryData[]} entries
   * @param {Record<string, Decision>} triage
   * @param {string} followup
   * @returns {string}
   */
  function buildPrompt(meta, entries, triage, followup) {
    const triageable = entries.filter((entry) => entry.triageable);
    const accepted = triageable.filter(
      (entry) => triage[entry.id]?.decision === "accept",
    );
    const dismissed = triageable.filter(
      (entry) => triage[entry.id]?.decision === "dismiss",
    );
    const undecided = triageable.length - accepted.length - dismissed.length;
    const commit = meta.commit ? `, commit ${meta.commit.slice(0, 12)}` : "";
    const lines = [];
    if (followup) lines.push(followup, "");
    if (meta.shape === "changes") {
      pushChangeDecisions(lines, meta, triage, {
        accepted,
        dismissed,
        undecided,
        commit,
      });
      return `${lines.join("\n")}\n`;
    }
    lines.push(
      `Triage of ${meta.source} (${meta.producer}, generated ${meta.generated}${commit}).`,
      `${meta.source} is the record for what each ${noun(meta, 1)} says; this message only says which ${noun(meta, 2)} to act on.`,
      "",
    );
    if (accepted.length === 0) {
      lines.push(`No ${noun(meta, 2)} were accepted.`);
    } else {
      lines.push(
        `Act only on the ${accepted.length} accepted ${noun(meta, accepted.length)}:`,
      );
      for (const entry of accepted) {
        const severity = entry.facets.severity
          ? ` [${entry.facets.severity}]`
          : "";
        const location = entry.location ? ` (${entry.location})` : "";
        lines.push(
          `- ${entry.id}${severity} ${oneLine(entry.title)}${location}`,
        );
        pushRemoves(lines, entry);
        const note = oneLine(triage[entry.id].note);
        if (note) lines.push(`  Note: ${note}`);
      }
    }
    if (dismissed.length > 0) {
      lines.push(
        "",
        `Leave the ${dismissed.length} dismissed ${noun(meta, dismissed.length)} alone:`,
      );
      for (const entry of dismissed) {
        lines.push(`- ${entry.id} ${oneLine(entry.title)}`);
        pushRemoves(lines, entry);
        const note = oneLine(triage[entry.id].note);
        if (note) lines.push(`  Reason: ${note}`);
      }
    }
    if (undecided > 0) {
      lines.push(
        "",
        `${undecided} other ${noun(meta, undecided)} had no decision and should stay unchanged.`,
      );
    }
    return `${lines.join("\n")}\n`;
  }

  /**
   * Every word the page uses for the two decisions. A page that names no verb
   * reads "Accept", then "Accepted" and "2 accepted"; one that names "Run" reads
   * "Run" on the button and the decided entry, and "2 to run". A changes page
   * reports edits that are already made, so its verbs are Keep and Revert unless
   * it names others; its prompt reads a dismissal as work to undo.
   * @param {string} shape
   * @param {string} [accept]
   * @param {string} [dismiss]
   * @returns {DecisionLabels}
   */
  function decisionLabels(shape, accept, dismiss) {
    const changes = shape === "changes";
    const acceptVerb = accept || (changes ? "Keep" : "");
    const dismissVerb = dismiss || (changes ? "Revert" : "");
    return {
      acceptLabel: acceptVerb || "Accept",
      dismissLabel: dismissVerb || "Dismiss",
      acceptedLabel: acceptVerb || "Accepted",
      dismissedLabel: dismissVerb || "Dismissed",
      acceptedPhrase: acceptVerb
        ? `to ${acceptVerb.toLowerCase()}`
        : "accepted",
      dismissedPhrase: dismissVerb
        ? `to ${dismissVerb.toLowerCase()}`
        : "dismissed",
    };
  }

  /**
   * A changes page reports edits that are already made, so the work to hand
   * back is the dismissed ones: those are undone, and the rest stay.
   * @param {string[]} lines
   * @param {ReportMeta} meta
   * @param {Record<string, Decision>} triage
   * @param {{ accepted: EntryData[], dismissed: EntryData[], undecided: number, commit: string }} decisions
   */
  function pushChangeDecisions(lines, meta, triage, decisions) {
    const { accepted, dismissed, undecided, commit } = decisions;
    const { acceptLabel: keep, dismissLabel: undo } = meta;
    lines.push(
      `Decisions on the ${noun(meta, 2)} recorded in ${meta.source} (${meta.producer}, generated ${meta.generated}${commit}).`,
    );
    if (meta.runId) lines.push(`Apply run: ${oneLine(meta.runId)}`);
    lines.push(
      `${meta.source} is the record for what each ${noun(meta, 1)} did and what was there before; this message only says which ${noun(meta, 2)} to undo.`,
      "",
    );
    if (dismissed.length === 0) {
      lines.push(`No ${noun(meta, 2)} were marked ${undo}; undo nothing.`);
    } else {
      lines.push(
        `Undo only the ${dismissed.length} ${noun(meta, dismissed.length)} marked ${undo}, restoring what the record says was there before:`,
      );
      for (const entry of dismissed) {
        const severity = entry.facets.severity
          ? ` [${entry.facets.severity}]`
          : "";
        const location = entry.location ? ` (${entry.location})` : "";
        lines.push(
          `- ${entry.id}${severity} ${oneLine(entry.title)}${location}`,
        );
        const note = oneLine(triage[entry.id].note);
        if (note) lines.push(`  Reason: ${note}`);
      }
    }
    if (accepted.length > 0) {
      lines.push(
        "",
        `Leave the ${accepted.length} ${noun(meta, accepted.length)} marked ${keep} as ${accepted.length === 1 ? "it is" : "they are"}:`,
      );
      for (const entry of accepted) {
        lines.push(`- ${entry.id} ${oneLine(entry.title)}`);
        const note = oneLine(triage[entry.id].note);
        if (note) lines.push(`  Note: ${note}`);
      }
    }
    if (undecided > 0) {
      lines.push(
        "",
        `${undecided} other ${noun(meta, undecided)} had no decision and should stay as ${undecided === 1 ? "it is" : "they are"}.`,
      );
    }
  }

  /**
   * A fix names the findings it removes, so the follow-up skill, which works on
   * finding IDs, knows which findings the decision covers.
   * @param {string[]} lines
   * @param {EntryData} entry
   */
  function pushRemoves(lines, entry) {
    if (entry.removes?.length)
      lines.push(`  Removes: ${entry.removes.join(", ")}`);
  }

  /**
   * What the page calls its entries: "finding", "plans", "questions".
   * @param {Pick<ReportMeta, "nounOne" | "nounMany">} meta
   * @param {number} count
   * @returns {string}
   */
  function noun(meta, count) {
    return count === 1 ? meta.nounOne || "entry" : meta.nounMany || "entries";
  }

  const api = {
    SEVERITIES,
    noun,
    EDITORS,
    label,
    titleCase,
    parseLocation,
    isEditorTemplate,
    editorUrl,
    compareText,
    compareEntries,
    triageValue,
    matches,
    countBy,
    stepIndex,
    nearestShownIndex,
    nextWaitingIndex,
    storageKey,
    sanitizeTriage,
    createTriage,
    mergeTriage,
    syncTriage,
    buildPrompt,
    decisionLabels,
  };

  if (typeof module === "object" && module && module.exports)
    module.exports = api;
  if (typeof document === "undefined") return;

  // ---------- Page wiring ----------

  /**
   * @template {keyof HTMLElementTagNameMap} K
   * @param {K} tag
   * @param {Record<string, string>} [attrs] `class` and `text` set the class name and text content
   * @param {(Node | string)[]} [children]
   * @returns {HTMLElementTagNameMap[K]}
   */
  function el(tag, attrs, children) {
    const node = document.createElement(tag);
    for (const [name, value] of Object.entries(attrs ?? {})) {
      if (name === "class") node.className = value;
      else if (name === "text") node.textContent = value;
      else node.setAttribute(name, value);
    }
    for (const child of children ?? []) node.append(child);
    return node;
  }

  /** @param {string} text @param {Record<string, string>} [attrs] */
  function button(text, attrs) {
    return el("button", { type: "button", class: "tr-btn", text, ...attrs });
  }

  /**
   * @param {string} key
   * @param {unknown} value
   */
  function writeStore(key, value) {
    try {
      window.localStorage.setItem(key, JSON.stringify(value));
    } catch {
      // Private browsing or a full quota: the page still works for this visit.
    }
  }

  /**
   * @param {string} text
   * @returns {Promise<boolean>}
   */
  async function copyText(text) {
    try {
      if (navigator.clipboard) {
        await navigator.clipboard.writeText(text);
        return true;
      }
    } catch {
      // Fall through to the selection-based copy.
    }
    const area = el("textarea", { class: "tr-sr", "aria-hidden": "true" });
    area.value = text;
    document.body.append(area);
    area.select();
    let copied;
    try {
      copied = document.execCommand("copy");
    } catch {
      copied = false;
    }
    area.remove();
    return copied;
  }

  /**
   * @param {HTMLElement} button
   * @param {string} text
   */
  function wireCopy(button, text) {
    const idle = button.textContent ?? "copy";
    button.addEventListener("click", async () => {
      const copied = await copyText(text);
      button.textContent = copied ? "copied" : "copy failed";
      window.setTimeout(() => {
        button.textContent = idle;
      }, 1400);
    });
  }

  /**
   * @typedef {{
   *   node: HTMLElement,
   *   title: string,
   *   body: HTMLElement | null,
   *   fold: HTMLButtonElement | null,
   *   count: HTMLElement,
   *   empty: HTMLElement,
   *   navLink: HTMLAnchorElement,
   *   navCount: HTMLElement,
   *   navList: HTMLOListElement,
   * }} SectionItem
   */

  /**
   * @typedef {{
   *   node: HTMLElement,
   *   data: EntryData,
   *   body: HTMLElement,
   *   setOpen: (open: boolean) => void,
   *   navLink: HTMLAnchorElement,
   *   section: SectionItem | null,
   *   decide: ((decision: "accept" | "dismiss") => void) | null,
   *   refresh: () => void,
   * }} EntryItem
   */

  /** @typedef {{ main: HTMLElement, meta: ReportMeta, settings: Settings, triage: ReturnType<typeof readTriage> }} PageInputs */
  /** @typedef {ReturnType<typeof createPageContext>} PageContext */

  /** @param {HTMLElement} main @returns {ReportMeta} */
  function readMeta(main) {
    const shape = (main.dataset.shape ?? "").trim();
    const nouns =
      main.dataset.noun ??
      (shape === "findings" ? "finding findings" : "entry entries");
    const [nounOne, nounMany] = nouns.trim().split(/\s+/);
    return {
      shape,
      runId: main.dataset.runId,
      producer: main.dataset.producer ?? "",
      source: main.dataset.source ?? "",
      generated: main.dataset.generated ?? "",
      commit: main.dataset.commit ?? "",
      root: main.dataset.root ?? "",
      facets: (main.dataset.facets ?? "").split(/\s+/).filter(Boolean),
      followups: [
        ...document.querySelectorAll('meta[name="trackbed-followup"]'),
      ]
        .map((node) => node.getAttribute("content") ?? "")
        .filter(Boolean),
      ...decisionLabels(
        shape,
        main.dataset.acceptLabel,
        main.dataset.dismissLabel,
      ),
      nounOne,
      nounMany,
    };
  }

  function browserStorage() {
    try {
      return window.localStorage;
    } catch {
      return null;
    }
  }

  /** @returns {Settings} */
  function readSettings() {
    const stored = /** @type {Partial<Settings> | null} */ (
      readStore(browserStorage(), SETTINGS_KEY)
    );
    return {
      theme:
        stored?.theme === "light" || stored?.theme === "dark"
          ? stored.theme
          : "auto",
      editor: typeof stored?.editor === "string" ? stored.editor : "none",
      custom: typeof stored?.custom === "string" ? stored.custom : "",
      keys: stored?.keys !== false,
    };
  }

  /** @param {ReportMeta} meta */
  function readTriage(meta) {
    const key = storageKey(
      window.location.pathname,
      meta.runId || meta.generated,
    );
    return createTriage(key, browserStorage);
  }

  /** @param {PageInputs} page */
  function addProvenance({ main, meta }) {
    // The page states where it came from even when its author forgot to.
    const header = main.querySelector("[data-report-header]");
    if (header) {
      const provenance = el("p", { class: "tr-provenance" });
      /**
       * @param {string} name
       * @param {Node | string} value
       */
      const fact = (name, value) => {
        provenance.append(
          el("span", {}, [el("b", { text: name }), " ", value]),
        );
      };
      const isRelative =
        !/^[a-z][a-z0-9+.-]*:/i.test(meta.source) &&
        !meta.source.startsWith("/");
      fact("Producer", meta.producer);
      fact(
        "Source",
        isRelative
          ? el("a", { href: encodeURI(meta.source), text: meta.source })
          : meta.source,
      );
      fact("Generated", meta.generated.replace("T", " "));
      if (meta.commit) fact("Commit", meta.commit.slice(0, 12));
      const snapshot = el("p", {
        class: "tr-snapshot",
        text: `Snapshot of ${meta.source}, which stays the record. Later changes to that file do not appear here, and triage decisions are saved only in this browser.`,
      });
      if (meta.shape !== "findings") {
        header.append(provenance, snapshot);
        return;
      }
      const details = el("details", { class: "tr-source" }, [
        el("summary", { text: "Snapshot · source and date" }),
        provenance,
        snapshot,
      ]);
      const legend = main.querySelector(":scope > .tr-legend");
      const summary =
        main.querySelector(":scope > .tr-callout") ??
        main.querySelector(":scope > .tr-kpis");
      (summary ?? header).after(details);
      if (legend) details.after(legend);
      window.addEventListener("beforeprint", () => {
        if (details.open) return;
        details.open = true;
        window.addEventListener(
          "afterprint",
          () => details.removeAttribute("open"),
          { once: true },
        );
      });
    }
  }

  /** @param {PageInputs} page */
  function applyTheme({ settings }) {
    if (settings.theme === "auto")
      document.documentElement.removeAttribute("data-theme");
    else document.documentElement.setAttribute("data-theme", settings.theme);
  }

  /** @param {PageInputs} page */
  function readEntries({ main, meta }) {
    // Read every entry before the page is decorated, so search text and copy
    // text never include the controls added below.
    const entryNodes = /** @type {HTMLElement[]} */ ([
      ...main.querySelectorAll("[data-entry]"),
    ]);
    /** @type {EntryData[]} */
    const entries = entryNodes.map((node, order) => {
      /** @type {Record<string, string>} */
      const facets = {};
      for (const facet of meta.facets) {
        const value = node.getAttribute(`data-${facet}`);
        if (value) facets[facet] = value;
      }
      const id = node.dataset.id ?? `entry-${order + 1}`;
      const title = node.querySelector("h3")?.textContent?.trim() || id;
      const location =
        node.querySelector("[data-loc]")?.textContent?.trim() ?? "";
      // The severity label is shown on the badge the runtime adds later, so it is not in textContent yet.
      const text =
        `${id} ${Object.values(facets).join(" ")} ${node.dataset.severityLabel ?? ""} ${node.textContent ?? ""}`.toLowerCase();
      // Only the authored section marks a reference. A finding may itself be read-only or folded.
      const reference =
        meta.shape === "findings" &&
        !!node.closest("[data-section][data-collapsed]");
      const triageable = !node.closest('[data-triage="off"]');
      const removes = (node.dataset.removes ?? "").split(/\s+/).filter(Boolean);
      return {
        id,
        title,
        facets,
        location,
        removes,
        text,
        order,
        triageable,
        reference,
      };
    });
    const triageable = entries.filter((entry) => entry.triageable);
    // Filters and the summary use the report's own word for a severity level.
    /** @type {Record<string, string>} */
    const severityLabels = {};
    for (const node of entryNodes) {
      const value = node.dataset.severity;
      if (value && !severityLabels[value])
        severityLabels[value] = node.dataset.severityLabel || value;
    }
    const references = entries.filter((entry) => entry.reference);
    return { entryNodes, entries, triageable, severityLabels, references };
  }

  /**
   * @param {PageContext} page
   * @param {string} facet
   * @param {string} value
   */
  function shown({ severityLabels, triageWords }, facet, value) {
    if (facet === "severity") return severityLabels[value] ?? value;
    if (facet === TRIAGE_FACET)
      return (
        triageWords[/** @type {keyof typeof triageWords} */ (value)] ?? value
      );
    return value;
  }

  /** @param {PageInputs} inputs */
  function createPageContext(inputs) {
    const triageWords = {
      accepted: inputs.meta.acceptedPhrase,
      dismissed: inputs.meta.dismissedPhrase,
      undecided: "undecided",
    };

    /** @type {{ filters: Record<string, string[]>, query: string, sort: string }} */
    const view = { filters: {}, query: "", sort: "order" };
    const navigation = {
      // Both indexes refer to items. -1 means no entry.
      current: -1,
      pinned: -1,
      jumpedAt: -Infinity,
      wideNav: window.matchMedia("(min-width: 1180px)"),
    };
    /** @type {SectionItem[]} */
    const sections = [];
    /** @type {EntryItem[]} */
    const items = [];
    /** @type {{ location: ReportLocation | null, link: HTMLAnchorElement }[]} */
    const openLinks = [];
    const inventory = readEntries(inputs);
    const mixed = inventory.references.length > 0;
    return {
      ...inputs,
      ...inventory,
      triageWords,
      view,
      navigation,
      sections,
      items,
      openLinks,
      filters: createFilterControls(inputs.meta, mixed),
      bottomBar: createBottomBarControls(mixed ? "entry" : inputs.meta.nounOne),
    };
  }

  /** @param {PageContext} page */
  function showTriage(page) {
    for (const item of page.items) item.refresh();
    update(page);
  }

  /** @param {PageContext} page */
  function wireTriageStorage(page) {
    window.addEventListener("storage", (event) => {
      if (page.triage.receive(event.key, event.newValue)) showTriage(page);
    });
  }

  /** @param {PageContext} page */
  function decorateCopyBlocks({ main }) {
    for (const block of /** @type {HTMLElement[]} */ ([
      ...main.querySelectorAll("[data-copy], pre"),
    ])) {
      if (
        block.matches("pre") &&
        block.closest("[data-copy]") &&
        !block.hasAttribute("data-copy")
      )
        continue;
      const name = block.getAttribute("data-copy") || "block";
      const button = el("button", {
        type: "button",
        class: "tr-mini",
        "aria-label": `Copy ${name}`,
        text: "copy",
      });
      wireCopy(button, (block.textContent ?? "").trim());
      if (block.tagName === "CODE") {
        block.after(button);
      } else {
        block.classList.add("tr-copy-block");
        block.append(button);
      }
    }
  }

  /** @param {PageContext} page */
  function decorateLocations({ main, openLinks }) {
    for (const node of /** @type {HTMLElement[]} */ ([
      ...main.querySelectorAll("[data-loc]"),
    ])) {
      const text = (node.textContent ?? "").trim();
      node.classList.add("tr-loc");
      const copy = el("button", {
        type: "button",
        class: "tr-mini",
        "aria-label": `Copy ${text}`,
        text: "copy",
      });
      wireCopy(copy, text);
      const link = el("a", {
        class: "tr-mini",
        "aria-label": `Open ${text} in the editor`,
        text: "open",
      });
      link.hidden = true;
      if (node.closest("[data-where]")) {
        // An entry's own location line keeps its buttons in view.
        node.after(copy, link);
      } else {
        // In running text a button after every path would bury the sentence, so
        // the buttons wait above the path until it is pointed at or focused.
        node.classList.add("tr-loc-quiet");
        node.tabIndex = 0;
        node.append(el("span", { class: "tr-loc-actions" }, [copy, link]));
      }
      openLinks.push({ location: parseLocation(text), link });
    }
  }

  /** @param {PageContext} page */
  function applyEditor({ settings, meta, openLinks }) {
    const template =
      settings.editor === "custom"
        ? settings.custom
        : (EDITORS[settings.editor]?.template ?? "");
    for (const { location, link } of openLinks) {
      const url = editorUrl(template, meta.root, location);
      link.hidden = !url;
      if (url) link.href = url;
      else link.removeAttribute("href");
    }
  }

  /**
   * @param {SectionItem} section
   * @param {boolean} folded
   */
  function setFolded(section, folded) {
    if (!section.body || !section.fold) return;
    section.body.hidden = folded;
    section.fold.setAttribute("aria-expanded", String(!folded));
    section.node.classList.toggle("tr-folded", folded);
  }

  /** @param {PageContext} page */
  function decorateSections({ main, meta, sections }) {
    const sectionNodes = /** @type {HTMLElement[]} */ ([
      ...main.querySelectorAll("[data-section]"),
    ]);
    sectionNodes.forEach((node, index) => {
      if (!node.id) node.id = `section-${index + 1}`;
      const heading = node.querySelector("h2");
      const title = (heading?.textContent ?? node.id).trim();
      const count = el("span", { class: "tr-section-count" });
      const empty = el("p", {
        class: "tr-section-empty",
        text:
          meta.shape === "findings"
            ? "No matches in this section."
            : `No ${meta.nounMany} match the current filters.`,
      });
      empty.hidden = true;
      /** @type {HTMLElement | null} */
      let body = null;
      /** @type {HTMLButtonElement | null} */
      let fold = null;
      if (heading && heading.parentElement === node) {
        body = el("div", { class: "tr-section-body", id: `${node.id}-body` });
        for (const child of [...node.childNodes]) {
          if (child !== heading) body.append(child);
        }
        body.prepend(empty);
        node.append(body);
        fold = el("button", {
          type: "button",
          class: "tr-fold",
          "aria-controls": body.id,
        });
        while (heading.firstChild) fold.append(heading.firstChild);
        heading.append(fold, count);
      } else if (heading) {
        heading.append(count);
        heading.after(empty);
      }
      const navCount = el("span");
      const navLink = el(
        "a",
        { class: "tr-nav-section", href: `#${node.id}` },
        [el("span", { text: title }), navCount],
      );
      const navList = el("ol", { class: "tr-nav-entries" });
      /** @type {SectionItem} */
      const section = {
        node,
        title,
        body,
        fold,
        count,
        empty,
        navLink,
        navCount,
        navList,
      };
      fold?.addEventListener("click", () =>
        setFolded(section, !section.body?.hidden),
      );
      navLink.addEventListener("click", () => setFolded(section, false));
      setFolded(section, node.hasAttribute("data-collapsed"));
      sections.push(section);
    });
  }

  /** @param {PageContext} page */
  function decorateEntries(page) {
    const { entryNodes, entries, items, meta, sections } = page;
    entryNodes.forEach((node, index) => {
      const data = entries[index];
      if (!node.id)
        node.id = `entry-${data.id.replace(/[^A-Za-z0-9_-]+/g, "-")}`;
      node.tabIndex = -1;
      const heading =
        node.querySelector("h3") ?? el("h3", { text: data.title });
      const where = node.querySelector("[data-where]");
      const body = el("div", { class: "tr-entry-body", id: `${node.id}-body` });
      while (node.firstChild) body.append(node.firstChild);

      // Above the title: what kind of entry this is. Under it: where it is.
      const eyebrow = el("p", { class: "tr-eyebrow" }, [
        el("span", { class: "tr-id", text: data.id }),
      ]);
      if (data.facets.severity) {
        eyebrow.append(
          el("span", {
            class: "tr-sev",
            text: titleCase(shown(page, "severity", data.facets.severity)),
          }),
        );
      }
      for (const facet of meta.facets) {
        if (facet === "severity" || !data.facets[facet]) continue;
        eyebrow.append(
          el("span", {
            class: "tr-tag",
            title: titleCase(facet),
            text: label(data.facets[facet]),
          }),
        );
      }
      const decided = el("span", { class: "tr-decision" });
      decided.hidden = true;
      eyebrow.append(decided);
      const title = el("div", { class: "tr-entry-title" }, [eyebrow, heading]);
      if (where instanceof HTMLElement) {
        where.classList.add("tr-where");
        title.append(where);
      }
      const toggle = el("button", {
        type: "button",
        class: "tr-toggle",
        "aria-controls": body.id,
      });
      const head = el("div", { class: "tr-entry-head" }, [toggle, title]);
      node.append(head, body);

      /** @param {boolean} open */
      const setOpen = (open) => {
        body.hidden = !open;
        toggle.setAttribute("aria-expanded", String(open));
        toggle.setAttribute(
          "aria-label",
          `${open ? "Collapse" : "Expand"} ${data.id}`,
        );
      };
      setOpen(!node.hasAttribute("data-collapsed"));
      toggle.addEventListener("click", () => setOpen(Boolean(body.hidden)));
      head.addEventListener("click", (event) => {
        const target = event.target;
        if (
          target instanceof Element &&
          target.closest("a, button, input, select, textarea, code")
        )
          return;
        if (window.getSelection()?.toString()) return;
        setOpen(Boolean(body.hidden));
      });
      node.addEventListener("click", () => {
        if (node.hidden) return;
        page.navigation.pinned = index;
        setCurrent(page, index);
      });

      const mark = el("span", { class: "tr-nav-mark" });
      const navLink = el(
        "a",
        { class: "tr-nav-entry", href: `#${node.id}`, title: data.title },
        [
          el("span", { class: "tr-nav-dot" }),
          el("span", { class: "tr-nav-text", text: data.title }),
          mark,
        ],
      );
      if (data.facets.severity)
        navLink.setAttribute("data-severity", data.facets.severity);
      navLink.addEventListener("click", (event) => {
        event.preventDefault();
        if (meta.shape === "findings") setOpen(true);
        go(page, index);
      });
      const section =
        sections.find((candidate) => candidate.node.contains(node)) ?? null;
      section?.navList.append(el("li", {}, [navLink]));

      /** @type {EntryItem} */
      const item = {
        node,
        data,
        body,
        setOpen,
        navLink,
        section,
        decide: null,
        refresh: () => {},
      };
      items.push(item);
      if (data.triageable) wireEntryTriage(page, item, decided, mark);
    });
  }

  /**
   * @param {PageContext} page
   * @param {EntryItem} item
   * @param {HTMLElement} decided
   * @param {HTMLElement} mark
   */
  function wireEntryTriage(page, item, decided, mark) {
    const { data, node, navLink, setOpen } = item;
    const { acceptLabel, dismissLabel, acceptedLabel, dismissedLabel } =
      page.meta;
    const accept = button(acceptLabel);
    const dismiss = button(dismissLabel, { "data-tone": "dismiss" });
    const note = el("input", {
      type: "text",
      "aria-label": `Note for ${data.id}`,
      placeholder: "Note for the agent (optional)",
    });
    item.refresh = () => {
      const decision = page.triage.state.decisions[data.id];
      const state = triageValue(decision);
      accept.setAttribute("aria-pressed", String(state === "accepted"));
      dismiss.setAttribute("aria-pressed", String(state === "dismissed"));
      node.classList.toggle("tr-accepted", state === "accepted");
      node.classList.toggle("tr-dismissed", state === "dismissed");
      decided.hidden = !decision;
      decided.textContent =
        state === "accepted" ? acceptedLabel : dismissedLabel;
      navLink.setAttribute("data-triage", state);
      mark.textContent = state === "accepted" ? "\u2713" : "";
      note.hidden = !decision;
      const text = decision?.note ?? "";
      if (note.value !== text) note.value = text;
    };
    item.decide = (decision) => {
      // A dismissed entry closes, so what is left to read stands out.
      if (page.triage.decide(data.id, decision)) setOpen(false);
      showTriage(page);
    };
    accept.addEventListener("click", () => item.decide?.("accept"));
    dismiss.addEventListener("click", () => item.decide?.("dismiss"));
    note.addEventListener("input", () => {
      if (page.triage.setNote(data.id, note.value)) showTriage(page);
    });
    node.append(el("div", { class: "tr-triage" }, [accept, dismiss, note]));
    item.refresh();
  }

  /** @param {PageContext} page */
  function decorateTables({ main }) {
    for (const table of /** @type {HTMLTableElement[]} */ ([
      ...main.querySelectorAll("table"),
    ])) {
      const wrap = el("div", { class: "tr-table-wrap" });
      table.replaceWith(wrap);
      wrap.append(table);
      if (
        !table.hasAttribute("data-sortable") ||
        !table.tHead ||
        !table.tBodies[0]
      )
        continue;
      const headers = [...table.tHead.querySelectorAll("th")];
      headers.forEach((columnHeader, column) => {
        columnHeader.classList.add("tr-sortable");
        columnHeader.tabIndex = 0;
        const sort = () => {
          const ascending =
            columnHeader.getAttribute("aria-sort") !== "ascending";
          for (const other of headers) other.removeAttribute("aria-sort");
          columnHeader.setAttribute(
            "aria-sort",
            ascending ? "ascending" : "descending",
          );
          const tbody = table.tBodies[0];
          const rows = [...tbody.rows];
          rows.sort((a, b) => {
            const result = compareText(
              a.cells[column]?.textContent ?? "",
              b.cells[column]?.textContent ?? "",
            );
            return ascending ? result : -result;
          });
          tbody.append(...rows);
        };
        columnHeader.addEventListener("click", sort);
        columnHeader.addEventListener("keydown", (event) => {
          if (event.key !== "Enter" && event.key !== " ") return;
          event.preventDefault();
          sort();
        });
      });
    }
  }

  /** @param {ReportMeta} meta @param {boolean} mixed */
  function createFilterControls(meta, mixed) {
    /** @type {{ facet: string, value: string, chip: HTMLButtonElement, count: HTMLElement }[]} */
    const chips = [];
    const search = el("input", {
      type: "search",
      placeholder: mixed ? "Search (/)" : `Search ${meta.nounMany} (press /)`,
      "aria-label": `Search ${meta.nounMany}${mixed ? " and references" : ""}`,
    });
    const moreButton = button("", {
      "aria-controls": "tr-deck-more",
      "aria-expanded": "false",
    });
    const resultText = el("span");
    const clearFilters = button("Clear filters");
    const result = el("p", { class: "tr-result", role: "status" }, [
      resultText,
      clearFilters,
    ]);
    return { chips, search, moreButton, resultText, clearFilters, result };
  }

  /** @param {PageContext} page @param {EntryData[]} [matches] */
  function entryTotals({ entries, references, meta }, matches) {
    const findings = entries.length - references.length;
    const refs = references.length;
    const shownRefs = matches?.filter((entry) => entry.reference).length ?? 0;
    const prefix = matches ? `${matches.length - shownRefs} of ` : "";
    const total = `${prefix}${findings} ${noun(meta, findings)}`;
    if (!refs) return total;
    return `${total}, ${matches ? `${shownRefs} of ` : ""}${refs} ${refs === 1 ? "reference" : "references"}`;
  }

  /** @param {PageContext} page */
  function mountFilters(page) {
    const { main, meta, entries, triageable, sections, view, filters } = page;
    const { chips, search, moreButton, clearFilters, result } = filters;

    // ---------- Summary and filters ----------
    // What the reader needs first stays in view: how many entries, how severe,
    // and a search box. Every other filter and option is one click away.

    const deck = el("section", {
      class: "tr-deck",
      "aria-label": "Summary and filters",
    });
    const readOnly = entries.length - triageable.length;
    const total =
      meta.shape !== "findings" && triageable.length && readOnly
        ? `${triageable.length} ${noun(meta, triageable.length)} to decide, ${readOnly} for reference`
        : entryTotals(page);
    const deckTop = el("div", { class: "tr-deck-top" }, [
      el("span", { class: "tr-total", text: total }),
    ]);
    const more = el("div", { class: "tr-deck-more", id: "tr-deck-more" });
    more.hidden = true;

    const severityCounts = countBy(
      entries.filter((entry) => !entry.reference),
      "severity",
    );
    if (meta.facets.includes("severity") && severityCounts.length > 0) {
      const summary = severityCounts
        .map(
          ([value, count]) =>
            `${count} ${label(shown(page, "severity", value))}`,
        )
        .join(", ");
      const bar = el("div", {
        class: "tr-bar",
        role: "img",
        "aria-label": `Severity: ${summary}`,
      });
      for (const [value, count] of severityCounts) {
        const segment = el("span", {
          "data-severity": value,
          title: `${count} ${label(shown(page, "severity", value))}`,
        });
        segment.style.flexGrow = String(count);
        bar.append(segment);
      }
      deck.append(bar);
    }
    deck.append(deckTop);

    /**
     * @param {string} facet
     * @param {[string, number][]} values
     * @returns {HTMLElement | null}
     */
    const facetRow = (facet, values) => {
      if (values.length === 0) return null;
      const row = el(
        "div",
        {
          class: "tr-facet",
          role: "group",
          "aria-label": `Filter by ${label(facet)}`,
        },
        [el("span", { class: "tr-facet-name", text: titleCase(facet) })],
      );
      const refs = new Map(countBy(page.references, facet));
      for (const [value, count] of values) {
        const ref = refs.get(value) ?? 0;
        const text = ref
          ? `${count > ref ? `${count - ref} + ` : ""}${ref} ref`
          : String(count);
        const counter = el("b", { text });
        const chip = el(
          "button",
          { type: "button", class: "tr-chip", "aria-pressed": "false" },
          [titleCase(shown(page, facet, value)), counter],
        );
        if (facet === "severity") chip.setAttribute("data-severity", value);
        chip.addEventListener("click", () => {
          const selected = view.filters[facet] ?? [];
          view.filters[facet] = selected.includes(value)
            ? selected.filter((selectedValue) => selectedValue !== value)
            : [...selected, value];
          update(page);
        });
        chips.push({ facet, value, chip, count: counter });
        row.append(chip);
      }
      return row;
    };
    for (const facet of meta.facets) {
      const row = facetRow(facet, countBy(entries, facet));
      if (!row) continue;
      // The facet the page lists first is the one its reader reaches for most:
      // severity for findings, wave for plans. It sits beside the total.
      if (facet === meta.facets[0]) {
        row.classList.add("tr-facet-lead");
        deckTop.append(row);
      } else {
        more.append(row);
      }
    }
    if (triageable.length > 0) {
      const row = facetRow(
        TRIAGE_FACET,
        TRIAGE_VALUES.map((value) => [value, 0]),
      );
      if (row) more.append(row);
    }

    search.addEventListener("input", () => {
      view.query = search.value;
      update(page);
    });

    more.append(createToolbar(page));

    moreButton.addEventListener("click", () => {
      more.hidden = !more.hidden;
      moreButton.setAttribute("aria-expanded", String(!more.hidden));
    });
    const deckFind = el("div", { class: "tr-deck-find" });
    if (entries.length > 0) deckFind.append(search);
    deckFind.append(moreButton);
    deck.append(deckFind, more);

    clearFilters.addEventListener("click", () => {
      resetFilters(page);
      if (meta.shape === "findings") search.focus();
    });
    const slot = main.querySelector("[data-controls]");
    if (slot) slot.append(deck, result);
    else if (sections[0]) sections[0].node.before(deck, result);
    else main.append(deck, result);
  }

  /** @param {PageContext} page */
  function resetFilters(page) {
    const { view, filters } = page;
    view.filters = {};
    view.query = "";
    filters.search.value = "";
    update(page);
  }

  /** @param {PageContext} page */
  function createToolbar(page) {
    const { meta, view, items, sections, entries } = page;
    const sortSelect = el("select", { "aria-label": "Sort entries" }, [
      el("option", { value: "order", text: "Report order" }),
      ...meta.facets.map((facet) =>
        el("option", { value: facet, text: titleCase(facet) }),
      ),
      el("option", { value: "location", text: "Location" }),
    ]);
    sortSelect.addEventListener("change", () => {
      view.sort = sortSelect.value;
      sortEntries(page);
    });

    const expandAll = button("Expand all");
    expandAll.addEventListener("click", () => {
      for (const section of sections) setFolded(section, false);
      for (const item of items) item.setOpen(true);
    });
    const collapseAll = button("Collapse all");
    collapseAll.addEventListener("click", () => {
      for (const item of items) item.setOpen(false);
    });

    const toolbar = el("div", { class: "tr-toolbar" });
    if (entries.length > 0) {
      toolbar.append(
        el("label", {}, ["Sort", sortSelect]),
        expandAll,
        collapseAll,
      );
    }
    toolbar.append(createThemeButton(page));
    wireEditor(page, toolbar);
    return toolbar;
  }

  /** @param {PageContext} page */
  function createThemeButton(page) {
    const { settings } = page;
    const themeButton = el("button", { type: "button", class: "tr-btn" });
    const showTheme = () => {
      themeButton.textContent = `Theme: ${settings.theme}`;
    };
    themeButton.addEventListener("click", () => {
      settings.theme =
        settings.theme === "auto"
          ? "light"
          : settings.theme === "light"
            ? "dark"
            : "auto";
      writeStore(SETTINGS_KEY, settings);
      applyTheme(page);
      showTheme();
    });
    showTheme();
    return themeButton;
  }

  /**
   * @param {PageContext} page
   * @param {HTMLElement} toolbar
   */
  function wireEditor(page, toolbar) {
    const { meta, settings, openLinks } = page;
    if (meta.root && openLinks.length > 0) {
      const editorSelect = el(
        "select",
        { "aria-label": "Editor for open links" },
        [
          el("option", { value: "none", text: "No editor" }),
          ...Object.entries(EDITORS).map(([value, editor]) =>
            el("option", { value, text: editor.label }),
          ),
          el("option", { value: "custom", text: "Custom URL" }),
        ],
      );
      const custom = el("input", {
        type: "text",
        "aria-label": "Editor URL with {path} and {line}",
        placeholder: "myeditor://open?file={path}&line={line}",
      });
      editorSelect.value = editorSelect.querySelector(
        `option[value="${CSS.escape(settings.editor)}"]`,
      )
        ? settings.editor
        : "none";
      settings.editor = editorSelect.value;
      custom.value = settings.custom;
      custom.hidden = settings.editor !== "custom";
      editorSelect.addEventListener("change", () => {
        settings.editor = editorSelect.value;
        custom.hidden = settings.editor !== "custom";
        writeStore(SETTINGS_KEY, settings);
        applyEditor(page);
      });
      custom.addEventListener("input", () => {
        settings.custom = custom.value;
        writeStore(SETTINGS_KEY, settings);
        applyEditor(page);
      });
      toolbar.append(el("label", {}, ["Open in", editorSelect]), custom);
    }
    applyEditor(page);
  }

  /** @param {PageContext} page */
  function mountOutline({ sections, entries, meta, main }) {
    const nav = el("nav", { class: "tr-nav", "aria-label": "Report outline" }, [
      el("p", { class: "tr-nav-title", text: "In this report" }),
    ]);
    // Folded sections are reference material: they come last in the outline, under their own label.
    /** @param {SectionItem} section */
    const isReference = (section) => section.node.matches("[data-collapsed]");
    const decisionSections = sections.filter(
      (section) => !isReference(section),
    );
    const referenceSections = sections.filter(isReference);
    for (const section of decisionSections) {
      nav.append(section.navLink);
      if (section.navList.childElementCount > 0) nav.append(section.navList);
    }
    if (decisionSections.length > 0 && referenceSections.length > 0) {
      nav.append(el("p", { class: "tr-nav-divider", text: "Reference" }));
    }
    for (const section of referenceSections) {
      if (decisionSections.length > 0)
        section.navLink.classList.add("tr-nav-reference");
      nav.append(section.navLink);
      if (section.navList.childElementCount > 0) nav.append(section.navList);
    }
    if (sections.length > 1 || entries.length > 1) {
      document.body.prepend(nav);
      if (meta.shape === "findings") {
        const skip = button("Skip outline", { class: "tr-skip" });
        main.tabIndex = -1;
        skip.addEventListener("click", () => main.focus());
        nav.before(skip);
      }
      document.body.classList.add("tr-has-nav");
    }
  }

  /** @param {string | undefined} unit */
  function createBottomBarControls(unit) {
    const previous = button("\u2191 Previous", {
      "aria-label": `Previous ${unit}`,
    });
    const next = button("\u2193 Next", {
      "aria-label": `Next ${unit}`,
    });
    const nextWaiting = button("Next undecided");
    const position = el("span", { class: "tr-position", role: "status" });
    const triageCounts = el("span", { class: "tr-triage-counts" });
    const status = el("span", { class: "tr-status", role: "status" });
    const unsaved = el("span", { class: "tr-unsaved", role: "status" });
    const copyPrompt = button("Copy prompt", { class: "tr-btn tr-primary" });
    const clearTriage = button("Clear triage");
    return {
      previous,
      next,
      nextWaiting,
      position,
      triageCounts,
      status,
      unsaved,
      copyPrompt,
      clearTriage,
    };
  }

  /** @param {PageContext} page */
  function mountBottomBar(page) {
    const { entries, meta, triageable, bottomBar } = page;
    const {
      previous,
      next,
      nextWaiting,
      position,
      triageCounts,
      status,
      unsaved,
      copyPrompt,
      clearTriage,
    } = bottomBar;
    previous.addEventListener("click", () => step(page, -1));
    next.addEventListener("click", () => step(page, 1));
    nextWaiting.addEventListener("click", () => goWaiting(page));

    const { manual, followupSelect } = wireTriagePrompt(page);
    const { help, helpButton } = createShortcutHelp(page);

    if (entries.length > 0) {
      const moves = el("div", { class: "tr-bar-group" }, [
        previous,
        next,
        position,
      ]);
      const bar = el(
        "div",
        {
          class: "tr-triage-bar",
          role: "region",
          "aria-label": "Move between entries and triage",
        },
        [moves],
      );
      if (triageable.length > 0) {
        moves.append(nextWaiting);
        const hand = el("div", { class: "tr-bar-group" }, [triageCounts]);
        if (meta.followups.length > 1)
          hand.append(el("label", {}, ["Prompt for ", followupSelect]));
        else if (meta.followups.length === 1)
          hand.append(el("code", { text: meta.followups[0] }));
        hand.append(copyPrompt, clearTriage, status, unsaved);
        bar.append(hand);
      }
      bar.append(
        el("div", { class: "tr-bar-group tr-bar-end" }, [helpButton]),
        manual,
        help,
      );
      document.body.append(bar);
      if (meta.shape === "findings") {
        // Reserve the actual toolbar height, including wrapped controls and storage notices.
        let barHeight = 0;
        new ResizeObserver(() => {
          const previousTop = window.innerHeight - barHeight;
          const { height, top } = bar.getBoundingClientRect();
          barHeight = height;
          document.documentElement.style.setProperty(
            "--bar-space",
            `${height}px`,
          );
          // The reader may have scrolled away from the focused entry.
          const active = document.activeElement;
          if (!active || !page.main.contains(active)) return;
          const rect = active.getBoundingClientRect();
          if (rect.top >= 0 && rect.bottom <= previousTop && rect.bottom > top)
            active.scrollIntoView({ block: "nearest", behavior: "instant" });
        }).observe(bar);
      }
    }
  }

  /** @param {PageContext} page */
  function wireTriagePrompt(page) {
    const { meta, entries, bottomBar } = page;
    const { status, copyPrompt, clearTriage } = bottomBar;
    const manualArea = el("textarea", {
      readonly: "",
      "aria-label": "Triage prompt",
    });
    const manual = el("div", { class: "tr-manual" }, [manualArea]);
    manual.hidden = true;
    const followupSelect = el(
      "select",
      { "aria-label": "Follow-up command" },
      meta.followups.map((command) =>
        el("option", { value: command, text: command }),
      ),
    );
    copyPrompt.addEventListener("click", async () => {
      const prompt = buildPrompt(
        meta,
        entries,
        page.triage.state.decisions,
        followupSelect.value,
      );
      const copied = await copyText(prompt);
      status.textContent = copied
        ? "Copied."
        : "Copy failed: select the text below.";
      manual.hidden = copied;
      if (!copied) {
        manualArea.value = prompt;
        manualArea.select();
      }
    });
    clearTriage.addEventListener("click", () => {
      page.triage.clear();
      status.textContent = "";
      manual.hidden = true;
      showTriage(page);
    });
    return { manual, followupSelect };
  }

  /** @param {PageContext} page */
  function createShortcutHelp(page) {
    const { meta, settings, triageable, items, navigation, filters } = page;
    /**
     * @param {string} key
     * @param {string} meaning
     * @returns {HTMLElement}
     */
    const shortcut = (key, meaning) =>
      el("div", {}, [
        el("dt", {}, [el("kbd", { text: key })]),
        el("dd", { text: meaning }),
      ]);
    const keysToggle = el("input", { type: "checkbox", id: "tr-keys-toggle" });
    keysToggle.checked = settings.keys;
    keysToggle.addEventListener("change", () => {
      settings.keys = keysToggle.checked;
      writeStore(SETTINGS_KEY, settings);
    });
    const unit = page.references.length ? "entry" : meta.nounOne;
    const helpKeys = el("dl", { class: "tr-keys" }, [
      shortcut("j", `Next ${unit}`),
      shortcut("k", `Previous ${unit}`),
      shortcut("o", `Open or close the ${unit}`),
      shortcut("/", "Search"),
      shortcut("?", "Show or hide this help"),
    ]);
    if (triageable.length > 0) {
      helpKeys.append(
        shortcut("u", `Next undecided ${meta.nounOne}`),
        shortcut("a", `${meta.acceptLabel} the ${meta.nounOne}`),
        shortcut("d", `${meta.dismissLabel} the ${meta.nounOne}`),
      );
    }
    const help = el("div", { class: "tr-help", id: "tr-help" }, [
      helpKeys,
      el("label", { for: "tr-keys-toggle" }, [
        keysToggle,
        " Use these single-key shortcuts",
      ]),
    ]);
    help.hidden = true;
    const helpButton = button("Shortcuts", {
      "aria-controls": "tr-help",
      "aria-expanded": "false",
    });
    const toggleHelp = () => {
      help.hidden = !help.hidden;
      helpButton.setAttribute("aria-expanded", String(!help.hidden));
    };
    helpButton.addEventListener("click", toggleHelp);
    document.addEventListener("keydown", (event) => {
      if (event.key === "Escape" && !help.hidden) {
        toggleHelp();
        return;
      }
      const target = event.target;
      const typing =
        target instanceof HTMLInputElement ||
        target instanceof HTMLTextAreaElement ||
        target instanceof HTMLSelectElement;
      if (
        !settings.keys ||
        typing ||
        event.metaKey ||
        event.ctrlKey ||
        event.altKey
      )
        return;
      const item = items[navigation.current];
      if (event.key === "j") step(page, 1);
      else if (event.key === "k") step(page, -1);
      else if (event.key === "u" && triageable.length > 0) goWaiting(page);
      else if (event.key === "a" && item?.decide) item.decide("accept");
      else if (event.key === "d" && item?.decide) item.decide("dismiss");
      else if (event.key === "o" && item)
        item.setOpen(Boolean(item.body.hidden));
      else if (event.key === "/") filters.search.focus();
      else if (event.key === "?") toggleHelp();
      else return;
      event.preventDefault();
    });
    return { help, helpButton };
  }

  /**
   * @param {PageContext} page
   * @returns {number[]} Indexes into items in current DOM order.
   */
  function pageOrder({ main, items }) {
    /** @type {Map<Element, number>} */
    const byNode = new Map(items.map((item, index) => [item.node, index]));
    return [...main.querySelectorAll("[data-entry]")]
      .map((node) => byNode.get(node) ?? -1)
      .filter((index) => index >= 0);
  }

  /** @param {PageContext} page */
  function showPosition(page) {
    const { items, meta, navigation, bottomBar } = page;
    const { position, previous, next } = bottomBar;
    const order = pageOrder(page).filter((index) => !items[index].node.hidden);
    const place = order.indexOf(navigation.current);
    const count = order.length;
    const mixed = page.references.length > 0;
    const unit = noun(mixed ? {} : meta, count);
    position.textContent =
      place < 0
        ? `${count} ${unit}`
        : `${place + 1} of ${count}${mixed ? ` ${unit}` : ""}`;
    previous.disabled = order.length === 0;
    next.disabled = order.length === 0;
  }

  /**
   * @param {PageContext} page
   * @param {number} index
   */
  function setCurrent(page, index) {
    const { items, navigation } = page;
    const { current } = navigation;
    if (index === current) return;
    if (items[current]) {
      items[current].node.classList.remove("tr-current");
      items[current].navLink.removeAttribute("aria-current");
    }
    navigation.current = index;
    const item = items[index];
    if (item) {
      item.node.classList.add("tr-current");
      item.navLink.setAttribute("aria-current", "true");
      // Keep the outline in step with the text. Only the fixed sidebar scrolls
      // on its own; the narrow bar would drag the whole page with it.
      if (navigation.wideNav.matches)
        item.navLink.scrollIntoView({ block: "nearest" });
    }
    showPosition(page);
  }

  /**
   * @param {PageContext} page
   * @param {number} index
   */
  function go(page, index) {
    const { items, navigation } = page;
    const item = items[index];
    if (!item) return;
    // A link can name an entry the filters hide; show everything so the jump lands.
    if (item.node.hidden) resetFilters(page);
    if (item.section) setFolded(item.section, false);
    navigation.jumpedAt = performance.now();
    navigation.pinned = index;
    setCurrent(page, index);
    item.node.scrollIntoView({ block: "start" });
    item.node.focus({ preventScroll: true });
  }

  /**
   * @param {PageContext} page
   * @param {1 | -1} direction
   */
  function step(page, direction) {
    const { items, navigation } = page;
    const order = pageOrder(page);
    const target = stepIndex(
      order.map((index) => !items[index].node.hidden),
      order.indexOf(navigation.current),
      direction,
    );
    if (order[target] !== undefined) go(page, order[target]);
  }

  /** @param {PageContext} page */
  function goWaiting(page) {
    const { items, navigation, triage, bottomBar } = page;
    const order = pageOrder(page);
    const waiting = order.map((index) => {
      const item = items[index];
      return (
        !item.node.hidden &&
        item.data.triageable &&
        !triage.state.decisions[item.data.id]
      );
    });
    const target = nextWaitingIndex(waiting, order.indexOf(navigation.current));
    if (target === -1) {
      bottomBar.status.textContent = "No undecided entries are shown.";
      return;
    }
    go(page, order[target]);
  }

  /** @param {PageContext} page */
  function followScroll(page) {
    const { sections, items, navigation } = page;
    const TOP_EDGE = 28;
    // While the reader scrolls, the first entry still crossing the top of the
    // window is the one being read; the outline follows it.
    const reading = sections.find(
      (section) => section.node.getBoundingClientRect().bottom > TOP_EDGE,
    );
    for (const section of sections) {
      if (section === reading)
        section.navLink.setAttribute("aria-current", "true");
      else section.navLink.removeAttribute("aria-current");
    }
    // Keep the pinned entry current while it is on screen, even when the page
    // is too short to bring it to the top.
    if (navigation.pinned !== -1) {
      const chosen = items[navigation.pinned].node.getBoundingClientRect();
      const onScreen =
        chosen.bottom > TOP_EDGE && chosen.top < window.innerHeight;
      if (onScreen || performance.now() - navigation.jumpedAt < 1000) return;
      navigation.pinned = -1;
    }
    for (const index of pageOrder(page)) {
      const item = items[index];
      if (item.node.hidden || item.section?.body?.hidden) continue;
      const box = item.node.getBoundingClientRect();
      if (box.bottom <= TOP_EDGE) continue;
      if (box.top < window.innerHeight * 0.6) setCurrent(page, index);
      return;
    }
  }

  /** @param {PageContext} page */
  function wireScroll(page) {
    let scrollQueued = false;
    window.addEventListener(
      "scroll",
      () => {
        if (scrollQueued) return;
        scrollQueued = true;
        window.requestAnimationFrame(() => {
          scrollQueued = false;
          followScroll(page);
        });
      },
      { passive: true },
    );
  }

  /** @param {PageContext} page */
  function openTarget(page) {
    const { items, sections } = page;
    const id = decodeURIComponent(window.location.hash.slice(1));
    if (!id) return;
    const index = items.findIndex((candidate) => candidate.node.id === id);
    if (index !== -1) {
      items[index].setOpen(true);
      go(page, index);
      return;
    }
    const section = sections.find((candidate) => candidate.node.id === id);
    if (section) setFolded(section, false);
  }

  /** @param {PageContext} page */
  function wireLinks(page) {
    const { main, items } = page;
    window.addEventListener("hashchange", () => openTarget(page));
    // A link to an entry, from the verdict or from another entry, goes there
    // even when the address already names it.
    main.addEventListener("click", (event) => {
      const link =
        event.target instanceof Element
          ? event.target.closest('a[href^="#"]')
          : null;
      const id = decodeURIComponent(link?.getAttribute("href")?.slice(1) ?? "");
      const index = items.findIndex(
        (candidate) =>
          candidate.node.id === id || `entry-${candidate.data.id}` === id,
      );
      if (index === -1) return;
      event.preventDefault();
      event.stopPropagation();
      items[index].setOpen(true);
      go(page, index);
    });
  }

  /** @param {PageContext} page */
  function sortEntries(page) {
    const { items, view } = page;
    /** @type {Map<Node, EntryItem[]>} */
    const groups = new Map();
    for (const item of items) {
      const parent = item.node.parentNode;
      if (!parent) continue;
      const group = groups.get(parent) ?? [];
      group.push(item);
      groups.set(parent, group);
    }
    for (const [parent, group] of groups) {
      const sorted = [...group].sort((a, b) =>
        compareEntries(a.data, b.data, view.sort),
      );
      // Keep each group where its first entry sits, so headings and prose stay put.
      const anchor = el("span");
      parent.insertBefore(anchor, group[0].node);
      for (const item of sorted) parent.insertBefore(item.node, anchor);
      anchor.remove();
    }
    // The outline lists entries in the order the page now has them.
    for (const index of pageOrder(page)) {
      const link = items[index].navLink.parentElement;
      if (link) items[index].section?.navList.append(link);
    }
    showPosition(page);
  }

  /** @param {PageContext} page */
  function update(page) {
    const {
      items,
      view,
      navigation,
      meta,
      triageable,
      triageWords,
      sections,
      filters,
      bottomBar,
    } = page;
    const { decisions } = page.triage.state;
    const { resultText, clearFilters, result, moreButton, chips } = filters;
    const { triageCounts, unsaved, copyPrompt, clearTriage, nextWaiting } =
      bottomBar;
    const active = document.activeElement;
    const visibleEntries = [];
    let hiddenFocus = -1;
    for (const item of items) {
      const visible = matches(
        item.data,
        view.filters,
        view.query,
        decisions[item.data.id],
      );
      if (
        !visible &&
        meta.shape === "findings" &&
        (item.node.contains(active) || item.navLink === active)
      )
        hiddenFocus = item.data.order;
      item.node.hidden = !visible;
      const row = item.navLink.parentElement;
      if (row) row.hidden = !visible;
      if (visible) visibleEntries.push(item.data);
    }
    // When a filter hides the entry being read, the shortcuts move to the
    // entry that took its place, never act on one the reader cannot see.
    if (hiddenFocus !== -1 || items[navigation.current]?.node.hidden) {
      const order = pageOrder(page);
      const place = nearestShownIndex(
        order.map((index) => !items[index].node.hidden),
        order.indexOf(hiddenFocus !== -1 ? hiddenFocus : navigation.current),
      );
      const next = place === -1 ? -1 : order[place];
      navigation.pinned = next;
      setCurrent(page, next);
    }
    const filtered =
      view.query.trim() !== "" ||
      Object.values(view.filters).some((values) => values.length > 0);
    resultText.textContent = filtered
      ? `Showing ${entryTotals(page, visibleEntries)}`
      : "";
    clearFilters.hidden = !filtered;
    result.hidden = !filtered;
    const tucked = Object.entries(view.filters)
      .filter(([facet]) => facet !== meta.facets[0])
      .reduce((sum, [, values]) => sum + values.length, 0);
    moreButton.textContent =
      tucked > 0 ? `Filters and options (${tucked} on)` : "Filters and options";

    const accepted = triageable.filter(
      (entry) => decisions[entry.id]?.decision === "accept",
    ).length;
    const dismissed = triageable.filter(
      (entry) => decisions[entry.id]?.decision === "dismiss",
    ).length;
    const undecided = triageable.length - accepted - dismissed;
    /** @type {Record<string, number>} */
    const triageTotals = { accepted, dismissed, undecided };
    for (const { facet, value, chip, count } of chips) {
      chip.setAttribute(
        "aria-pressed",
        String((view.filters[facet] ?? []).includes(value)),
      );
      if (facet !== TRIAGE_FACET) continue;
      count.textContent = String(triageTotals[value]);
      chip.dataset.empty = String(triageTotals[value] === 0);
    }
    triageCounts.textContent = `${accepted} ${triageWords.accepted} \u00b7 ${dismissed} ${triageWords.dismissed} \u00b7 ${undecided} undecided`;
    copyPrompt.disabled = accepted + dismissed === 0;
    clearTriage.disabled = accepted + dismissed === 0;
    nextWaiting.disabled = undecided === 0;
    const notice = page.triage.saved ? "" : UNSAVED_NOTICE;
    // Writing the same text again would make a screen reader repeat it.
    if (unsaved.textContent !== notice) unsaved.textContent = notice;

    for (const section of sections) {
      const inside = items.filter((item) => item.section === section);
      const visible = inside.filter((item) => !item.node.hidden).length;
      section.count.textContent =
        inside.length === 0
          ? ""
          : filtered
            ? `${visible} of ${inside.length}`
            : String(inside.length);
      section.navCount.textContent = inside.length === 0 ? "" : String(visible);
      section.empty.hidden = inside.length === 0 || visible > 0;
      // A filter that finds something in a folded section opens it.
      if (filtered && visible > 0) setFolded(section, false);
    }
    showPosition(page);
    if (hiddenFocus !== -1) {
      if (navigation.current >= 0) go(page, navigation.current);
      else filters.search.focus();
    }
  }

  function boot() {
    const main = document.querySelector("main[data-report]");
    if (!(main instanceof HTMLElement) || main.dataset.trackbedReady) return;
    main.dataset.trackbedReady = "true";

    const meta = readMeta(main);
    const inputs = {
      main,
      meta,
      triage: readTriage(meta),
      settings: readSettings(),
    };
    addProvenance(inputs);
    applyTheme(inputs);
    const page = createPageContext(inputs);

    wireTriageStorage(page);
    decorateCopyBlocks(page);
    decorateLocations(page);
    decorateSections(page);
    decorateEntries(page);
    decorateTables(page);
    mountFilters(page);
    mountOutline(page);
    mountBottomBar(page);
    wireScroll(page);
    wireLinks(page);
    update(page);
    openTarget(page);
    followScroll(page);
  }

  if (document.readyState === "loading")
    document.addEventListener("DOMContentLoaded", boot);
  else boot();
})();
