// @ts-check

import {
  swappableLines,
  toCodexCommand,
} from "../scripts/lib/host-commands.mjs";

const STORAGE_KEY = "trackbed-host";
/** Expressive Code joins the lines of a copy button's text with this. */
const COPY_LINE_BREAK = "\u007f";

/** @typedef {(codex: boolean) => void} Swap */

/** Browsers that block site data throw on any use of `localStorage`. */
function readHost() {
  try {
    return localStorage.getItem(STORAGE_KEY);
  } catch {
    return null;
  }
}

/** @param {string} host */
function rememberHost(host) {
  try {
    localStorage.setItem(STORAGE_KEY, host);
  } catch {
    // The choice still applies to this page.
  }
}

/**
 * The commands in one top-level block of the page, as `commandBlocks` reads
 * them from Markdown.
 * @param {Element} block
 */
function readBlock(block) {
  const isCode = block.classList.contains("expressive-code");
  const title = block.querySelector("figcaption .title")?.textContent;
  return {
    label: isCode
      ? title || (block.previousElementSibling?.textContent ?? null)
      : null,
    elements: [...block.querySelectorAll(".ec-line .code, :not(pre) > code")],
  };
}

/**
 * Changes only the slash, so highlighting and links around it stay.
 * @param {Element} element
 * @returns {Swap | null}
 */
function textSwap(element) {
  const walker = document.createTreeWalker(element, NodeFilter.SHOW_TEXT);
  while (walker.nextNode()) {
    const node = walker.currentNode;
    const slash = node.nodeValue ?? "";
    if (!slash.includes("/")) continue;
    const dollar = toCodexCommand(slash);
    return (codex) => {
      node.nodeValue = codex ? dollar : slash;
    };
  }
  return null;
}

/**
 * Finds each copied line among the shown ones in order, because the same
 * command can be swapped in one place and kept in another, and a terminal's
 * copy button leaves out comments.
 * @param {HTMLElement} button
 * @param {ReadonlySet<Element>} commands The elements whose command is swapped.
 * @returns {Swap}
 */
function copySwap(button, commands) {
  const slash = button.dataset.code ?? "";
  const shown = [
    ...(button.closest("figure")?.querySelectorAll(".ec-line .code") ?? []),
  ];
  let next = 0;
  const dollar = slash
    .split(COPY_LINE_BREAK)
    .map((line) => {
      const index = shown.findIndex(
        (element, position) =>
          position >= next && element.textContent?.trim() === line.trim(),
      );
      if (index === -1) return line;
      next = index + 1;
      return commands.has(shown[index]) ? toCodexCommand(line) : line;
    })
    .join(COPY_LINE_BREAK);
  return (codex) => {
    button.dataset.code = codex ? dollar : slash;
  };
}

/**
 * @param {Element} content
 * @param {ReadonlySet<string>} codexSkills
 * @returns {Swap[]}
 */
function findSwaps(content, codexSkills) {
  /** @type {Swap[]} */
  const swaps = [];
  for (const block of content.children) {
    const { label, elements } = readBlock(block);
    const lines = elements.map((element) => element.textContent ?? "");
    const swappable = swappableLines({ label, lines }, codexSkills);
    if (!swappable.includes(true)) continue;
    elements.forEach((element, index) => {
      const swap = swappable[index] ? textSwap(element) : null;
      if (swap) swaps.push(swap);
    });
    const commands = new Set(elements.filter((_, index) => swappable[index]));
    /** @type {NodeListOf<HTMLElement>} */
    const buttons = block.querySelectorAll("button[data-code]");
    for (const button of buttons) swaps.push(copySwap(button, commands));
  }
  return swaps;
}

/**
 * Connect the page's switch, if it has one, to the commands below it. The
 * choice is remembered for every page.
 * @param {ReadonlySet<string>} codexSkills
 */
export function startHostSwitch(codexSkills) {
  const form = document.querySelector("[data-host-switch]");
  const content = document.querySelector(".sl-markdown-content");
  if (!form || !content) return;
  const swaps = findSwaps(content, codexSkills);
  /** @type {NodeListOf<HTMLInputElement>} */
  const inputs = form.querySelectorAll("input");

  /** @param {string | null} host */
  const show = (host) => {
    const codex = host === "codex";
    for (const swap of swaps) swap(codex);
    for (const input of inputs) {
      input.checked = (input.value === "codex") === codex;
    }
  };
  form.addEventListener("change", (event) => {
    if (!(event.target instanceof HTMLInputElement)) return;
    rememberHost(event.target.value);
    show(event.target.value);
  });
  // Also runs when Back restores a page from before the choice changed.
  addEventListener("pageshow", () => show(readHost()));
  show(readHost());
}

/**
 * Pagefind drops `$` from the pages it indexes but not from what a reader
 * types, so a command copied in its Codex form would find nothing. Runs before
 * the search box's own listener.
 */
export function acceptCodexCommandsInSearch() {
  document.addEventListener(
    "input",
    ({ target }) => {
      if (!(target instanceof HTMLInputElement)) return;
      if (!target.closest("site-search")) return;
      const query = target.value.replace(/^\s*\$(?=trackbed)/, "");
      if (query !== target.value) target.value = query;
    },
    { capture: true },
  );
}
