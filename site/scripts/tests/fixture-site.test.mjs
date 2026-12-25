import assert from "node:assert/strict";
import { mkdirSync, mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import path from "node:path";
import { test } from "node:test";
import { buildSite } from "../lib/build-site.mjs";
import {
  AGENTS_PAGE,
  CATALOG_PATH,
  FRONTMATTER_MANIFEST_PATH,
  GUIDE_PAGES,
  GUIDES_DIR,
  HOME_TAB_TITLE,
  PLUGIN_MANIFEST_PATH,
  README_PAGES,
  README_SECTIONS_OFF_SITE,
  SKILLS_PAGE,
  USAGE_DIR,
} from "../lib/config.mjs";

/** @typedef {import("../lib/build-site.mjs").SiteContent} SiteContent */

const CREATE = "trackbed/skills/pr:create/SKILL.md";
const COMMIT = "trackbed/skills/git:commit-message/SKILL.md";
const REVIEWER = "trackbed/agents/code-reviewer.md";
const CREATE_USAGE = `${USAGE_DIR}/pr-create.md`;

const [firstPage] = README_PAGES;
const [firstGuide] = GUIDE_PAGES;

function usageText({
  title = "pr:create",
  options = [
    "| `--draft` | Open a draft. |",
    "| `--base <branch>` | Target `<branch>`. |",
  ],
  examples = ["# Open a draft", "/trackbed:pr:create --draft"],
} = {}) {
  return [
    `# ${title}`,
    "",
    `Opens a PR after \`trackbed:code-reviewer\` passes the [gates](../${firstGuide.file}#gates).`,
    "",
    "**What this changes:** Pushes your branch.",
    "",
    "## Options",
    "",
    "| Option | Effect |",
    "| --- | --- |",
    ...options,
    "",
    "## Examples",
    "",
    "```text",
    ...examples,
    "```",
    "",
    "## What you get",
    "",
    "- An open Pull Request.",
    "",
  ].join("\n");
}

const SKILL_ROWS = [
  "Who can start a skill.",
  "",
  "### Pull Requests",
  "",
  "| Skill | Invocation | Arguments | Description |",
  "| --- | --- | --- | --- |",
  "| `/trackbed:pr:create` | User, Auto | `[--draft]` | Publish a PR. |",
  "",
  "### Background Skills",
  "",
  "| Skill | Invocation | Arguments | Description |",
  "| --- | --- | --- | --- |",
  "| `trackbed:git:commit-message` | Background | — | Write commit messages. |",
].join("\n");

/** @param {(typeof README_PAGES)[number]} page */
function sectionBody({ heading, slug }) {
  if (slug === AGENTS_PAGE) return "`trackbed:code-reviewer` reviews code.";
  if (heading === firstPage.heading) {
    return `Run \`/trackbed:pr:create --draft\`. See [gates](${GUIDES_DIR}/${firstGuide.file}#gates) and [contributing](CONTRIBUTING.md).`;
  }
  return `Text for ${heading}.`;
}

function readmeText({
  intro = "A plugin for testing:",
  notices = /** @type {string[]} */ ([]),
  skillRows = SKILL_ROWS,
} = {}) {
  return [
    "# trackbed",
    "",
    intro,
    "",
    "- one thing",
    "",
    ...notices,
    ...README_PAGES.flatMap((page) => [
      `## ${page.heading}`,
      "",
      page.slug === SKILLS_PAGE ? skillRows : sectionBody(page),
      "",
    ]),
    `## ${README_SECTIONS_OFF_SITE[0]}`,
    "",
    "Stays on GitHub.",
    "",
  ].join("\n");
}

/**
 * A small repository with the shape the site reads: every README section and
 * guide that config.mjs places, two skills, and one agent. Its content is
 * fixed here, so these tests do not move when the real documentation does.
 *
 * @param {import("node:test").TestContext} t
 * @param {Record<string, string | undefined>} [overrides] Files to replace, or to leave out when undefined.
 * @param {{ disallowedTools?: string | string[] }} [agent]
 */
function fixtureRepo(
  t,
  overrides = {},
  { disallowedTools = "Write, Edit, NotebookEdit" } = {},
) {
  const root = mkdtempSync(path.join(tmpdir(), "trackbed-site-fixture-"));
  t.after(() => rmSync(root, { recursive: true, force: true }));

  const files = {
    [PLUGIN_MANIFEST_PATH]: JSON.stringify({
      name: "trackbed",
      version: "1.2.3",
      description: "Fallback tagline",
    }),
    "CONTRIBUTING.md": "# Contributing\n",
    "README.md": readmeText(),
    ...Object.fromEntries(
      GUIDE_PAGES.map(({ file }) => [
        `${GUIDES_DIR}/${file}`,
        `# Guide ${file}\n\nText.\n`,
      ]),
    ),
    [`${GUIDES_DIR}/${firstGuide.file}`]: [
      "# Review Workflows",
      "",
      "Start from the [README](../../README.md#pull-requests), then run `/trackbed:pr:create` with `trackbed:code-reviewer`.",
      "",
      "## Gates",
      "",
    ].join("\n"),
    [CATALOG_PATH]: JSON.stringify({
      skills: [
        {
          name: "trackbed:git:commit-message",
          invocation: "Background",
          path: COMMIT,
        },
        { name: "trackbed:pr:create", invocation: "User, Auto", path: CREATE },
      ],
      agents: [{ name: "trackbed:code-reviewer", path: REVIEWER }],
      hooks: [],
    }),
    [FRONTMATTER_MANIFEST_PATH]: JSON.stringify({
      components: {
        [path.posix.relative("trackbed", CREATE)]: {
          frontmatter: {
            description:
              "Publish a PR with <ISSUE-ID> and *care*. Use when delegated by trackbed:git:commit-message, not by trackbed:pr:create itself or `trackbed:git:commit-message`.",
            "trackbed-summary": "Publish a PR; `--draft` opens a draft.",
            "argument-hint": "[--draft] [--base <branch>]",
            "user-invocable": true,
          },
        },
        [path.posix.relative("trackbed", COMMIT)]: {
          frontmatter: {
            description: "Write commit messages.",
            "trackbed-summary": "Write commit messages.",
            "user-invocable": "False",
            "trackbed-platforms": ["claude-code"],
          },
        },
        [path.posix.relative("trackbed", REVIEWER)]: {
          frontmatter: {
            description: "Reviews code.",
            "trackbed-summary": "Reviews recent code.",
            model: "inherit",
            disallowedTools,
          },
        },
      },
    }),
    [CREATE]:
      "Use trackbed:git:commit-message and hand the diff to trackbed:code-reviewer first.\n",
    "trackbed/skills/pr:create/references/notes.md":
      "Mentions trackbed:unknown:skill, which is not a component.\n",
    [CREATE_USAGE]: usageText(),
    [COMMIT]: "Used by trackbed:pr:create.\n",
    [REVIEWER]: "Reviews fixture code.\n",
    ...overrides,
  };

  for (const [repoPath, content] of Object.entries(files)) {
    if (content === undefined) continue;
    const file = path.join(root, repoPath);
    mkdirSync(path.dirname(file), { recursive: true });
    writeFileSync(file, content);
  }
  return root;
}

/**
 * @param {SiteContent} site
 * @param {string} slug
 */
function pageAt(site, slug) {
  const page = site.pages.find((candidate) => candidate.slug === slug);
  assert.ok(page, `the site has no page ${slug}`);
  return page;
}

test("renders a skill page from the manifest, summary, usage guide, and mentions", (t) => {
  const site = buildSite(fixtureRepo(t));
  const page = pageAt(site, "skills/pr-create");

  assert.deepEqual(page.frontmatter, {
    title: "trackbed:pr:create",
    description: "Publish a PR; --draft opens a draft.",
    editUrl: `https://github.com/trackbed/skills/edit/main/${CREATE_USAGE}`,
  });
  assert.equal(
    page.body,
    [
      `Opens a PR after [\`trackbed:code-reviewer\`](/agents/code-reviewer/) passes the [gates](/${firstGuide.slug}/#gates).`,
      "",
      "**What this changes:** Pushes your branch.",
      "",
      '```slash title="Claude Code"',
      "/trackbed:pr:create --draft",
      "```",
      "",
      '```slash title="Codex"',
      "$trackbed:pr:create --draft",
      "```",
      "",
      "- **Invocation:** [User, Auto](/skills/)",
      "- **Category:** [Pull Requests](/skills/#pull-requests)",
      `- **Source:** [\`${CREATE}\`](https://github.com/trackbed/skills/blob/main/${CREATE})`,
      "",
      "## Options",
      "",
      "| Option | Effect |",
      "| --- | --- |",
      "| `--draft` | Open a draft. |",
      "| `--base <branch>` | Target `<branch>`. |",
      "",
      "## Examples",
      "",
      "```slash",
      "# Open a draft",
      "/trackbed:pr:create --draft",
      "```",
      "",
      "## What you get",
      "",
      "- An open Pull Request.",
      "",
      "<details>",
      "<summary>Full command syntax</summary>",
      "",
      "```slash",
      "/trackbed:pr:create [--draft] [--base <branch>]",
      "```",
      "",
      "</details>",
      "",
      "## Guides",
      "",
      `- [${firstPage.heading}](/${firstPage.slug}/)`,
      `- [Review Workflows](/${firstGuide.slug}/)`,
      "",
      "## Related",
      "",
      "- **Refers to:** [`trackbed:git:commit-message`](/skills/git-commit-message/)",
      "- **Referred to by:** [`trackbed:git:commit-message`](/skills/git-commit-message/)",
      "- **Agents:** [`trackbed:code-reviewer`](/agents/code-reviewer/)",
      "",
      "## Host description",
      "",
      "The host uses this text for the command menu and skill selection. The skill's rules still govern delegation and what it may change.",
      "",
      "> Publish a PR with &lt;ISSUE-ID> and \\*care\\*. Use when delegated by [`trackbed:git:commit-message`](/skills/git-commit-message/), not by `trackbed:pr:create` itself or `trackbed:git:commit-message`.",
      "",
      '<span data-pagefind-index-attrs="data-names" data-names="pr:create create"></span>',
    ].join("\n"),
  );
});

test("leaves out what a background, single-host skill does not have", (t) => {
  const { body } = pageAt(
    buildSite(fixtureRepo(t)),
    "skills/git-commit-message",
  );

  assert.equal(
    body,
    [
      "**What this changes:** Write commit messages.",
      "",
      "- **Invocation:** [Background](/skills/)",
      "- **Hosts:** Claude Code",
      "- **Category:** [Background Skills](/skills/#background-skills)",
      `- **Source:** [\`${COMMIT}\`](https://github.com/trackbed/skills/blob/main/${COMMIT})`,
      "",
      "## Related",
      "",
      "- **Refers to:** [`trackbed:pr:create`](/skills/pr-create/)",
      "- **Referred to by:** [`trackbed:pr:create`](/skills/pr-create/)",
      "",
      "## Host description",
      "",
      "The host reads this text to decide when to apply the skill. You cannot start it yourself.",
      "",
      "> Write commit messages.",
      "",
      '<span data-pagefind-index-attrs="data-names" data-names="git:commit-message commit-message"></span>',
    ].join("\n"),
  );
});

test("renders an agent page with the skills and guides that use it", (t) => {
  const { body } = pageAt(buildSite(fixtureRepo(t)), "agents/code-reviewer");

  assert.equal(
    body,
    [
      "Reviews recent code.",
      "",
      "- **Changes code:** No, it reports findings",
      "- **Model:** `inherit`",
      `- **Source:** [\`${REVIEWER}\`](https://github.com/trackbed/skills/blob/main/${REVIEWER})`,
      "",
      "## Used by",
      "",
      "- [`trackbed:pr:create`](/skills/pr-create/)",
      "",
      "## Guides",
      "",
      `- [Review Workflows](/${firstGuide.slug}/)`,
      "",
      "## Host description",
      "",
      "The host reads this text to decide when to launch the agent.",
      "",
      "> Reviews code.",
      "",
      '<span data-pagefind-index-attrs="data-names" data-names="code-reviewer"></span>',
    ].join("\n"),
  );
});

test("routes links and code spans in README sections and guides", (t) => {
  const site = buildSite(fixtureRepo(t));

  assert.equal(
    pageAt(site, firstPage.slug).body,
    `Run [\`/trackbed:pr:create --draft\`](/skills/pr-create/). See [gates](/${firstGuide.slug}/#gates) and [contributing](https://github.com/trackbed/skills/blob/main/CONTRIBUTING.md).`,
  );
  assert.equal(
    pageAt(site, firstGuide.slug).body,
    "Start from the [README](/skills/#pull-requests), then run [`/trackbed:pr:create`](/skills/pr-create/) with [`trackbed:code-reviewer`](/agents/code-reviewer/).\n\n## Gates",
  );
  assert.match(
    pageAt(site, SKILLS_PAGE).body,
    /^Who can start a skill\.\n\n## Pull Requests\n/,
  );
});

test("leaves the Arguments column off the skills overview", (t) => {
  const { body: overview } = pageAt(buildSite(fixtureRepo(t)), SKILLS_PAGE);

  assert.ok(
    overview.includes(
      [
        "| Skill | Invocation | Description |",
        "| --- | --- | --- |",
        "| [`/trackbed:pr:create`](/skills/pr-create/) | User, Auto | Publish a PR. |",
      ].join("\n"),
    ),
    overview,
  );
  assert.doesNotMatch(overview, /Arguments|--draft/);
});

test("builds the landing page and sidebar from the README and the catalog", (t) => {
  const site = buildSite(fixtureRepo(t));
  const home = pageAt(site, "index");
  const slugs = new Set(site.pages.map((page) => page.slug));
  const skills = site.sidebar.find((group) => group.label === "Skills");

  assert.equal(site.version, "1.2.3");
  const { hero } = home.frontmatter;
  assert.ok(hero);
  assert.equal(hero.tagline, "A plugin for testing");
  // Starlight would otherwise title the tab "trackbed | trackbed".
  assert.deepEqual(home.frontmatter.head, [
    { tag: "title", content: HOME_TAB_TITLE },
  ]);
  assert.equal(
    home.body,
    [
      "- one thing",
      "",
      `## ${firstPage.heading}`,
      "",
      `Run [\`/trackbed:pr:create --draft\`](/skills/pr-create/). See [gates](/${firstGuide.slug}/#gates) and [contributing](https://github.com/trackbed/skills/blob/main/CONTRIBUTING.md).`,
      "",
      "This site documents trackbed v1.2.3. See the [changelog](https://github.com/trackbed/skills/blob/main/trackbed/CHANGELOG.md) for what changed, or the [component catalog](https://github.com/trackbed/skills/blob/main/trackbed/docs/component-catalog.json) for a machine-readable index.",
    ].join("\n"),
  );
  for (const action of hero.actions) {
    const slug = action.link.replace(/^\/|\/$/g, "");
    assert.ok(
      action.link.startsWith("https://") || slugs.has(slug),
      `the home page links to ${action.link}`,
    );
  }
  assert.deepEqual(skills?.items, [
    { label: "Overview", slug: "skills" },
    {
      label: "Pull Requests",
      collapsed: true,
      items: [{ label: "pr:create", slug: "skills/pr-create" }],
    },
    {
      label: "Background Skills",
      collapsed: true,
      items: [
        { label: "git:commit-message", slug: "skills/git-commit-message" },
      ],
    },
  ]);
});

test("shows how to install before the README introduction's notices", (t) => {
  const notices = [
    "<!-- prettier-ignore-start -->",
    "> [!NOTE]",
    "> A personal project.",
    "<!-- prettier-ignore-end -->",
    "",
  ];
  const site = buildSite(
    fixtureRepo(t, { "README.md": readmeText({ notices }) }),
  );
  const { body } = pageAt(site, "index");

  assert.match(
    body,
    new RegExp(
      `^- one thing\\n\\n## ${firstPage.heading}\\n\\nRun .*\\n\\n<!-- prettier-ignore-start -->\\n:::note\\nA personal project\\.\\n:::\\n<!-- prettier-ignore-end -->\\n\\nThis site documents`,
    ),
  );
});

test("links to the sources at the commit being documented", (t) => {
  const site = buildSite(fixtureRepo(t), { sourceRef: "abc123" });
  const page = pageAt(site, "skills/pr-create");

  assert.match(
    page.body,
    new RegExp(
      `\\(https://github\\.com/trackbed/skills/blob/abc123/${CREATE}\\)`,
    ),
  );
  assert.match(
    pageAt(site, firstPage.slug).body,
    /\(https:\/\/github\.com\/trackbed\/skills\/blob\/abc123\/CONTRIBUTING\.md\)/,
  );
  assert.match(
    pageAt(site, "index").body,
    /\/blob\/abc123\/trackbed\/CHANGELOG\.md/,
  );
  // Editing happens on the default branch, whatever commit the site shows.
  assert.equal(
    page.frontmatter.editUrl,
    `https://github.com/trackbed/skills/edit/main/${CREATE_USAGE}`,
  );
});

test("sends edits of a skill without a usage guide to its SKILL.md", (t) => {
  const page = pageAt(buildSite(fixtureRepo(t)), "skills/git-commit-message");

  assert.equal(
    page.frontmatter.editUrl,
    `https://github.com/trackbed/skills/edit/main/${COMMIT}`,
  );
});

test("keeps README text as text in the hero, which Starlight renders as HTML", (t) => {
  const site = buildSite(
    fixtureRepo(t, {
      "README.md": readmeText({ intro: "Run `trackbed:<name>` & go:" }),
    }),
  );
  const home = pageAt(site, "index");

  assert.equal(
    home.frontmatter.hero?.tagline,
    "Run trackbed:&lt;name&gt; &amp; go",
  );
  assert.equal(home.frontmatter.description, "Run trackbed:<name> & go");
});

test("reads an agent as read-only only when both write tools are disallowed", (t) => {
  /** @param {string | string[]} disallowedTools */
  const agent = (disallowedTools) =>
    pageAt(
      buildSite(fixtureRepo(t, {}, { disallowedTools })),
      "agents/code-reviewer",
    ).body;

  assert.match(agent(["Write", "Edit"]), /\*\*Changes code:\*\* No/);
  // "NotebookEdit" contains "Edit" but does not disallow it.
  assert.match(agent("Write, NotebookEdit"), /\*\*Changes code:\*\* Yes/);
});

test("fails the sync when a source stops fitting the site", (t) => {
  /**
   * @param {string} repoPath
   * @param {string | undefined} content
   */
  const withFile = (repoPath, content) => () =>
    buildSite(fixtureRepo(t, { [repoPath]: content }));

  assert.throws(
    withFile(`${GUIDES_DIR}/new-guide.md`, "# New\n"),
    /new-guide\.md is not placed/,
  );
  assert.throws(
    withFile("CONTRIBUTING.md", undefined),
    /README\.md: link target does not exist: CONTRIBUTING\.md/,
  );
  assert.throws(
    withFile(
      FRONTMATTER_MANIFEST_PATH,
      JSON.stringify({
        components: {
          [path.posix.relative("trackbed", COMMIT)]: {
            frontmatter: { description: "Write commit messages." },
          },
        },
      }),
    ),
    /frontmatter-manifest\.json has no trackbed-summary for trackbed\/skills\/git:commit-message\/SKILL\.md/,
  );
  assert.throws(
    withFile(FRONTMATTER_MANIFEST_PATH, JSON.stringify({ components: {} })),
    /frontmatter-manifest\.json has no frontmatter description for trackbed\/skills\/git:commit-message\/SKILL\.md/,
  );
  assert.throws(
    withFile(REVIEWER, undefined),
    /component-catalog\.json references missing component source trackbed\/agents\/code-reviewer\.md/,
  );
  // A skill the README's tables do not list has no category to sit under.
  assert.throws(
    withFile(
      "README.md",
      readmeText({ skillRows: SKILL_ROWS.split("### Background Skills")[0] }),
    ),
    /README\.md: no table in the Skills section has a row for trackbed:git:commit-message/,
  );
  // The definition would stay behind in another section's page.
  assert.throws(
    withFile("README.md", `${readmeText()}\n[ship]: CONTRIBUTING.md\n`),
    /reference-style link or footnote \(\[ship\]: CONTRIBUTING\.md\)/,
  );
  // A skill people can start has a usage guide, and a guide has a skill.
  assert.throws(
    withFile(CREATE_USAGE, undefined),
    /trackbed:pr:create has no usage guide: add trackbed\/docs\/usage\/pr-create\.md/,
  );
  assert.throws(
    withFile(`${USAGE_DIR}/pr-gone.md`, usageText({ title: "pr:gone" })),
    /usage\/pr-gone\.md matches no user-invocable skill/,
  );
  assert.throws(
    withFile(`${USAGE_DIR}/git-commit-message.md`, usageText()),
    /usage\/git-commit-message\.md matches no user-invocable skill/,
  );
  // The guide is checked against the skill it documents, and names its file.
  assert.throws(
    withFile(
      CREATE_USAGE,
      usageText({ options: ["| `--draft` | Open a draft. |"] }),
    ),
    /usage\/pr-create\.md: the Options table has no row for --base/,
  );
  // Errors from the Markdown rewrite name the file they are about.
  assert.throws(
    withFile(
      `${GUIDES_DIR}/${firstGuide.file}`,
      "Review Workflows\n================\n",
    ),
    new RegExp(`${GUIDES_DIR}/${firstGuide.file}: Only "#" headings`),
  );
});
