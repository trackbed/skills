"use strict";

// The interview round runtime is a browser script. The rules for what a person
// entered (when a question counts as answered, what the answers hold, what may
// come back out of this browser's storage) are exported when it loads under
// Node, so they are tested here without a DOM. The payloads are the ones
// tests/python/test_interview_ui.py runs through the helper's own check.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const vm = require("node:vm");

const RUNTIME = path.join(
  __dirname,
  "../../skills/discovery:interview/assets/interview-ui.js",
);
const runtime = /** @type {any} */ (require(RUNTIME));
const fixture = JSON.parse(
  fs.readFileSync(
    path.join(__dirname, "../fixtures/interview-ui-answers-cases.json"),
    "utf8",
  ),
);
const catalog = fixture.catalog;

/**
 * @param {string} id
 * @returns {Record<string, any>}
 */
function question(id) {
  return catalog.questions.find(
    (/** @type {{ id: string }} */ entry) => entry.id === id,
  );
}

/**
 * @param {string} id @param {Record<string, unknown>} [changes]
 * @returns {Record<string, any>}
 */
function draft(id, changes) {
  return { ...runtime.emptyDraft(question(id)), ...changes };
}

for (const entry of fixture.cases) {
  test(`answers payload: ${entry.name}`, () => {
    const drafts = runtime.restoreDrafts(catalog, entry.drafts);
    assert.deepEqual(
      runtime.buildPayload(catalog, drafts, {
        ...entry.meta,
        now: fixture.now,
      }),
      entry.payload,
    );
    const statuses = entry.payload.answers.map(
      (/** @type {{ status: string }} */ answer) => answer.status,
    );
    assert.deepEqual(runtime.tally(catalog, drafts), {
      answered: statuses.filter((/** @type {string} */ s) => s === "answered")
        .length,
      unsure: statuses.filter((/** @type {string} */ s) => s === "unsure")
        .length,
      open: statuses.filter((/** @type {string} */ s) => s === "open").length,
    });
  });
}

test("the payload names its round, so answers cannot be given to another one", () => {
  const payload = runtime.buildPayload(catalog, {}, fixture.cases[1].meta);
  assert.equal(payload.format, runtime.FORMAT);
  assert.equal(payload.schemaVersion, runtime.SCHEMA_VERSION);
  assert.equal(payload.session, catalog.session);
  assert.equal(payload.round, catalog.round);
  assert.equal(payload.fingerprint, catalog.fingerprint);
  assert.equal(payload.answers.length, catalog.questions.length);
});

test("nothing counts as answered until the person has entered it", () => {
  for (const entry of catalog.questions) {
    const empty = runtime.emptyDraft(entry);
    assert.equal(runtime.valueOf(entry, empty), null, entry.kind);
    assert.equal(runtime.statusOf(entry, empty), "open", entry.kind);
  }
  // An order is the person's only once they move a row or say it is right.
  const rank = question("edge-order");
  assert.deepEqual(runtime.emptyDraft(rank).order, rank.items);
  assert.equal(runtime.statusOf(rank, draft("edge-order")), "open");
  assert.equal(
    runtime.statusOf(rank, draft("edge-order", { confirmed: true })),
    "answered",
  );
});

test("an open question says what it still needs", () => {
  /** @type {[string, Record<string, unknown>, string][]} */
  const cases = [
    ["code-step", {}, "Not answered"],
    ["code-step", { otherOn: true, other: " " }, "Say what would fit"],
    ["friction", {}, "Not answered"],
    ["edge-order", {}, "Confirm the order"],
    ["scope", {}, "Not answered"],
    ["scope", { cells: { sms: "never" } }, "3 of 4 rows left"],
    ["effort", {}, "100 points left to place"],
    [
      "effort",
      { amounts: { flow: 40, recovery: 30, abuse: 0, settings: 0 } },
      "30 points left to place",
    ],
    [
      "effort",
      { amounts: { flow: 60, recovery: 60, abuse: 0, settings: 0 } },
      "20 points too many",
    ],
    ["session-column", {}, "Not answered"],
    ["session-column", { verdict: "correct" }, "Say what is right"],
    ["worry", {}, "Not answered"],
  ];
  for (const [id, changes, expected] of cases)
    assert.equal(
      runtime.missing(question(id), draft(id, changes)),
      expected,
      `${id} ${JSON.stringify(changes)}`,
    );
});

test("a choice that takes one answer never sends two", () => {
  const single = question("code-step");
  assert.deepEqual(
    runtime.valueOf(
      single,
      draft("code-step", { selected: ["second-screen", "inline"] }),
    ),
    { selected: ["inline"], other: "" },
  );
  const several = { ...single, multiple: true };
  assert.deepEqual(
    runtime.valueOf(
      several,
      draft("code-step", {
        selected: ["second-screen", "inline"],
        otherOn: true,
        other: " both, behind a flag ",
      }),
    ),
    { selected: ["inline", "second-screen"], other: "both, behind a flag" },
  );
  // Text left in the field does not count once "Something else" is unticked,
  // or when the question does not offer it.
  assert.deepEqual(
    runtime.valueOf(
      single,
      draft("code-step", { selected: ["inline"], other: "left over" }),
    ),
    { selected: ["inline"], other: "" },
  );
  assert.equal(
    runtime.valueOf(
      { ...single, other: false },
      draft("code-step", { otherOn: true, other: "not offered" }),
    ),
    null,
  );
});

test("a confirmation needs the correction only when it is not right", () => {
  const confirm = question("session-column");
  assert.deepEqual(
    runtime.valueOf(
      confirm,
      draft("session-column", { verdict: "confirm", correction: "ignored" }),
    ),
    { verdict: "confirm", correction: "" },
  );
  assert.equal(
    runtime.valueOf(confirm, draft("session-column", { verdict: "correct" })),
    null,
  );
});

test("moving a row keeps every item and stops at the ends", () => {
  const order = ["a", "b", "c"];
  assert.deepEqual(runtime.moveItem(order, "c", -1), ["a", "c", "b"]);
  assert.deepEqual(runtime.moveItem(order, "a", 1), ["b", "a", "c"]);
  assert.deepEqual(runtime.moveItem(order, "a", -1), order);
  assert.deepEqual(runtime.moveItem(order, "c", 1), order);
  assert.deepEqual(runtime.moveItem(order, "missing", 1), order);
  assert.notEqual(runtime.moveItem(order, "a", -1), order);
});

test("an amount is a multiple of the step and never takes more than is left", () => {
  const allocate = question("effort");
  const current = draft("effort", {
    amounts: { flow: 40, recovery: 30, abuse: 0, settings: 0 },
  });
  assert.equal(runtime.fitAmount(allocate, current, "abuse", 20), 20);
  assert.equal(runtime.fitAmount(allocate, current, "abuse", 22), 20);
  assert.equal(runtime.fitAmount(allocate, current, "abuse", 23), 25);
  assert.equal(runtime.fitAmount(allocate, current, "abuse", 80), 30);
  assert.equal(runtime.fitAmount(allocate, current, "flow", 100), 70);
  assert.equal(runtime.fitAmount(allocate, current, "flow", -5), 0);
  assert.equal(runtime.fitAmount(allocate, current, "flow", Number.NaN), 0);
});

test("restoring a draft keeps valid choices and cells but rejects a mixed allocation", () => {
  const drafts = runtime.restoreDrafts(catalog, {
    "code-step": { selected: [null, "inline", "second-screen", "gone"] },
    scope: { cells: { sms: "now", "backup-codes": ["later"], unknown: "now" } },
    effort: { amounts: { flow: 40, recovery: "30" } },
    friction: { stop: "3" },
  });
  assert.deepEqual(drafts["code-step"].selected, ["inline"]);
  assert.deepEqual(drafts.scope.cells, { sms: "now" });
  assert.deepEqual(drafts.effort.amounts, draft("effort").amounts);
  assert.equal(drafts.friction.stop, 0);
});

test("a partial table keeps its note in the copy and its rows in the draft", () => {
  const scope = draft("scope", {
    cells: { sms: "never" },
    note: "Leave SMS out.",
  });
  const payload = runtime.buildPayload(
    { ...catalog, questions: [question("scope")] },
    { scope },
    fixture.cases[0].meta,
  );
  assert.deepEqual(payload.answers[0], {
    id: "scope",
    status: "open",
    value: null,
    note: "Leave SMS out.",
  });
  assert.deepEqual(scope.cells, { sms: "never" });
});

test("what comes back out of storage is trusted for nothing", () => {
  for (const stored of [null, "drafts", 7, [], { "code-step": "inline" }]) {
    const drafts = runtime.restoreDrafts(catalog, stored);
    assert.deepEqual(Object.keys(drafts), catalog.questions.map(idOf));
    assert.deepEqual(runtime.tally(catalog, drafts), {
      answered: 0,
      unsure: 0,
      open: catalog.questions.length,
    });
  }
  const drafts = runtime.restoreDrafts(catalog, {
    "edge-order": { order: ["late-email", "gone"], confirmed: true },
    effort: { amounts: { flow: 70, recovery: 70 } },
    friction: { stop: 2.5, unsure: "yes", note: 12 },
    worry: { text: "x".repeat(6000) },
  });
  // An order that no longer fits takes its confirmation with it.
  assert.equal(drafts["edge-order"].confirmed, false);
  assert.deepEqual(drafts["edge-order"].order, question("edge-order").items);
  // All of an allocation or none of it.
  assert.deepEqual(drafts.effort.amounts, {
    flow: 0,
    recovery: 0,
    abuse: 0,
    settings: 0,
  });
  assert.deepEqual(
    [drafts.friction.stop, drafts.friction.unsure, drafts.friction.note],
    [0, false, ""],
  );
  assert.equal(drafts.worry.text.length, 5000);
});

/**
 * @param {{ id: string }} entry
 */
function idOf(entry) {
  return entry.id;
}

// Boot the real listeners with just an allocation question and the send panel.
function roundPage(
  mode = "live",
  expiresAt = Date.now() + 60000,
  local = new Map(),
) {
  class Control {
    value = "";
    checked = false;
    disabled = false;
    inert = false;
    hidden = false;
    textContent = "";
    /** @type {Record<string, string>} */
    dataset = {};
    /** @type {Record<string, (event: unknown) => void>} */
    listeners = {};
    /** @param {string} name @param {(event: unknown) => void} listener */
    addEventListener(name, listener) {
      this.listeners[name] = listener;
    }
    /** @param {string} selector @returns {Control} */
    querySelector(selector) {
      return field(selector);
    }
    /** @param {string} selector @returns {Control[]} */
    querySelectorAll(selector) {
      return [
        "[data-question]",
        "[data-view]",
        "[data-copy]",
        "[data-count]",
        "[data-unsure]",
      ].includes(selector)
        ? [field(selector)]
        : [];
    }
    /** @param {Control} control */
    contains(control) {
      return control === field("[data-count]");
    }
    /** @param {string} selector @returns {Control | null} */
    closest(selector) {
      if (selector === "[data-question]" && this === field("[data-unsure]"))
        return field(selector);
      if (!this.dataset.step) return null;
      return selector === "[data-move], [data-step]" ? this : field(selector);
    }
    focus() {}
  }
  /** @type {Record<string, Control>} */
  const controls = {};
  /** @param {string} selector */
  function field(selector) {
    return (controls[selector] ??= new Control());
  }
  field("#trackbed-interview-round").textContent = JSON.stringify({
    ...catalog,
    questions: [question("effort")],
  });
  field("#trackbed-interview-config").textContent = JSON.stringify({
    mode,
    expiresAt,
  });
  const section = field("[data-question]");
  section.dataset.question = "effort";
  field("[data-item]").dataset.item = "flow";
  field("[data-step]").dataset.step = "1";
  field("[data-view]").dataset.view = "ask";
  const session = new Map();
  /** @param {Map<string, string>} entries */
  function store(entries) {
    return {
      getItem: entries.get.bind(entries),
      setItem: entries.set.bind(entries),
      removeItem: entries.delete.bind(entries),
    };
  }
  /** @type {string[]} */
  const copies = [];
  /** @type {string[]} */
  const requests = [];
  /** @type {(response: unknown) => void} */
  let respond = () => assert.fail("no request");
  vm.runInNewContext(fs.readFileSync(RUNTIME, "utf8"), {
    document: Object.assign(new Control(), {
      documentElement: { classList: { replace() {} } },
    }),
    window: { scrollTo() {}, setTimeout() {} },
    Element: Control,
    HTMLElement: Control,
    HTMLFormElement: Control,
    HTMLInputElement: Control,
    HTMLTextAreaElement: Control,
    HTMLButtonElement: Control,
    HTMLDialogElement: Control,
    sessionStorage: store(session),
    localStorage: store(local),
    navigator: { clipboard: { writeText: copies.push.bind(copies) } },
    /** @param {string} url @param {{body: string}} options */
    fetch(url, options) {
      assert.equal(url, "/answers");
      requests.push(options.body);
      return new Promise((resolve) => {
        respond = resolve;
      });
    },
  });
  const form = field("[data-form]").listeners;
  const note = field("[data-round-note]");
  return {
    section,
    note,
    wrap: field("[data-wrap-up]"),
    send: field("[data-send]"),
    field,
    storage: mode === "live" ? session : local,
    copies,
    requests,
    form,
    submit: () => form.submit({ preventDefault() {} }),
    /** @param {unknown} response */
    async finish(response) {
      respond(response);
      await new Promise((resolve) => setImmediate(resolve));
    },
  };
}

test("reopening an offline page restores its draft without sharing it with live tabs", () => {
  const local = new Map();
  const original = roundPage("offline", undefined, local);
  original.note.value = "Keep the first allocation";
  original.form.input({ target: original.note });
  original.form.click({ target: original.field("[data-step]") });

  const live = roundPage("live", undefined, local);
  assert.equal(live.note.value, "");
  live.note.value = "Live tab only";
  live.form.input({ target: live.note });
  assert.equal(roundPage("live", undefined, local).note.value, "");

  const reopened = roundPage("offline", undefined, local);
  assert.equal(reopened.note.value, original.note.value);
  assert.equal(
    reopened.field("[data-left]").textContent,
    "95 of 100 points left to place",
  );
});

test("a delayed success freezes the submitted answers and clears only that draft", async () => {
  for (const replace of [false, true]) {
    const page = roundPage();
    page.note.value = "first";
    page.form.input({ target: page.note });
    const [[key, original]] = page.storage;
    page.submit();
    page.submit();
    assert.equal(page.requests.length, 1);
    assert.equal(JSON.parse(page.requests[0]).note, "first");
    assert.ok(
      page.section.inert &&
        page.note.disabled &&
        page.wrap.disabled &&
        page.send.disabled,
    );
    page.note.value = "late input";
    page.form.input({ target: page.note });
    page.form.input({ target: page.wrap });
    page.form.click({ target: page.field("[data-step]") });
    assert.equal(page.storage.get(key), original);
    if (replace) page.storage.set(key, "another draft");
    await page.finish({ ok: true });
    assert.equal(page.storage.get(key), replace ? "another draft" : undefined);
    assert.equal(page.field("[data-view]").hidden, true);
    page.submit();
    assert.equal(page.requests.length, 1);
  }
});

test("the send panel distinguishes deferred answers and explains how to keep details", () => {
  const page = roundPage("offline");
  const count = page.field("[data-count]");
  page.form.click({ target: page.field("[data-step]") });
  assert.match(count.textContent, /1 open/);
  assert.match(count.textContent, /note before sending or copying/);
  const unsure = page.field("[data-unsure]");
  unsure.checked = true;
  page.form.input({ target: unsure });
  assert.match(count.textContent, /0 answered · 1 not sure · 0 open/);
  page.submit();
  assert.equal(JSON.parse(page.copies[0]).answers[0].status, "unsure");
});

test("rejection allows retry, expiry and unknown delivery leave an editable copy, offline only copies", async () => {
  for (const outcome of ["rejected", "expired", "unknown", "offline"]) {
    const offline = outcome === "offline";
    const page = roundPage(
      offline ? "offline" : "live",
      outcome === "expired" ? 0 : undefined,
    );
    page.submit();
    if (outcome === "rejected")
      await page.finish({ ok: false, json: () => ({ problems: ["retry"] }) });
    if (outcome === "unknown") await page.finish(null);
    assert.equal(
      page.requests.length,
      offline || outcome === "expired" ? 0 : 1,
    );
    assert.equal(
      page.send.disabled,
      outcome === "expired" || outcome === "unknown",
    );
    if (outcome === "expired" || outcome === "unknown") {
      const help = page.field("[data-send-help]").textContent;
      assert.match(help, /Keep this tab open.*Copy answers.*paste into chat/);
      assert.equal(page.field("[data-notice-text]").textContent, help);
    }
    assert.ok(
      !page.section.inert && !page.note.disabled && !page.wrap.disabled,
    );
    page.note.value = "revised";
    page.form.input({ target: page.note });
    assert.equal(JSON.parse([...page.storage.values()][0]).note, "revised");
    if (offline) page.submit();
    else page.field("[data-copy]").listeners.click({});
    assert.equal(JSON.parse(page.copies.at(-1) ?? "").note, "revised");
    if (outcome === "rejected") {
      page.form.click({ target: page.field("[data-step]") });
      assert.equal(
        JSON.parse([...page.storage.values()][0]).drafts.effort.amounts.flow,
        5,
      );
      page.submit();
      assert.equal(JSON.parse(page.requests[1]).note, "revised");
      await page.finish({ ok: true });
      assert.equal(page.storage.size, 0);
    }
  }
});
