"use strict";

(function () {
  /**
   * @typedef {{
   *   id:string, title:string, state:string, status:string, owner:string,
   *   url:string, grade:string, evidence:string, checks:string, start:string,
   *   blocks:string[], blockers:string[], frees:string[], reach:number,
   *   lane:"autonomous"|"manual"|"waiting", frees_manual:string[],
   *   owner_line:string, review_revision:string,
   *   cycle:boolean, context:Record<string, string[]>
   * }} Issue
   */
  /** @param {string} id */
  function byId(id) {
    const element = document.getElementById(id);
    if (!element) throw new Error("Missing map element " + id);
    return element;
  }

  /** @template {keyof HTMLElementTagNameMap} K
   * @param {K} tag @param {string} [content] @param {string} [style] */
  function el(tag, content = "", style = "") {
    const node = document.createElement(tag);
    node.textContent = content;
    if (style) node.className = style;
    return node;
  }

  /** @type {{issues: Issue[], team:string, time:string, gaps:string[], blocking:number,
   * cycles:string[], startable:string[], manual:string[], first:string|null}} */
  const data = JSON.parse(byId("snapshot").textContent || "");
  const { issues, first, startable } = data;
  const index = new Map(issues.map((issue) => [issue.id, issue]));
  const candidates = new Set(startable);
  const ranking = byId("ranking");
  const order = /** @type {HTMLSelectElement} */ (byId("order"));
  const view = /** @type {HTMLSelectElement} */ (byId("view"));
  const detail = byId("detail");
  const search = /** @type {HTMLInputElement} */ (byId("search"));
  const filter = /** @type {HTMLSelectElement} */ (byId("filter"));
  const lane = /** @type {HTMLSelectElement} */ (byId("lane"));
  const graph = byId("graph");
  const layers = byId("layers");
  const narrow = matchMedia("(max-width: 670px)");
  let selected = issues[0];

  /** @param {string} id */
  function issueFor(id) {
    const issue = index.get(id);
    if (!issue) throw new Error("Missing issue " + id);
    return issue;
  }

  /** @param {string} id @param {string} [label] */
  function link(id, label = id) {
    const a = el("a", label);
    a.href = "#" + id;
    return a;
  }

  byId("team").textContent = data.team;
  byId("time").textContent = data.time;
  document.title = data.team + " · Dependency map";
  for (const [label, value] of Object.entries({
    "Open issues": issues.length,
    Blockers: data.blocking,
    "Autonomous blockers": data.gaps.length ? "—" : startable.length,
    "Manual blockers": data.gaps.length ? "—" : data.manual.length,
    "In cycles": data.cycles.length,
  })) {
    const metric = el("div");
    metric.append(el("strong", String(value)), label);
    byId("metrics").append(metric);
  }
  if (data.gaps.length) {
    const box = byId("gaps");
    box.hidden = false;
    box.append(el("strong", "Partial coverage · Rankings are provisional"));
    for (const gap of data.gaps) box.append(el("div", gap));
    order.options[2].disabled = true;
    filter
      .querySelector('option[value="startable"]')
      ?.setAttribute("disabled", "");
  }
  const action = byId("action");
  if (first) {
    const issue = issueFor(first);
    action.append(
      el("strong", "Suggested autonomous blocker"),
      link(first, first + " · " + issue.title),
      el("b", issue.owner),
      issue.owner === "Unassigned" ? "" : "Confirm ownership first",
      el(
        "span",
        "Last blocker for " +
          issue.frees.length +
          " agent-ready " +
          (issue.frees.length === 1 ? "issue" : "issues") +
          " · " +
          issue.frees_manual.length +
          " manual",
      ),
    );
  } else {
    action.textContent = data.blocking
      ? "No verified autonomous blocker to start."
      : "No active blocking links found between the mapped issues.";
  }
  if (data.manual.length) {
    const manual = byId("manual");
    const issue = issueFor(data.manual[0]);
    manual.hidden = false;
    manual.append(
      el("strong", "Top blocker ready for manual preparation"),
      link(issue.id, issue.id + " · " + issue.title),
      el("span", "Owner review required · inspect the pause"),
    );
  }

  /** @param {Issue} issue */
  function preparation(issue) {
    if (issue.lane === "manual") return "Manual only";
    if (issue.lane === "autonomous") return "Autonomous";
    if (issue.state === "started") return "Already underway";
    if (issue.state === "triage") return "In triage";
    if (issue.start === "unknown") return "Prerequisites unknown";
    return issue.start === "awaiting-prerequisite" ? "Waiting" : "No new start";
  }

  /** @param {Issue} issue */
  function grade(issue) {
    return el(
      "span",
      issue.grade === "needs-refinement" ? "needs refinement" : issue.grade,
      "grade " + issue.grade,
    );
  }

  /** @param {Issue} issue */
  function score(issue) {
    if (order.value === "direct") return issue.blocks.length;
    if (order.value === "frees") return issue.frees.length;
    return issue.reach;
  }

  function rank() {
    byId("measure").textContent =
      order.value === "direct"
        ? "Open team issues blocked directly."
        : order.value === "frees"
          ? "Autonomous issues with only this blocker left. Manual work is counted separately."
          : "Distinct downstream issues, including direct links.";
    // Stable sorting keeps the builder's impact order for ties, even when filtering.
    const ranked = [...issues].sort((a, b) => score(b) - score(a));
    const max = Math.max(1, score(ranked[0]));
    const query = search.value.trim().toLowerCase();
    const list = document.createDocumentFragment();
    for (const issue of ranked) {
      const { id, title, owner, blocks, cycle } = issue;
      if (lane.value !== "all" && issue.lane !== lane.value) continue;
      if (!(id + " " + title + " " + owner).toLowerCase().includes(query))
        continue;
      const matches = [
        "all",
        issue.grade,
        blocks.length && "blockers",
        cycle && "cycle",
        candidates.has(id) && "startable",
      ];
      if (!matches.includes(filter.value)) continue;
      const row = link(id, "");
      row.setAttribute("aria-current", String(id === selected.id));
      const label = el("div", "", "meta");
      label.append(el("b", id), el("small", preparation(issue), issue.lane));
      if (issue.lane === "waiting")
        label.append(
          el(
            "small",
            issue.owner_line ? "Owner review" : issue.grade,
            issue.grade,
          ),
        );
      row.append(label, el("strong", String(score(issue))), el("span", title));
      const bar = el("div", "", "bar");
      bar.style.width = (100 * score(issue)) / max + "%";
      row.append(bar);
      list.append(row);
    }
    ranking.replaceChildren(
      list.childNodes.length ? list : el("p", "No matching issues."),
    );
    byId("outside").hidden = Boolean(
      ranking.querySelector('[aria-current="true"]'),
    );
  }

  /** @param {Issue} issue @param {string} label @param {string[]} keys */
  function contextLinks(issue, label, keys) {
    if (!keys.length) return;
    const row = el("div");
    row.append(el("b", label));
    for (const key of keys) {
      const target = index.get(key);
      if (target && target !== issue) {
        const anchor = link(key);
        anchor.title = target.title;
        row.append(anchor);
      } else row.append(el("span", key));
    }
    byId("context").append(row);
  }

  function describe() {
    const i = selected;
    const title = el("h2", i.title);
    title.id = "title";
    title.tabIndex = -1;
    const meta = el("div", "", "meta");
    meta.append(
      el("b", i.id),
      el("span", i.status),
      el("span", "Assignee · " + i.owner),
    );
    if (i.url) {
      const linear = el("a", "Open in Linear ↗");
      linear.href = i.url;
      linear.target = "_blank";
      linear.rel = "noopener noreferrer";
      meta.append(linear);
    }
    const facts = el("div", "", "facts");
    facts.append(grade(i), el("strong", preparation(i), i.lane));
    if (
      i.start === "ready-to-start" &&
      ["triage", "started"].includes(i.state)
    ) {
      facts.append(el("span", "prerequisites met"));
    } else if (i.start !== "n/a") {
      facts.append(el("span", i.start.replaceAll("-", " ")));
    }
    if (i.cycle) facts.append(el("strong", "Dependency cycle", "cycle"));
    facts.append(
      el("b", i.blocks.length + " direct"),
      el("b", i.reach + " downstream"),
      el(
        "b",
        data.gaps.length
          ? "Ready after unknown"
          : i.frees.length +
              " autonomous after · " +
              i.frees_manual.length +
              " manual after",
      ),
    );
    const evidence = el("details");
    evidence.append(el("summary", "Readiness evidence"), el("p", i.evidence));
    detail.replaceChildren(meta, title, facts);
    if (i.owner_line) {
      const review = el("div", "", "review");
      review.append(
        el("strong", i.owner_line),
        el(
          "p",
          "Revision · " +
            i.review_revision +
            " · Recheck current evidence before handoff.",
        ),
      );
      detail.append(review);
    }
    detail.append(evidence);
    byId("context").replaceChildren();
    contextLinks(
      i,
      "Blocked by",
      i.blockers.filter((id) => index.has(id)),
    );
    contextLinks(i, "Blocks", i.blocks);
    contextLinks(i, "Autonomous after", i.frees);
    contextLinks(i, "Manual after", i.frees_manual);
    for (const [label, keys] of Object.entries(i.context))
      contextLinks(i, label, keys);
  }

  // Draw only links between adjacent columns. Every direct link is also available as text.
  function draw() {
    const bounds = graph.getBoundingClientRect();
    const lines = byId("lines");
    lines.replaceChildren();
    const columns = Array.from(layers.children);
    for (let n = 1; n < columns.length; n++) {
      for (const node of columns[n - 1].children) {
        const issue = issueFor(node.getAttribute("data-key") || "");
        const from = node.getBoundingClientRect();
        for (const target of columns[n].children) {
          const id = target.getAttribute("data-key") || "";
          const context = view.value === "context";
          if (!context && !issue.blocks.includes(id)) continue;
          const to = target.getBoundingClientRect();
          const x = from.right - bounds.left;
          const y = from.top + from.height / 2 - bounds.top;
          const u = to.left - bounds.left;
          const v = to.top + to.height / 2 - bounds.top;
          const mid = (x + u) / 2;
          const path = document.createElementNS(
            "http://www.w3.org/2000/svg",
            "path",
          );
          path.setAttribute(
            "d",
            `M${x} ${y} C${mid} ${y} ${mid} ${v} ${u} ${v}`,
          );
          if (context) {
            path.setAttribute("class", "context");
          } else {
            const ready = issue.frees.includes(id);
            path.setAttribute(
              "marker-end",
              ready ? "url(#ready)" : "url(#tip)",
            );
            path.setAttribute("class", ready ? "ready" : "ordinary");
          }
          lines.append(path);
        }
      }
    }
  }

  /** @param {Issue} i */
  function otherLinks(i) {
    return [...new Set(Object.values(i.context).flat())].filter(
      (id) => index.has(id) && id !== i.id,
    );
  }

  /** @param {Issue} i */
  function dependencies(i) {
    const before = i.blockers.filter((id) => id !== i.id && index.has(id));
    // Limit the drawing, never the counts or the complete list of links below it.
    const direct = [...i.blocks]
      .sort((a, b) => issueFor(b).reach - issueFor(a).reach)
      .slice(0, 6);
    const next = new Set(direct.flatMap((id) => issueFor(id).blocks));
    for (const id of [i.id, ...i.blocks]) next.delete(id);
    const columns = before.length
      ? [before.slice(0, 6), [i.id], direct]
      : [[i.id], direct, [...next].slice(0, 6)];
    if (narrow.matches && direct.length) {
      if (before.length) columns.shift();
      else columns.pop();
    }
    return columns;
  }

  function diagram() {
    layers.replaceChildren();
    const i = selected;
    const context = view.value === "context";
    const others = otherLinks(i);
    view.hidden = !others.length;
    byId("key").textContent = context
      ? "Dashed links show relationships outside the blocker counts."
      : "Arrows point to work waiting on a blocker";
    byId("last").hidden = context || Boolean(data.gaps.length);
    const columns = context ? [[i.id], others.slice(0, 6)] : dependencies(i);
    for (const keys of columns) {
      if (!keys.length) continue;
      const col = el("div", "", "layer");
      for (const key of keys) {
        const item = issueFor(key);
        const card = link(key, "");
        card.dataset.key = key;
        card.className = item === i ? "node selected" : "node";
        const top = el("div", "", "meta");
        top.append(el("b", key));
        if (item.cycle) top.append(el("strong", "Cycle", "cycle"));
        if (context && item !== i) {
          const labels = Object.keys(i.context).filter((name) =>
            i.context[name].includes(key),
          );
          top.append(el("span", labels.join(" · "), "relation"));
        }
        card.append(
          top,
          el("span", item.title),
          grade(item),
          el("small", preparation(item), item.lane),
        );
        col.append(card);
      }
      layers.append(col);
    }
    byId("hint").textContent =
      layers.children.length === 1
        ? "No links to other open team issues."
        : "Up to six issues per column. All direct links are listed below.";
    draw();
  }

  function focusIssue() {
    selected = index.get(location.hash.slice(1)) || issues[0];
    const connected =
      selected.blocks.length ||
      selected.blockers.some((id) => id !== selected.id && index.has(id));
    view.value =
      !connected && otherLinks(selected).length ? "context" : "blocking";
    rank();
    describe();
    diagram();
    if (location.hash) {
      byId("title").focus({ preventScroll: true });
      detail.scrollIntoView({ block: "nearest" });
    }
  }
  search.addEventListener("input", rank);
  view.addEventListener("change", diagram);
  order.addEventListener("change", rank);
  filter.addEventListener("change", rank);
  lane.addEventListener("change", rank);
  window.addEventListener("hashchange", focusIssue);
  narrow.addEventListener("change", diagram);
  new ResizeObserver(draw).observe(layers);
  focusIssue();
})();
