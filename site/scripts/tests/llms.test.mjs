import assert from "node:assert/strict";
import { test } from "node:test";
import { renderLlmsTxt } from "../lib/llms.mjs";

/** @param {string} slug @param {string} title @param {string} body @param {string} [description] */
const page = (slug, title, body, description) => ({
  slug,
  frontmatter: { title, description, editUrl: "" },
  body,
});

const pages = [
  page("index", "trackbed", "", "Workflows for agents"),
  page(
    "guides/review",
    "Review",
    ":::note\nBeta.\n:::\n\n## Start\n\nRun [`qa`](/skills/qa/)\nfirst. Then review.",
  ),
  page("skills", "Skills", "| A |\n| --- |"),
  page("skills/qa", "trackbed:qa", "Body.", "Test a running app."),
];
const sidebar = [
  { label: "Guides", items: [{ slug: "guides/review" }] },
  {
    label: "Skills",
    items: [
      { slug: "skills" },
      { label: "QA", items: [{ slug: "skills/qa" }] },
    ],
  },
];

test("lists every page with an absolute URL, grouped as in the sidebar", () => {
  const text = renderLlmsTxt({ pages, sidebar }, "https://docs.example");

  assert.match(text, /^# trackbed\n\n> /);
  assert.equal(
    text.slice(text.indexOf("- [")),
    [
      "- [trackbed](https://docs.example/): Workflows for agents",
      "",
      "## Guides",
      "",
      "- [Review](https://docs.example/guides/review/): Run qa first. Then review.",
      "",
      "## Skills",
      "",
      "- [Skills](https://docs.example/skills/)",
      "- [trackbed:qa](https://docs.example/skills/qa/): Test a running app.",
      "",
    ].join("\n"),
  );
});

test("fails when the sidebar names a page the site does not have", () => {
  assert.throws(
    () => renderLlmsTxt({ pages: [], sidebar }, "https://docs.example"),
    /missing page: guides\/review/,
  );
});
