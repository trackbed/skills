// @ts-check

import path from "node:path";
import { DEFAULT_BRANCH, HOME_PAGE, README_PATH, REPO_URL } from "./config.mjs";
import { isAbsoluteUrl } from "./markdown.mjs";

/**
 * @param {string} slug
 * @param {string | null} [anchor]
 * @param {string | null} [currentPage]
 */
export function pageUrl(slug, anchor = null, currentPage = null) {
  if (anchor && slug === currentPage) return `#${anchor}`;
  const pathname = slug === HOME_PAGE ? "/" : `/${slug}/`;
  return anchor ? `${pathname}#${anchor}` : pathname;
}

/** @param {string} repoPath */
function encodeRepoPath(repoPath) {
  return encodeURI(repoPath).replaceAll("(", "%28").replaceAll(")", "%29");
}

const GITHUB_VIEWS = { file: "blob", directory: "tree", image: "raw" };
const SITE_PUBLIC_DIR = "site/public/";

/**
 * A repository path on GitHub as it is at `ref` (a branch, tag, or commit).
 * `kind` is "file", "directory", or "image" (the file's bytes, for `<img>`).
 * @param {string} repoPath
 * @param {{ref?: string, kind?: keyof typeof GITHUB_VIEWS, anchor?: string | null}} [options]
 */
export function githubUrl(
  repoPath,
  { ref = DEFAULT_BRANCH, kind = "file", anchor = null } = {},
) {
  const url = `${REPO_URL}/${GITHUB_VIEWS[kind]}/${ref}/${encodeRepoPath(repoPath)}`;
  return anchor ? `${url}#${anchor}` : url;
}

/** @param {string} repoPath */
export function githubEditUrl(repoPath) {
  return `${REPO_URL}/edit/${DEFAULT_BRANCH}/${encodeRepoPath(repoPath)}`;
}

/** @param {string} rawPath */
function decodeLinkPath(rawPath) {
  try {
    return decodeURIComponent(rawPath);
  } catch {
    throw new Error(`link has a malformed percent-escape: ${rawPath}`);
  }
}

/**
 * Build the function that turns a link written in a repository file into the
 * link the site should carry: a site page when the target is on the site,
 * otherwise the file on GitHub. A link whose target does not exist throws, so
 * link rot in the sources fails the build instead of shipping. An image under
 * `site/public/` is served by the site; any other image points at the file's
 * bytes on GitHub.
 *
 * Errors do not name the source file. The caller adds it.
 * @param {object} options
 * @param {(repoPath: string) => "file" | "directory" | null} options.pathKind
 * @param {ReadonlyMap<string, string>} options.filePages Repository paths to page slugs.
 * @param {ReturnType<typeof import("./readme.mjs").analyzeReadme>["anchors"]} options.readmeAnchors
 * @param {string} [options.sourceRef] Branch, tag or commit for GitHub links.
 * @returns {(url: string, context: {sourceFile: string, currentPage: string, image?: boolean}) => string}
 */
export function createLinkResolver({
  pathKind,
  filePages,
  readmeAnchors,
  sourceRef = DEFAULT_BRANCH,
}) {
  return function resolveLink(url, { sourceFile, currentPage, image = false }) {
    if (isAbsoluteUrl(url)) return url;

    const hashIndex = url.indexOf("#");
    const rawPath = hashIndex === -1 ? url : url.slice(0, hashIndex);
    const anchor = hashIndex === -1 ? null : url.slice(hashIndex + 1) || null;

    let target = sourceFile;
    if (rawPath !== "") {
      const linked = decodeLinkPath(rawPath);
      // GitHub reads a leading "/" as the repository root.
      target = linked.startsWith("/")
        ? linked.slice(1)
        : path.posix.join(path.posix.dirname(sourceFile), linked);
      target = path.posix.normalize(target).replace(/\/$/, "");
    }
    const kind = target.startsWith("..") ? null : pathKind(target);
    if (kind === null) {
      throw new Error(`link target does not exist: ${url}`);
    }
    if (image) {
      // Astro serves `site/public/` from the site's root.
      return target.startsWith(SITE_PUBLIC_DIR)
        ? `/${target.slice(SITE_PUBLIC_DIR.length)}`
        : githubUrl(target, { ref: sourceRef, kind: "image" });
    }

    if (target === README_PATH) {
      if (anchor === null) return pageUrl(HOME_PAGE);
      const entry = readmeAnchors.get(anchor.toLowerCase());
      if (!entry) {
        throw new Error(`README has no heading for: ${url}`);
      }
      return entry.page === null
        ? githubUrl(README_PATH, { ref: sourceRef, anchor })
        : pageUrl(entry.page, entry.anchor, currentPage);
    }

    const page = filePages.get(target);
    if (page !== undefined) return pageUrl(page, anchor, currentPage);
    return githubUrl(target, { ref: sourceRef, kind, anchor });
  };
}
