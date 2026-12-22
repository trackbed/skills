// @ts-check

import { existsSync, readdirSync, readFileSync, statSync } from "node:fs";
import path from "node:path";
import {
  COMPONENT_NAME,
  findComponentNames,
  loadComponents,
} from "./components.mjs";
import {
  AGENTS_PAGE,
  DEFAULT_BRANCH,
  GUIDE_PAGES,
  GUIDES_DIR,
  GUIDES_OFF_SITE,
  HOME_PAGE,
  listsComponentMentions,
  PLUGIN_MANIFEST_PATH,
  QUICK_START_PAGE,
  README_PAGES,
  README_PATH,
  README_SECTIONS_OFF_SITE,
  SIDEBAR_AFTER_COMPONENTS,
  SIDEBAR_BEFORE_COMPONENTS,
  SKILLS_PAGE,
  USAGE_DIR,
} from "./config.mjs";
import { transformMarkdown } from "./markdown.mjs";
import { agentPage, homePage, skillPage } from "./pages.mjs";
import { analyzeReadme, readSkillCategories } from "./readme.mjs";
import {
  createLinkResolver,
  githubEditUrl,
  githubUrl,
  pageUrl,
} from "./routes.mjs";
import { readUsage, usagePath } from "./usage.mjs";

/** @import {Component, Skill} from "./components.mjs" */
/** @import {Page, SourceUrl} from "./pages.mjs" */
/** @import {MarkdownOptions} from "./markdown.mjs" */

/** @typedef {{slug: string, label?: string}} SidebarLink */
/** @typedef {{label: string, collapsed?: boolean, items: (SidebarLink | SidebarGroup)[]}} SidebarGroup */
/** @typedef {{pages: Page[], sidebar: SidebarGroup[], codexSkills: string[], version: string}} SiteContent */
/** @typedef {{name: string, description: string, version: string}} PluginManifest */
/** @typedef {{slug: string, title: string, mentions: Set<string>}} MentioningPage */
/** @typedef {ReturnType<typeof readSkillCategories>} SkillCategories */
/** @typedef {ReturnType<typeof analyzeReadme>} Readme */
/**
 * @typedef {object} RenderContext
 * @property {string} repoRoot
 * @property {(repoPath: string) => string} read
 * @property {ReturnType<typeof createMarkdownRenderer>} render
 * @property {SourceUrl} sourceUrl
 * @property {Map<string, Component>} componentsByName
 */

/** An inline code span that starts with a component name: `/trackbed:pr:create --draft`. */
const CODE_SPAN_COMPONENT = new RegExp(`^[/$]?(${COMPONENT_NAME})(?=\\s|$)`);

/** @param {string} repoRoot */
function checkGuidesPlaced(repoRoot) {
  const placed = new Set([
    ...GUIDE_PAGES.map((guide) => guide.file),
    ...GUIDES_OFF_SITE,
  ]);
  const guides = readdirSync(path.join(repoRoot, GUIDES_DIR)).filter((name) =>
    name.endsWith(".md"),
  );
  for (const name of guides) {
    if (!placed.has(name)) {
      throw new Error(
        `${GUIDES_DIR}/${name} is not placed: add it to GUIDE_PAGES or GUIDES_OFF_SITE in site/scripts/lib/config.mjs`,
      );
    }
  }
}

/**
 * Every skill a person can start has a usage guide, and every usage guide
 * belongs to such a skill, so a renamed or removed skill cannot leave one
 * behind.
 * @param {string} repoRoot
 * @param {Skill[]} skills
 */
function checkUsageGuides(repoRoot, skills) {
  const expected = new Map(
    skills
      .filter((skill) => skill.userInvocable)
      .map((skill) => [path.posix.basename(usagePath(skill)), skill]),
  );
  const directory = path.join(repoRoot, USAGE_DIR);
  const found = new Set(
    existsSync(directory)
      ? readdirSync(directory).filter((name) => name.endsWith(".md"))
      : [],
  );
  for (const [name, skill] of expected) {
    if (!found.has(name)) {
      throw new Error(
        `${skill.name} has no usage guide: add ${USAGE_DIR}/${name} (see site/README.md)`,
      );
    }
  }
  for (const name of found) {
    if (!expected.has(name)) {
      throw new Error(
        `${USAGE_DIR}/${name} matches no user-invocable skill: rename or delete it`,
      );
    }
  }
}

/** @param {{label: string, pages: string[]}} group */
function sidebarGroup(group) {
  return { label: group.label, items: group.pages.map((slug) => ({ slug })) };
}

/** @param {Component} component */
function componentLink(component) {
  return { label: component.shortName, slug: component.slug };
}

/**
 * @param {ReturnType<typeof createLinkResolver>} resolveLink
 * @param {Map<string, Component>} componentsByName
 */
function createMarkdownRenderer(resolveLink, componentsByName) {
  /**
   * @param {string} text
   * @param {{sourceFile: string, slug: string} & Pick<MarkdownOptions, "headingShift" | "dropTitle" | "dropTableColumns">} options
   */
  return (text, { sourceFile, slug, ...options }) => {
    try {
      return transformMarkdown(text, {
        resolveLink: (url, { image }) =>
          resolveLink(url, { sourceFile, currentPage: slug, image }),
        linkForCode: (value) => {
          const name = CODE_SPAN_COMPONENT.exec(value)?.[1];
          const component = name && componentsByName.get(name);
          return component && component.slug !== slug
            ? pageUrl(component.slug)
            : null;
        },
        ...options,
      });
    } catch (error) {
      // Every failure here is about what a source file says, so name the file.
      const message = error instanceof Error ? error.message : String(error);
      throw new Error(`${sourceFile}: ${message}`, { cause: error });
    }
  };
}

/**
 * @param {RenderContext} context
 * @param {Readme} readme
 * @param {PluginManifest} manifest
 */
function renderProsePages({ read, render, sourceUrl }, readme, manifest) {
  /** @type {Page[]} */
  const pages = [];
  /** @type {MentioningPage[]} */
  const mentioningPages = [];
  /**
   * @param {Page} page
   * @param {string} sourceText
   */
  const addProsePage = (page, sourceText) => {
    pages.push(page);
    if (listsComponentMentions(page.slug)) {
      mentioningPages.push({
        slug: page.slug,
        title: page.frontmatter.title,
        mentions: findComponentNames(sourceText),
      });
    }
  };

  /** @param {string} heading */
  const readmeSection = (heading) => {
    const section = readme.sections.find(
      (candidate) => candidate.title === heading,
    );
    if (!section) throw new Error(`Missing README section for "${heading}"`);
    return readme.sectionText(section);
  };
  const quickStart = README_PAGES.find(
    (page) => page.slug === QUICK_START_PAGE,
  );
  if (!quickStart) throw new Error("The Quick Start page must be configured");

  pages.push(
    homePage({
      title: manifest.name,
      intro: readme.intro,
      renderIntro: (text) =>
        render(text, { sourceFile: README_PATH, slug: HOME_PAGE }).text,
      quickStart: {
        heading: quickStart.heading,
        body: render(readmeSection(quickStart.heading), {
          sourceFile: README_PATH,
          slug: HOME_PAGE,
        }).text.trim(),
      },
      version: `v${manifest.version}`,
      fallbackTagline: manifest.description,
      sourceUrl,
    }),
  );

  for (const { heading, slug, dropTableColumns } of README_PAGES) {
    const sourceText = readmeSection(heading);
    const { text } = render(sourceText, {
      sourceFile: README_PATH,
      slug,
      headingShift: -1,
      dropTableColumns,
    });
    addProsePage(
      {
        slug,
        frontmatter: { title: heading, editUrl: githubEditUrl(README_PATH) },
        body: text.trim(),
      },
      sourceText,
    );
  }

  for (const { file, slug } of GUIDE_PAGES) {
    const sourceFile = `${GUIDES_DIR}/${file}`;
    const sourceText = read(sourceFile);
    const { text, title } = render(sourceText, {
      sourceFile,
      slug,
      dropTitle: true,
    });
    if (title === null) {
      throw new Error(`${sourceFile} needs a "#" heading for its page title`);
    }
    addProsePage(
      {
        slug,
        frontmatter: { title, editUrl: githubEditUrl(sourceFile) },
        body: text.trim(),
      },
      sourceText,
    );
  }

  return { pages, mentioningPages };
}

/**
 * @param {Skill} skill
 * @param {RenderContext} context
 */
function renderSkillUsage(skill, { read, render }) {
  if (!skill.userInvocable) return null;
  const sourceFile = usagePath(skill);
  let usage;
  try {
    usage = readUsage(read(sourceFile), skill);
  } catch (error) {
    const message = error instanceof Error ? error.message : String(error);
    throw new Error(`${sourceFile}: ${message}`, { cause: error });
  }
  /** @param {string} text */
  const part = (text) =>
    text && render(text, { sourceFile, slug: skill.slug }).text.trim();
  return { ...usage, lead: part(usage.lead), sections: part(usage.sections) };
}

/**
 * @param {RenderContext} context
 * @param {ReturnType<typeof loadComponents>} components
 * @param {SkillCategories} categories
 * @param {Readme["anchors"]} readmeAnchors
 * @param {MentioningPage[]} mentioningPages
 * @returns {Page[]}
 */
function renderComponentPages(
  context,
  { skills, agents },
  categories,
  readmeAnchors,
  mentioningPages,
) {
  const { repoRoot, componentsByName, sourceUrl } = context;
  /** @param {Component} component */
  const guidesMentioning = (component) =>
    mentioningPages.filter((page) => page.mentions.has(component.name));
  /** @param {Component} component */
  const skillsMentioning = (component) =>
    skills.filter(
      (skill) => skill !== component && skill.mentions.has(component.name),
    );

  /** @type {Map<string, {title: string, anchor: string | null}>} */
  const categoryOf = new Map();
  for (const category of categories) {
    const entry = readmeAnchors.get(category.slug);
    if (!entry)
      throw new Error(`Missing README anchor for "${category.title}"`);
    for (const name of category.skills) {
      categoryOf.set(name, { title: category.title, anchor: entry.anchor });
    }
  }

  checkUsageGuides(repoRoot, skills);
  const pages = [];
  for (const skill of skills) {
    pages.push(
      skillPage(skill, {
        usage: renderSkillUsage(skill, context),
        category: categoryOf.get(skill.name) ?? null,
        guides: guidesMentioning(skill),
        refersTo: skills.filter(
          (other) => other !== skill && skill.mentions.has(other.name),
        ),
        referredBy: skillsMentioning(skill),
        agents: agents.filter((agent) => skill.mentions.has(agent.name)),
        componentsByName,
        sourceUrl,
      }),
    );
  }
  for (const agent of agents) {
    pages.push(
      agentPage(agent, {
        guides: guidesMentioning(agent),
        usedBy: skillsMentioning(agent),
        componentsByName,
        sourceUrl,
      }),
    );
  }

  const uncategorized = skills.filter((skill) => !categoryOf.has(skill.name));
  if (uncategorized.length > 0) {
    throw new Error(
      `${README_PATH}: no table in the Skills section has a row for ${uncategorized.map((skill) => skill.name).join(", ")}`,
    );
  }

  return pages;
}

/**
 * @param {RenderContext} context
 * @param {SkillCategories} categories
 * @param {ReturnType<typeof loadComponents>["agents"]} agents
 * @returns {SidebarGroup[]}
 */
function renderSidebar({ componentsByName }, categories, agents) {
  return [
    ...SIDEBAR_BEFORE_COMPONENTS.map(sidebarGroup),
    {
      label: "Skills",
      items: [
        { label: "Overview", slug: SKILLS_PAGE },
        ...categories.map((category) => ({
          label: category.title,
          collapsed: true,
          items: category.skills.map((name) => {
            const component = componentsByName.get(name);
            if (!component)
              throw new Error(`Missing sidebar component "${name}"`);
            return componentLink(component);
          }),
        })),
      ],
    },
    {
      label: "Agents",
      collapsed: true,
      items: [
        { label: "Overview", slug: AGENTS_PAGE },
        ...agents.map(componentLink),
      ],
    },
    ...SIDEBAR_AFTER_COMPONENTS.map(sidebarGroup),
  ];
}

/**
 * Read the repository and return everything the site needs: the pages to
 * write, the sidebar, the skills a person can start in Codex, and the plugin
 * version the pages document.
 *
 * `sourceRef` is the branch, tag, or commit that links to files on GitHub
 * point at. Edit links always point at the default branch.
 * @param {string} repoRoot
 * @param {{sourceRef?: string}} [options]
 * @returns {SiteContent}
 */
export function buildSite(repoRoot, { sourceRef = DEFAULT_BRANCH } = {}) {
  /** @param {string} repoPath */
  const read = (repoPath) =>
    readFileSync(path.join(repoRoot, repoPath), "utf8");
  /** @param {string} repoPath */
  const pathKind = (repoPath) => {
    const stats = statSync(path.join(repoRoot, repoPath), {
      throwIfNoEntry: false,
    });
    if (!stats) return null;
    return stats.isDirectory() ? "directory" : "file";
  };

  checkGuidesPlaced(repoRoot);
  /** @type {PluginManifest} */
  const manifest = JSON.parse(read(PLUGIN_MANIFEST_PATH));
  const readmeText = read(README_PATH);
  const readme = analyzeReadme(readmeText, {
    pages: README_PAGES,
    offSite: README_SECTIONS_OFF_SITE,
  });
  const components = loadComponents(repoRoot);
  const componentsByName = new Map(
    [...components.skills, ...components.agents].map((component) => [
      component.name,
      component,
    ]),
  );
  const filePages = new Map(
    GUIDE_PAGES.map((guide) => [`${GUIDES_DIR}/${guide.file}`, guide.slug]),
  );
  for (const skill of components.skills) {
    if (skill.userInvocable) filePages.set(usagePath(skill), skill.slug);
  }
  const resolveLink = createLinkResolver({
    pathKind,
    filePages,
    readmeAnchors: readme.anchors,
    sourceRef,
  });
  /** @type {RenderContext} */
  const context = {
    repoRoot,
    read,
    render: createMarkdownRenderer(resolveLink, componentsByName),
    sourceUrl: (repoPath) => githubUrl(repoPath, { ref: sourceRef }),
    componentsByName,
  };

  const { pages: prosePages, mentioningPages } = renderProsePages(
    context,
    readme,
    manifest,
  );
  const categories = readSkillCategories(
    readmeText,
    readme,
    new Set(components.skills.map((skill) => skill.name)),
  );
  const componentPages = renderComponentPages(
    context,
    components,
    categories,
    readme.anchors,
    mentioningPages,
  );

  return {
    pages: [...prosePages, ...componentPages],
    sidebar: renderSidebar(context, categories, components.agents),
    codexSkills: components.skills
      .filter((skill) => skill.userInvocable && skill.hosts.includes("codex"))
      .map((skill) => skill.name),
    version: manifest.version,
  };
}
