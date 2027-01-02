# Changelog

Before upgrading, check the [saved command examples and renamed or removed commands](docs/renamed-and-removed-commands.md) for changes to flags, approvals and report locations.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

This changelog is maintained from v0.38.0 onward. For earlier releases, see the [GitHub releases](https://github.com/Abildtoft/kramme-cc-workflow/releases).

## Unreleased

## [1.7.0] - 2026-12-30

### Added

- Replay and score blinded review trials (#1475)
- **BREAKING:** The default `linear:next` shortlist now excludes human-only work and issues with unverified prerequisites. Check the Linear backlog separately for human-only work. `--agent-ready` now matches the default and includes issues needing owner review, which require a manual handoff. Conductor can launch autonomous work with `--ship` only after confirmation. To keep the strict filter that `--agent-ready` provided in 1.6.1, use `/trackbed:linear:next --autonomous-only` in Claude Code or `$trackbed:linear:next --autonomous-only` in Codex after upgrading. (#1474)
- Filter unsupported and duplicate findings (#1465)
- Add read-only OpenAI review for saved changes (#1467)
- Map blockers and show what agents can start (#1469)
- Replay saved code changes offline (#1458)
- Filter findings in one step without agents (#1456)

### Changed

- Share port validation across both commands (#1473)
- Remove unused newline trimming helper (#1472)
- Define record types in the input decoder (#1471)
- Allow Conductor Cloud workspace links in PRs (#1470)
- Normalize shared Bats helpers once per scan and folder (#1466)
- Derive script coverage and README summaries (#1457)

### Fixed

- Reject ambiguous submission replies (#1476)
- Keep judge funds reserved on cost write failure (#1462)
- Isolate malformed named lookups (#1464)
- Require a matching read error in the isolation probe (#1460)
- Reject incomplete semantic scans (#1461)
- Stop recommending worktrees on the wrong branch (#1468)
- Reject stale results after reviewer restarts (#1463)
- Validate drafts and run converter and replay tests (#1459)
- Record skill use and run chat commands without Node (#1455)

## [1.6.1] - 2026-12-24

### Added

- Scale code review to the change's risk (#1452). A default review can now omit advisory reviewers. Check the report for omissions or add `--depth full` to run every applicable reviewer.
- Post finished reviews from the review queue (#1450)
- Plan, start, and merge investigations (#1443)
- Warn at session start about missing tools (#1446)
- Show Codex commands and publish llms.txt (#1447)
- Post GitHub reviews without asking with --auto (#1435)
- Draft agent-ready issues in issue-define (#1434)

### Changed

- Keep contributor steps and commands in one place (#1445)
- Move attribution and renamed commands out of the README (#1444)
- Resolve the 38 findings from a codebase-wide scan (#1432)
- Cut the context that reviews and audits load (#1433)
- Resolve the agent-readiness audit findings (#1431)

### Fixed

- Accept either refusal of a leading-dash path (#1453)
- Edit the right file and reload the preview on changes (#1451)
- Find the project's own port and ignore AirPlay (#1438)
- Stop refusing harmless commits and temp cleanup (#1449)
- Find every suite for a file and shrink the code map (#1448)
- Read the current Codex log format (#1441)
- Keep already-staged files out of fix-ci commits (#1439)
- Match Linear MCP tools under old and new names (#1442)
- Stop accepting SameSite alone as CSRF protection (#1437)
- Make the adversarial review schema valid for provider CLIs (#1436)
- Find MCP tools under the current prefix (#1440)

## [1.6.0] - 2026-12-21

### Added

- Add test:refactor to simplify and speed up tests (#1427)
- Add opt-in duplicate extraction to refactor-pass (#1428)
- Wait for AI reviews on the latest commit in Shape-Up (#1429)

## [1.5.0] - 2026-12-17

### Added

- Re-review what changed since your last review (#1425)
- Report stalled issues and open PRs (#1424)
- Highlight new and worsening contract warnings (#1422)
- Check documented requirements in Conductor Cloud (#1416)

### Changed

- Separate report triage from browser controls (#1423)
- Separate Markdown parsing from Git validation (#1421)
- Separate comparison scoring from execution (#1420)
- Isolate shell command splitting (#1417)
- Trim workflow context and measure skill runs (#1412)
- Help readers find skills by task and see what they change (#1411)
- **BREAKING:** Retire five Trackbed commands (#1410)

### Fixed

- Restore the previous marketplace when replacement fails (#1418)
- Let Shape-Up rebase when the target advances during CI (#1415)
- Cover shared guidance and type interview rounds (#1413)
- Protect unsaved edits and handle interrupted reads (#1414)
- Close gaps in test selection and type checking (#1409)

## [1.4.0] - 2026-12-11

### Added

- Make ship runs publish only through pr:create (#1337)
- Add a skill that prunes agent instructions (#1338)
- Add the hindsight review skill (#1319)

### Changed

- Move auto-format to the Python runtime (#1407)
- Share PR staging helpers (#1405)
- Remove unused package-manager helper (#1402)
- Share the live attempt lifecycle (#1403)
- Split the issue reservation helper (#1404)
- Port the reviewer queue to Python (#1401)
- Type JSON in PR workflow scripts (#1400)
- Type JSON in Showtime and suggest-next (#1399)
- Remove test-only linter entry points (#1397)
- Type shared GitHub JSON readers (#1398)
- Move skill references to their owners (#1396)
- Move visual evidence image helper (#1395)
- Finish sharing scope collection (#1393)
- **BREAKING:** Remove the --to option (#1394)
- Separate replay state and commit selection (#1386)
- Share object ID validation (#1389)
- Centralize the review-diff collector check (#1382)
- Move preflight details into references (#1381)
- Centralize marketplace ownership checks (#1383)
- Share overview update guidance (#1387)
- Make base resolution JSON-only (#1388)
- Call the shared plan archive validator (#1384)
- Narrow validated string IDs (#1380)
- Record Python startup benchmarks (#1379)
- Move risk helpers into the scripts library (#1372)
- Lift features out of report startup (#1378)
- Consolidate workflow artifact metadata (#1377)
- Share reviewer rules and tree checks (#1376)
- Share changed-file discovery (#1375)
- Split skill usage scanning and reporting (#1373)
- Split docs site page rendering (#1366)
- Generate protected report patterns (#1368)
- Share the inline ADR offer (#1367)
- Use the risk classifier for lockfiles (#1365)
- Move the run-state record guard (#1363)
- Separate rollback from error reporting (#1362)
- Remove the linter-only frontmatter parser (#1361)
- Share JSON base resolution across skills (#1360)
- Share the JSONL reader and record guards (#1354)
- Share the remaining atomic file writes (#1357)
- Share frontmatter field names (#1352)
- Split plan archive validation by kind (#1355)
- Clarify Windows installation support (#1343)
- Split base lookup and rewrite setup (#1339)
- Remove unused parser entry points (#1344)
- Share atomic file writes (#1340)
- Centralize Markdown rewriting (#1345)
- Share Work Context profiles across skills (#1346)
- Skip Node for payloads without skill markers (#1341)
- Share inline page helpers (#1336)

### Fixed

- Extract the user's own prompt (#1391)
- **BREAKING:** Unify CI check classification (#1390)
- **BREAKING:** Require a caller-supplied diff base (#1385)
- Share JSON actions for Git rewrites (#1370)
- Remove module-wide mypy error suppressions (#1371)
- Check shared review instructions (#1374)
- Keep stack-context failures in the helper (#1369)
- Name files in converter JSON parse errors (#1364)
- Honor remote-qualified workbench branches (#1359)
- Escape control bytes in shell JSON (#1356)
- Share the rule for handled audit findings (#1358)
- Validate plugin eval results (#1353)
- Recover interrupted plan status transitions (#1351)
- Keep settled findings settled on reruns (#1349)
- Stop rewrites during unfinished operations (#1347)
- Fetch complete review feedback through one helper (#1350)
- Reject invalid usage and transcript options (#1348)
- Accept SHA-256 commit IDs in PR preflight (#1342)
- Remove duplicate skill namespace (#1330)
- Unify paginated review thread status (#1335)
- Bound rewrite network calls (#1325)
- Validate shipped frontmatter values (#1333)
- Align Node.js and Python runtime requirements (#1328)
- Honor configured SSH in template discovery (#1329)
- Reserve IDs for every issue creator (#1332)
- Match protected report names at any depth (#1334)
- Validate runtime packaging against a manifest (#1327)
- Support SHA-256 in commit recreation (#1326)
- Read risk policy from the default branch (#1323)
- Share the tracker schema and lint all five status legends (#1321)
- Preserve local SIW trackers during cleanup (#1320)
- Honor configured SSH for publishing (#1324)
- Preserve live resumable fan-out runs (#1322)

## [1.3.0] - 2026-12-02

### Added

- Reuse existing screenshots in PR descriptions (#1316)

### Fixed

- Require changelog notes before pushing (#1315)

## [1.2.2] - 2026-12-01

### Added

- Add a skill that asks whether to keep, refactor, or rebuild (#1311)
- Close backlog-refine readiness gaps before asking (#1312)
- Run issue-to-pr phases on their own model and effort (#1308)
- Store remaining PR reports in Conductor .context (#1302)
- Keep QA and audit reports in Conductor .context (#1301)
- Add a shared Python runtime (#1294)
- Store code review reports in Conductor `.context/` (#1297). In the owning workspace with a Git-ignored `.context/`, update readers to use `.context/REVIEW_OVERVIEW.md`. A root copy may be stale. Other checkouts still use the project root.
- Cap inline shell blocks in skills (#1295)
- Edit your own PR description without asking (#1288)
- Write the reply plan to .context in Conductor (#1286)
- Let shape-up rebase unattended and regenerate generated files (#1283)
- Put the outcome first in skill pages and reports (#1284)
- Copy decision documents to the clipboard (#1285)

### Changed

- Read component frontmatter from the manifest (#1314)
- Read frontmatter from a manifest (#1309)
- Move safety checks to the Python runtime (#1307)
- Package the fixup and consolidation rewrite steps (#1306)
- Package fixup and commit recreation shell steps (#1303)
- **BREAKING:** Remove pre-1.0.0 compatibility fallbacks (#1305)
- Store execution evidence in SQLite (#1304)
- Derive skill coverage from suite reads (#1298)
- Fix source paths in the code map (#1289)
- Type README skill registry fields (#1293)

### Fixed

- Restore the shell block budget for review skills (#1300)

## [1.2.1] - 2026-11-23

### Added

- Add showtime to drive workspaces to merge (#1281)

## [1.2.0] - 2026-11-22

### Added

- Add --mine author view of your open PRs (#1279)
- Add a bug-fix design retrospective skill (#1277)
- Add readiness and Conductor review workspaces (#1267)
- Run only the test suites a change affects (#1258)
- Show deterministic risk in descriptions (#1265)
- Flag deleted test files as a risk signal (#1266)
- Create breakdown issues without per-draft approval (#1242)
- Upload change documents as PR artifacts (#1240)
- Ask interview rounds on a browser page (#1239)
- Add --all to grade the full backlog (#1238)
- Keep ADR-drift findings and retire plans fixed elsewhere (#1237)
- Start and follow local Conductor workspaces (#1236)
- Apply fixes and show each change before and after (#1235)
- Update skills for current Claude and GPT models (#1234)

### Changed

- Narrow the linter's public surface (#1278)
- Document the issue-reservation lock protocol (#1275)
- Link source files to their decisions (#1271)
- Consolidate formatter attempts and setup reports (#1274)
- Remove unused exports and checks (#1268)
- Map which scripts ship and how to add one (#1261)
- Share runtime helpers across hooks and skill usage (#1264)
- Share transcript parsing and discovery (#1253)
- Type the registry and generator calls (#1256)
- Share git and gh helpers across review scripts (#1260)
- Centralize branch role resolution (#1254)
- Centralize commit parser contracts (#1252)
- Centralize failed release rollback (#1245)
- Extract Makefile coverage gates into Python (#1249)
- Stream local snapshots (#1247)
- **BREAKING:** Remove sync-release, to-markdown, and update-agents-md (#1241)

### Removed

- Remove the Codex converter aliases `--codexHome`, `--agentsHome`, and `--nonInteractive`. Use `--codex-home`, `--agents-home`, and `--non-interactive`. (#1273)

### Fixed

- **BREAKING:** Simplify legacy install cleanup (#1273)
- Stop browser tabs from erasing each other's choices (#1263)
- Keep stale-lock recovery from deleting a live lock (#1262)
- Harden generated pages with shared HTML helpers (#1255)
- Refuse publish when prepare did not succeed (#1251)
- Clarify agent instructions and handle omitted hook mode (#1243)
- Isolate Bats fixtures from global Git signing (#1246)
- Make review ledger writes crash-safe (#1248)

## [1.1.1] - 2026-11-18

### Added

- Attach before and after screenshots to PRs (#1232)

### Changed

- Add agent prompts to install or upgrade both hosts (#1231)

## [1.1.0] - 2026-11-17

### Added

- Add outline and import-graph helper (#1229)
- Flag test-only hooks and absence tests (#1227)
- Add a fixes-first visual page (#1226)
- Check dependency direction (#1225)
- Lead reports with ordered fixes (#1222)
- Expand /trackbed commands in new Conductor chats (#1221)
- Commit and push review-reply fixes under --auto (#1218)
- Scope the queue to the current repository (#1216)
- Group refactor special cases by the requirement they serve (#1217)
- Add decision documents for recording choices (#1211)
- Flag bolted-on features in cleanup review (#1194)
- Lead issue-to-pr and plan-to-pr reports with what needs you (#1193)
- Add an eval suite for decision requests (#1192)
- Run one extra fix cycle before asking the user (#1191)
- Count decision requests in workflow runs (#1190)
- Hand back review stops as ready decision requests (#1189)
- Add skill usage guides, concepts, and troubleshooting (#1188)
- Ask about base drift only when it can affect the PR (#1187)
- Ask implementation questions as one decision request (#1186)
- Add --all to linear:next to check the full backlog (#1185)
- Show workflow stops as decision requests (#1184)

### Changed

- Share one finding lifecycle and protected report list (#1219)
- Share bounded subprocess policy (#1215)
- Share one archive validator across plan consumers (#1214)

### Fixed

- Validate skill-to-suite coverage mappings (#1224)
- Clarify shape-up's stop for a mismatched checkout (#1220)
- Avoid duplicate formatter runs and add format command (#1205)
- Preserve packaged shell execution across hosts (#1213)
- Judge comments by what would make them change (#1207)
- Repair converted prompts and ownership diagnostics (#1210)
- Align component metadata and registry validation (#1212)
- Align required checks and local verification (#1208)
- Preserve complete branch issue identifiers (#1206)
- Detect legacy installs and refresh maintainer maps (#1204)
- Enforce portable Bats assertion failures (#1202)
- Guard comments and compound commits (#1201)
- Preserve work during review rewrites (#1203)
- Enforce installed resource boundaries in the fast gate (#1199)
- Preserve record and checkpoint errors (#1198)
- Preserve repository scope from any directory (#1200)
- Make ledger saves retryable (#1196)
- Retain recovery causes and reconcile shipped history (#1197)
- Correct static scan discovery, expiry and cleanup (#1195)

## [1.0.1] - 2026-11-12

### Added

- Add an opt-in --visual HTML page beside reports (#1181)

### Fixed

- Keep skills working when gh-stack is older than v0.3.0 (#1182)

## [1.0.0] - 2026-11-10

### Added

- Add a documentation site deployed with each release (#1175)
- Add retry-safety rules and UPPER_SNAKE codes (#1174)
- Add shape-up skill to get an open PR ready to merge (#1173)
- Add read-only suggest-next skill (#1171)
- Re-sync AI-writing catalog and guard humanize facts (#1170)
- Add decision and migration guardrails (#1169)
- Write Related links as native Linear relations (#1164)
- Honor linear:next launch confirmation for To-do issues (#1166)
- Show citations, evidence gaps, and new endpoints (#1160)
- Check rollback, failure signals, and cost in specs (#1151)
- Record escalations, disputes, and deferrals (#1158)
- Gate deepening work and check issue blockers (#1156)
- Add an opt-in false-compromise read (#1154)
- Read STRATEGY.md through one shared reader (#1148)
- Wait for approval and read plans as input (#1143)
- Calibrate caveats and claims (#1140)
- Document MarkItDown 0.1.9 endpoint and stdin (#1141)
- Vary hedging lead-ins in comments (#1137)
- Keep the audit's severity in every issue (#1133)
- Lead with a verdict and keep costly omissions (#1135)
- Require file boundaries and caveat remedies (#1129)
- Trace implicit state machines (#1128)
- Compare GitHub directory sources (#1122)
- Add CSRF, security-header, and leak rules (#1123)
- Draft Design It Twice blind and verify the pick (#1121)
- Check commits for secrets and stray files (#1120)
- Add merge-safety checks to multi-PR plans (#1118)
- Adopt upstream fixes for QA, browse, debug, setup (#1091)
- Add a report of PRs waiting on your review (#1085)
- **BREAKING:** Finish the trackbed rename for settings, identifiers, and the source folder (#1083)
- **BREAKING:** Namespace skills and agents through the trackbed plugin (#1081)
- Require evidence and isolate adversarial reviews (#1080)
- Make web source hashes reproducible (#1079)
- Check each upstream once across skills (#1078)
- Add cold readers and evidence-based finding disputes (#1077)
- Let the model write ADRs and announce each write (#1075)
- Add opt-in cross-provider review (#1074)
- Detect GitHub changes from commit history (#1070)

### Changed

- **BREAKING:** Remove the check-slop skill (#1177)
- Link the live documentation site and record its Vercel settings (#1176)
- Record each cold-reader isolation probe run (#1150)
- Say where this repository's Linear issues live (#1084)
- Repoint Compound sources to upstream root (#1069)

### Fixed

- Count only the current request as a direct invocation (#1172)
- Fix env writes and let the model offer wizards (#1167)
- Reword copied lines and declare api-design's source (#1165)
- Keep guard flags and coarse commits buildable (#1168)
- Read compound pulse reports from docs_root (#1162)
- Align siw:init strategy rules and routing advice (#1163)
- Reword dispute rules and declare ce-resolve-pr-feedback (#1161)
- Check gh-stack outcomes instead of exit codes (#1159)
- Repoint moved sources and correct their rationales (#1155)
- Make reports accessible and evidence-only (#1157)
- List a full page of commits by default (#1149)
- Correct refactor and forward-progress rationales (#1152)
- Name deciders only from the user or a linked record (#1147)
- Keep docs-page hashes stable across deploys (#1146)
- Keep note dates and route enforceable lessons (#1144)
- Match reworded records by similarity (#1145)
- Keep shared diagram pages visible without scripts (#1142)
- Continue after the nested clarify rewrite (#1138)
- Weigh deleted files by use, not size (#1139)
- Render the Run History template table (#1132)
- Verify cited pointers and stop listing skills (#1136)
- Checkpoint fully committed --continue runs (#1134)
- Confirm before gh-stack rewrites other workspaces (#1131)
- Skip deleted file bodies (#1130)
- Restore the dropped slice revert gates (#1126)
- Match gh-stack v0.3 and require v0.3.0 (#1127)
- Use the workspace's own server for visual review (#1125)
- Keep new checks from passing without a fix (#1124)
- Note the secret check blind spots (#1117)
- Require repository evidence for controls (#1115)
- Make every cold reader ignore instruction files Codex loads (#1116)
- End dropped HTML regions at their closing tag (#1114)
- Harden issue implementation and context recovery (#1107)
- Follow the generated PR plan contract (#1113)
- Lint the dev-server scripts' source manifest (#1105)
- Close github-review conversation and submit gaps (#1106)
- Commit fixes and flag pre-existing failures (#1110)
- Resume issue-define from comments and open assumptions (#1111)
- Find the real ADR log and gate unrequested writes (#1112)
- Clarify Rule of 500, allow empty scans (#1108)
- Correct outdated gh-stack recipe details (#1109)
- Add posting guards to github-review-reply (#1103)
- Stop secret-check leaks and align hardening rules (#1104)
- `/kramme:text:clarify --humanize` now ships the MIT notice for the text its AI-writing pattern catalog retains from `blader/humanizer`, and credits humanizer as a copied source instead of an inspiration. (#1099)
- Disambiguate gh-stack command targets (#1102)
- Match PR templates in any case and close description gaps (#1101)
- Fetch every unresolved GitHub review thread (#1100)
- Locate GitHub review threads correctly (#1098)
- Limit the cold reader to read-only file tools (#1097)
- Guard stack rewrites and enforce atomic pushes (#1096)
- Check intake and detect Conductor workspaces (#1095)
- Keep manual-only skills out of implicit selection (#1073)
- Keep long reviews alive past host time limits (#1072)
- Repoint dead source links to live upstream paths (#1071)

## [0.91.0] - 2026-11-02

### Added

- **BREAKING:** Run shipping skills unattended by default (#1064)
- Add --for planned-change mode (#1061)
- Review stacks and narrow re-reviews (#1059)
- Add a skill that turns agent mistakes into checks (#1057)
- Add a post-prototype PRD skill (#1056)
- Add an agentic coding practice audit (#1055)
- Add OpenAI organization credit pools (#1051)
- Check name collisions when writing and auditing (#1050)
- Record plugin versions and flag capture gaps (#1043)

### Changed

- Restructure and move deep reference to docs (#1049)

### Fixed

- Qualify skill name and retry rate-limited launches (#1063)
- Make inline feedback clear before the ask (#1060)
- Run the cold read in non-interactive runs (#1062)
- Review agents can no longer write files through the file-editing tools on Claude Code. Every agent except `kramme:design-iterator` now declares `disallowedTools: Write, Edit, NotebookEdit`, so the host enforces the read-only rule that reviewers previously followed only from their instructions. Bash, Codex agent skills, and Team Mode teammates still rely on the written rule and the before/after working-tree check. `kramme:cleanup-reviewer` no longer applies simplifications when it is the only agent on a change; it reports them as recommendations, and `/kramme:code:refactor-pass` applies behavior-preserving simplifications. `kramme:convention-drift-reviewer`, `kramme:codebase-pattern-reviewer`, `kramme:copy-reviewer`, and `kramme:overengineering-reviewer` gain the written read-only rule. Five agent descriptions now focus on when to use the agent: `kramme:deslop-reviewer` and `kramme:product-reviewer` gain when-to-use and not-for clauses, `kramme:overengineering-reviewer` and `kramme:convention-drift-reviewer` drop internal mode detail, and `kramme:copy-reviewer` no longer claims to remove text it only flags. (#1058)
- Default next selection to unstarted issues (#1053)
- Clarify updates for local plugin installs (#1054)
- Resolve delta-round commit bases locally (#1052)

## [0.90.0] - 2026-10-28

### Added

- **BREAKING:** Rename select-next to next and start issues in cloud (#1047)
- Add plugin update notices (#1045)
- Review stacked Pull Requests one layer at a time (#1041)
- Resume interrupted code and GitHub reviews (#1039)
- Submit reviews only on a named confirmation (#1038)
- Apply subagent model policy to codebase audits (#1035)
- Run preflight checks in one read-only helper (#1034)
- Add sibling worktree sources and a launch sheet (#1032)
- Resume interrupted audit fan-outs (#1033)
- Add live Claude evals with credit failover (#1024)
- Add shared breakdown-ready report schema (#1028)
- Cache verify:run discovery between runs (#1027)
- Run github-review's reviewers in parallel by default (#1025)
- Add skill invocation-graph check (#1023)
- Add --all-open batch mode to pr:rebase (#1022)
- Delegate plan drafting in bounded batches (#1016)
- Add per-skill cost report from transcripts (#1018)
- Report plugin cache and version state (#1011)
- Add ranked refactor opportunity audits (#1003)
- Reconcile completed plans from merged PRs (#1005)
- Batch findings issue-definition handoffs (#997)
- Share model policy with non-review roles (#999)
- Record host platform and scan Codex sessions (#998)

### Changed

- Shorten orchestration descriptions (#1046)
- **Breaking:** Rename `/kramme:workflow-artifacts:cleanup` to `/kramme:workflow:cleanup-artifacts`. Existing prompts and automation must migrate to the new command; `--auto`, `--siw`, and the cleanup safety gates are unchanged. (#1042)
- Propose a monthly skill improvement review (#1044)
- **BREAKING:** Merge plan-split into breakdown-findings as --split (#1040)
- Share intake rules across both breakdown skills (#1037)
- Ship through the shared PR shipping contract (#1036)
- **BREAKING:** Merge humanize into clarify as --humanize mode (#1031)
- Extract a shared PR shipping contract (#1029)
- **BREAKING:** Move forward-progress into a shared reference (#1030)
- **BREAKING:** Remove local issue definition workflow (#1017)
- Gate cold reads for small changes (#1021)
- **BREAKING:** Merge weakness audit into refactor opportunities (#1020)
- Skip the rebuild for one-commit plans (#1013)
- **BREAKING:** Fold verify:before-completion into verify:run (#1012)
- **BREAKING:** Merge solution refresh into note mode (#1008)
- **BREAKING:** Remove the portless setup skill (#1006)
- **BREAKING:** Merge spec audit fixes into apply mode (#1002)
- **BREAKING:** Merge diagrams and onboarding into explain (#1001)
- Propose a lower model default for review filters (#994)
- Record guarded child-skill invocation exceptions (#996)
- Record overdue singleton-domain review (#995)

### Fixed

- Apply shared commit conventions to delegated commits (#1026)
- Let review workflows invoke their child skills (#1019)
- Guard review-convergence child skill hand-offs (#1014)
- Let plan-to-pr invoke work-from-plan (#1015)
- Pin rebase push leases before rewriting (#1010)
- Update PR metadata through REST (#1009)
- Respect repository commit conventions (#1007)
- Honor user-run workflow boundaries (#1004)
- Expose agent instruction updates as a user command (#1000)

## [0.89.0] - 2026-10-20

### Added

- Add draft comment clarity checks (#992)
- **BREAKING:** Route review convergence depth by the risk floor (#991)
- Audit linked Linear issues in GitHub PR reviews (#990)
- Add --parallel to GitHub PR review (#989)
- Add module-depth guidance across skills (#988)
- Put the problem before the ask in comments (#983)

### Changed

- **BREAKING:** Merge SIW product audit into spec audit (#987)
- **BREAKING:** Merge PR description verification into generate-description (#984)
- **BREAKING:** Merge SIW removal into workflow artifact cleanup (#985)
- **BREAKING:** Merge SIW discovery into the discovery interview (#986)
- **BREAKING:** Remove code performance skill (#982)
- **BREAKING:** Merge UX review into product review (#981)

## [0.88.0] - 2026-10-13

### Added

- `/kramme:pr:generate-description` now includes a section only when it carries information for the PR. Summary and Test plan are always present; Changes, Breaking changes, How it works, Rollout, Review notes, and Screenshots / Videos appear when they apply. This replaces the fixed template, the Changes made / Things I didn't touch / Potential concerns block, and "None" sections. Large or batched PRs group changes by theme and sample the test plan instead of listing everything. A new readability pass edits each draft with the plain-language rubric now shared with `/kramme:text:clarify`, then has a fresh agent read only the title and body and flag unclear terms, hard sentences, and missing context. `/kramme:pr:verify-description` recognizes both the new and the old section names. (#979)
- Make draft comments clear without context (#977)
- Resolve repository workbench branches (#968)
- **BREAKING:** Default issue-to-pr to two review cycles (#967)
- Flag conflicting issues in backlog-refine (#963)

### Changed

- **BREAKING:** Remove standalone prototype skill (#975)
- **BREAKING:** Remove CI pipeline design skill (#974)
- **BREAKING:** Remove six low-use skills (#973)
- **BREAKING:** Retire standalone session search (#972)
- **Breaking:** Remove `/kramme:visual:demo-reel` and the Pull Request visual-evidence path it powered. `/kramme:pr:generate-description` no longer accepts `--visual`, `--for-pr-create`, or `--start-if-easy`, and `/kramme:pr:create` no longer probes `gh pr create --attach`, starts a local environment, captures screenshots or video, or attaches them; both emit only a Screenshots/Videos placeholder, and only for changes with visible UI. Screenshot and recording requests remain ordinary agent requests, and `/kramme:browse` and `/kramme:qa` still capture browser evidence, but no dedicated replacement preserves tiered capture, the secret preflight, or bounded environment startup. Earlier captures under `.context/demo-reels/` stay registered for `/kramme:workflow:cleanup-artifacts`. (#970)
- **Breaking:** Remove `/kramme:session:context-setup`; `work-from-plan`, `plan-to-pr`, and Linear issue implementation retain a shared preparation checklist and focused context loading, while `forward-progress` covers context recovery that preserves valid work. The dedicated setup ritual, markers, and mandatory rules-file repair gate are retired. (#969)
- Move issue-to-pr preflight into a tested script (#965)
- Share cross-skill files at plugin level (#966)

### Fixed

- `/kramme:pr:generate-description` now finds repository PR templates when the agent's shell is zsh. The lookup looped over a variable named `path`, which zsh ties to `PATH`, so every later command in the lookup failed and it reported no template. (#979)
- Accept disclaimed sources in readiness evidence (#978)
- Honor no-cleanup in execution plans (#976)
- Parse heredocs and redirections like the shell (#964)

## [0.87.0] - 2026-09-30

### Added

- Add --rebase flag to fix-ci (#961)
- Accept --rebase flag in pr:create (#960)
- Add fast/full tiers and same-tree run reuse (#959)
- Require issue-define issues to fit one PR (#958)
- Apply upstream source updates across skills (#956)
- Add PR risk triage skill (#955)

### Fixed

- Run gates inline on Codex (#957)

## [0.86.0] - 2026-09-27

### Added

- Name the stock generated looks in frontend prompts (#938)
- Report every finding and let callers filter (#939)

### Changed

- **Breaking:** Remove the `noninteractive-git` and `context-links` hooks and the `/kramme:hooks:configure-links` skill. Git commands that open an interactive editor, such as `git commit` without a message or `git rebase -i`, are no longer blocked before they run, and PR and Linear issue links are no longer shown at the end of messages. A leftover `context-links.config` file under `${XDG_CONFIG_HOME:-$HOME/.config}/kramme-cc-workflow/` is no longer read and can be deleted, and `noninteractive-git` or `context-links` entries in the hook toggle state have no effect. (#952)
- Fold retired epilogue sections out of references (#950)
- Move report thresholds into the orchestrator (#940)

### Fixed

- Move product reviewer threshold to orchestrators (#951)
- Replace finding quotas with coverage rules (#946)
- Reconcile interview round rules with owning skills (#947)
- Move copy/convention thresholds to orchestrators (#949)
- Rename Red Flags check to Regeneration Triggers (#948)
- State workflow rules with reasons, not pressure (#944)
- Resolve conflicting caps and examples (#945)
- Harden Linear tool guard and allow run status notes (#942)
- Calibrate code-review reviewer agent prompts (#943)
- Drop Red Flags framing and close epilogue lint hole (#941)

## [0.85.0] - 2026-09-22

### Added

- Keep review subagents on the orchestrator model (#936)

## [0.84.0] - 2026-09-20

### Added

- Delegate the started-state write to issue-implement (#933)

### Changed

- **Breaking:** Merge the `kramme:injection-reviewer`, `kramme:auth-reviewer`, `kramme:data-reviewer`, and `kramme:logic-reviewer` agents into `kramme:security-reviewer`, and the `kramme:lean-reviewer`, `kramme:code-simplifier`, and `kramme:removal-planner` agents into `kramme:cleanup-reviewer`. `/kramme:pr:code-review` aspect tokens are unchanged; `security` now launches one agent with four lenses, and `lean`, `removal`, `refactor`, and `simplify` share one cleanup invocation that labels every finding with its dimension. Prompts and automation that name the seven removed agents must migrate to the two replacements. (#934)

## [0.83.0] - 2026-09-19

### Added

- Batch convergence fixes and scope reruns to what changed (#931)
- **BREAKING:** Default issue-to-pr to three review cycles via --cycles (#930)

## [0.82.0] - 2026-09-16

### Added

- Add reviewer model defaults and overrides (#928)

### Fixed

- Allow guarded rebase delegation from fix-ci (#927)

## [0.80.0] - 2026-09-12

### Added

- Ship Codex support as one native Codex plugin (#920)

## [0.79.0] - 2026-09-11

### Added

- Record shared helper ownership (#916)
- Separate backlog readiness from startability (#902)
- Attach visual evidence during PR creation (#890)
- Append dirty work to safe remote branches (#889)
- Separate product and spec audit responsibilities (#888)

### Changed

- **Breaking:** Remove `/kramme:code:incremental` after no recorded use during instrumented history. Use ordinary implementation requests for small verified slices and `/kramme:code:refactor-pass` for narrow behavior-preserving cleanup. No dedicated replacement preserves the former structural-refactor interview, Decision Document, and tiny-commit planning workflow. (#886)
- Clarify onboarding and verification guidance (#914)
- Type validated text contracts (#910)
- Make publication state explicit (#908)
- Reuse inventory discovery and reads (#904)
- Map transaction responsibilities (#903)
- Remove redundant epilogue sections (#900)
- Add UX, DX, and AX guidance (#899)
- **Breaking:** Remove `/kramme:test:tdd`; `/kramme:debug:triage-to-issue` now owns RED-GREEN and Prove-It planning for bug tickets, while direct test-first implementation follows repository conventions without a dedicated command. (#887)

### Fixed

- Safely prune stale managed helper files (#917)
- Normalize structured question policy (#915)
- Restore strict browser asset type checking (#913)
- Count physical transcripts once (#911)
- Install shared helpers without hooks (#909)
- Require evidence for review completion (#907)
- Normalize invocation metadata booleans (#905)
- Sequence cleanup after deletion outcomes (#901)
- Protect current workflow report and plan names (#896)
- Invalidate findings after commit drift (#897)
- Enforce production-only Node thresholds (#898)
- Validate options before plugin loading (#895)
- Protect aliased Conductor workspaces (#894)
- Stop deleting refs and absorbing staged work (#891)
- Preserve formatter selection and diagnostics (#892)
- Accept exact checkpoint scope subsets (#893)

## [0.78.0] - 2026-08-31

### Added

- Offer rebase choice before fixing CI (#883)
- **Breaking:** Remove `/kramme:code:source-driven`; use `/kramme:code:migrate` for version migrations, `/kramme:research` for bounded cited research artifacts, and host source tools for ordinary source-backed implementation. (#884)
- Preserve proven implementation progress (#881)
- Add optional CI stabilization (#878)
- **Breaking:** Remove `/kramme:launch:announce` and `/kramme:launch:rollout`; launch-copy drafting and rollout planning remain available as ordinary agent requests, but no dedicated replacement preserves staged execution, monitoring and rollback gates, temporary-control cleanup, or rollout-owned Product Pulse handoff production. (#877)
- Resume interrupted PR implementations (#874)
- Switch Conductor branches automatically (#872)
- Enable automatic issue-definition routing (#871)
- Distinguish completed and canceled backlog work (#869)
- Select agent-ready parallel issues (#868)
- Report install transaction health (#865)
- Add doctor diagnostics (#864)
- Add deterministic state validation (#859)
- Add cross-provider adversarial review (#856)
- Rename Conductor workspaces for issues (#853)
- Add deterministic UI slop checker (#850)
- Add sibling bug analysis (#852)
- Safely fast-forward existing remotes (#849)
- Add skill effectiveness analysis (#847)
- Add NUL diff output (#843)
- Add behavior documentation workflow (#842)

### Changed

- Internalize source grounding (#882)
- **Breaking:** Remove hidden `kramme:pr:complete-work` after moving archived-plan completion, review convergence, verification, and optional shipping into `/kramme:code:plan-to-pr`; the user-facing plan-to-PR route is unchanged. (#880)
- Move completion runtime into plan-to-pr (#876)
- Document runtime safety boundaries (#867)
- **BREAKING:** Move implementation workflows to Linear (#858)
- Standardize NUL diff collection (#857)
- Consume NUL diff fields directly (#855)
- Shorten routing descriptions (#854)
- Deduplicate safety epilogues (#851)
- Split phase guidance (#848)
- Disclose rollout templates on demand (#846)
- Centralize review workflow guidance (#845)
- Shorten workspace safety contract (#844)

### Fixed

- Enable guarded child delegation (#879)
- Isolate and restore findings state (#875)
- Preserve unresolved handoffs (#873)
- Keep pending reviews inline-only (#866)
- Keep CLI help dependency-light (#863)
- Fail closed at recursion bounds (#862)
- Surface install-state recovery (#861)

## [0.77.0] - 2026-08-24

### Added

- Add diff comments to review skills (#840)
- Read Conductor diff comments (#839)
- Project findings into Conductor comments (#838)
- Respect Conductor workspace boundaries (#834)
- Add reviewer handoff summaries (#833)
- Report Conductor workspace context (#832)
- Expose review rounds and fix issue-to-pr handoff (#830)

### Fixed

- Degrade browser workflows in cloud (#837)
- Handle Conductor workspace scope (#836)
- Recover matching remote branches safely (#835)
- Honor Conductor default branch (#831)

## [0.76.0] - 2026-08-24

### Added

- Derive requirements and configure rounds (#828)
- Modernize issue-define Linear writes and prompts (#827)
- Add backlog-refine skill targeting agent-ready issues (#825)

### Fixed

- Preserve executable helper modes (#826)

## [0.75.0] - 2026-08-21

### Added

- Add release documentation synchronization (#823)
- Add shared review convergence (#822)
- Refresh drifted detached plans (#821)
- Add repository posture audit (#820)
- Move issues to started state (#819)
- Simplify description introductions (#818)
- Break reviewed findings into issues (#817)
- Add demand validation skill (#815)
- Add overengineering review gate (#814)
- Strengthen observation and add product pulse handoff (#813)
- Add durable baseline artifact persistence gate (#810)
- Add database expand/migrate/contract pattern (#812)
- **Breaking:** Remove `/kramme:changelog:generate`; daily and weekly merge summaries and plugin release-note queries no longer have a dedicated skill. (#808)
- Add issue-intent gut check gate (#805)

### Changed

- Add supply-chain and privacy-lifecycle guidance (#811)
- Recommend Claude and Codex auto modes (#806)

### Fixed

- Preserve Codex runtime dependencies (#816)
- Preserve experiment outcomes (#809)
- Repair source manifest provenance (#807)

## [0.74.0] - 2026-08-18

### Added

- Give gut-check full file coverage and a history lens (#803)
- Add gut-check review skill for branch oddities (#802)

## [0.73.0] - 2026-08-17

### Added

- Make review agents read-only and detect tree mutation (#800)
- Flag provider, wiring, and build-time tests (#799)
- Report improvements to existing skills (#797)
- Add prompt footprint warning budgets (#796)
- Favor outcome contracts over fixed steps (#795)
- Add PR-to-issue review skill (#793)
- Require scope closure evidence (#792)
- Add evidence-based test suite auditing (#790)

### Changed

- Delegate diff prep to shared helper (#798)

### Fixed

- Repoint manifests at live URLs and set baselines (#794)
- Classify attachments before plan sets (#791)
- Validate gh-stack membership output (#789)
- Write report before draft creation (#788)

## [0.72.0] - 2026-08-10

### Added

- Add repository agent config audit (#784)
- Prioritize architecture review hot spots (#783)
- Add routing-distinctness check for skill descriptions (#780)
- Add coarse commit recreation mode (#767)
- Add in-progress lifecycle state (#766)
- Add generated component catalog (#758)

### Changed

- Document the agent autonomy model (#785)
- Make AGENTS.md the canonical instruction source (#782)
- Reaffirm the committed eval cap with tested evidence (#781)
- Decode commit contexts in one pass with named failures (#778)
- Split command-safety parser into per-mode modules (#777)
- Separate Codex substitution and repair passes (#775)
- Pair publication hashes with their issue paths (#773)
- Simplify asset sync and image-gen errors (#769)
- Align path detection contracts (#763)
- Consolidate JSON/assignment helpers (#762)
- Express install orchestration as named phases (#757)

### Fixed

- Remove stale Python coverage floor (#786)
- Gate --loop termination on independent verification (#779)
- Close xargs option gaps in git command safety gates (#776)
- Report malformed registries without tracebacks (#772)
- Centralize paths and surface usage errors (#771)
- Enforce repository scratch boundaries (#770)
- Harden JSON output and formatter status reporting (#768)
- Guard empty Git prefix arrays in Bash 3.2 (#764)

## [0.71.0] - 2026-08-05

### Added

- Add overengineering review workflow (#752)
- **Breaking:** Expand `/kramme:setup --json` required-runtime reporting: Bash, `jq`, Python, and Node now appear in `required`; Python and Node can report `outdated` or `error`; and `jq` and Node no longer appear in `recommended`. Consumers must locate tools by `name` instead of assuming group membership and treat every non-`ok` required status as blocking. (#751)
- Add guarded pending reviews (#747)

### Changed

- Credit all sources of inspiration (#746)

### Fixed

- Make generated plans independently executable (#754)
- Install and rewrite shared scripts (#750)
- Align global option parsing across hooks (#748)

## [0.70.0] - 2026-08-03

### Added

- **Breaking:** Replace `/kramme:code:cleanup-ai` with `/kramme:code:refactor-pass`. Existing prompts and automation must remove `--auto`; no-argument calls use the canonical branch review scope, while former base-branch arguments must become explicit file or directory scopes. The replacement verifies and checkpoints scoped uncommitted input, then commits each simplification separately. (#744)
- Guard automatic history rewrites (#743)
- Accept standalone plan attachments (#742)
- Allow five issue-to-PR review cycles (#740)
- Add prose clarification skill (#739)
- Parameterize launch policy and decision gates (#738)

### Changed

- Define stats output contract (#737)
- Use precise evidence-state language (#735)

### Fixed

- Preserve spec sync routing after extraction (#736)

## [0.69.0] - 2026-07-30

### Added

- Add content-aware source baselines (#730)
- Add GitHub stacked PR workflows (#727)
- Add outside-view codebase ratings (#724)
- Add issue and plan PR orchestration (#719)
- Breaking: Replaced `/kramme:visual:diff-review [branch|commit|PR#|range]` with `/kramme:pr:walkthrough --report [branch|commit|PR#|range]`. (#721)
- Bound input and surface diagnostics (#710)
- Add canonical file synchronization (#704)

### Changed

- Reuse shared timeout helper (#732)
- Reduce parser startup overhead (#728)
- Share shell helpers (#726)
- Define catalog shape policy (#725)
- Consolidate interview workflows (#723)
- **Breaking:** Replace `/kramme:pr:update-split-plans` with `/kramme:code:breakdown-findings --reconcile`. Existing prompts and automation must migrate to the replacement command; plan paths, `--all`, `--worktree`, `--source`, `--base`, and `--auto` remain available in reconcile mode. Former no-scope calls must add `--all` to preserve the removed command's active-plan-only default; zero-scope reconcile retains `kramme:code:breakdown-findings`'s all-indexed behavior. (#722)
- Fold rewrite mode into refactor pass (#720)
- Fold greenfield policy into AGENTS.md skill (#718)
- Consolidate review entry points (#716)
- Fold autoreview into code review (#717)
- Extract workflow contracts (#713)
- Document package responsibilities (#711)
- Restructure README for readability and add development guide (#709)
- Extract install transaction lifecycle (#706)
- Document command parser contracts (#705)

### Fixed

- Isolate SkillSpector dependencies (#733)
- **Breaking:** Rename `/kramme:siw:spec-audit:auto-fix` to `/kramme:siw:apply-spec-audit-fixes` and `/kramme:docs:out-of-scope` to `/kramme:docs:track-rejected-enhancements`. Existing prompts and automation must migrate to the replacement commands; arguments and behavior are unchanged. (#731)
- Canonicalize recovery backup paths (#729)
- Harden automatic PR creation (#715)
- Inspect git commit selections (#702)
- Harden transcript extraction (#700)
- Resolve browser-facing framework ports (#699)
- Harden artifact validation (#698)

## [0.68.0] - 2026-07-26

### Added

- Add issue-to-PR workflow (#690)
- Flag overengineering (#687)
- Complete manual finding lifecycle (#685)
- Add convention drift review (#681)
- Enforce synchronized contract inventory (#679)
- Validate skill frontmatter types in linter and converter (#667)
- Make team-mode lead the sole shared-state writer (#666)
- Gate dead-code removal approval on confidence (#662)
- Add Wayfinder planning skill (#660)
- Add disposable prototype skill (#659)
- Add kramme:research primary-source skill (#658)

### Changed

- Remove dead skill contract exports (#696)
- Enforce strict JavaScript data contracts (#686)
- Share fail-closed parser wrapper (#682)
- Consolidate skill group lifecycle (#678)
- Expose parser boundaries safely (#676)
- Stream transcript extraction (#674)
- Centralize artifact registry (#671)
- Clarify repository guidance (#668)
- Add lifecycle phase table and wayfinder guidance (#661)
- Add wide-refactor sequencing (#657)
- Add Fowler smell baseline (#656)
- Refresh Pocock source baselines (#655)

### Fixed

- Close transactional install races (#695)
- Unify safety command-prefix parsing (#694)
- Gate issue publication with atomic receipts (#693)
- Enforce self-contained resource references (#692)
- Preserve index and include work in auto mode (#689)
- Keep generated changelogs Prettier-clean (#688)
- Make Codex installs transactional (#683)
- Reserve issue IDs atomically (#680)
- Reject malformed configuration objects (#677)
- Translate agent guidance for Codex (#675)
- Centralize safe diff decoding (#673)
- Preserve formatter fallback order (#672)
- Make rollback state-exact (#665)
- Parse ANSI-C quoted shell payloads (#664)
- Surface filesystem read failures (#663)

## [0.67.0] - 2026-07-08

### Added

- Support multi-source planning (#652)

### Changed

- Tighten manual finding handling (#651)
- Record Codex usage decision (#649)
- Add usage portrait (#648)
- Record audience model (#647)
- Record skill quality QA regime (#646)

## [0.66.0] - 2026-07-06

### Added

- Add kramme:discovery:strategic-inquiry (#641)
- Sync README agents and hooks (#635)
- Add lean cleanup reviewer (#617)

### Changed

- Extract shared rubric (#644)
- Split init and discovery references (#642)
- Clarify review and test docs (#631)
- Tighten SIW and rewrite guidance (#630)
- Clean component metadata nits (#629)
- Add artifact readiness gates (#627)
- Refresh external source guidance (#626)
- Clarify release contract guidance (#625)
- Refresh external skill baselines (#624)
- Tighten review and testing guidance (#623)
- Add host adapter contract (#618)
- Share git command parser helpers (#614)
- Canonicalize UI relevance scope (#612)
- Consolidate git parser source (#608)
- Modularize linter (#604)
- Isolate local hook state (#600)

### Fixed

- Abort on changelog history failures (#633)
- Load lint wrapper package (#632)
- Update compound engineering source URLs (#621)
- Correct compound engineering source links (#622)
- Harden rm-rf command parsing (#619)
- Bound rm parsing across lines and quotes (#616)
- Gate project formatter overrides (#615)
- Preserve first-release spacing (#609)
- Package skill usage runtime (#607)
- Bound external command execution (#605)
- Detect shell payload bypasses (#602)
- Harden experiment worktree cleanup (#601)

## [0.65.0] - 2026-07-01

### Added

- Generate README skill rows (#573)
- Add prediction command eval mode (#572)
- Gate duplicate Linear issue content (#565)

### Changed

- Reuse previous review artifacts (#598)
- Split auto and force-push modes (#597)
- Share skill schema definitions (#596)
- Strengthen plan quality gates (#595)
- Make team audits default (#594)
- Clarify skill source edit paths (#593)
- Split Codex output helpers (#592)
- Add repository contributor maps (#588)
- Tighten skill tooling surfaces (#587)
- Extract shared git parser (#583)
- Extract reference guidance (#581)
- Extract workflow references (#582)
- Extract bulky skill references (#579)
- Link source comments (#576)
- Omit local test caveats (#575)
- Reduce long skill footprints (#571)
- Split writer modules (#569)
- Harden Linear reference rewrites (#568)
- Synchronize issue-state contract (#567)
- Map referenced issue context (#566)
- Extract close workflow references (#563)
- Clarify Linear MCP operations (#561)
- Support contract specs in workflows (#559)
- Extract issue review flow reference (#555)
- Align main spec ambiguity handling (#556)
- Share wrapper token parsing (#554)
- Extract discovery references (#552)

### Fixed

- Verify generated release state (#589)
- Block alias-hidden git commands (#586)
- Normalize quoted skill booleans (#585)
- Accept explicit semantic versions (#580)
- Preserve managed skill installs (#577)
- Harden Codex install parsing (#574)
- Expose auto-resolution readiness (#564)
- Preserve Codex config on MCP install (#562)
- Fail closed without jq (#560)
- Stage Codex installs transactionally (#558)
- Detect rm -rf after substitutions (#557)
- Avoid eval in diff collection (#553)

## [0.64.0] - 2026-06-23

### Added

- Enforce required file contracts (#547)
- Add codebase weakness audit (#546)
- Report long-skill warnings (#538)
- Add codebase pattern review (#535)
- Add local walkthrough generator (#533)
- Add candidate review packets (#531)
- Add skill-review pilot adapter (#530)
- Add answer-option verification prompts (#529)
- Add split plan updater skill (#527)
- Include bot feedback (#523)

### Changed

- Share git command parser (#545)
- Extract spec resolution reference (#543)
- Split converter into modules (#541)
- Honor GitHub PR templates (#540)
- Rename quick create mode to auto (#536)
- Add refactor review mode (#534)
- Document pilot adoption guardrails (#532)
- Clarify reply plan format (#526)
- Prefer requested branch PRs (#524)
- Add reconcile planning workflow (#522)
- Consolidate pipeline fixes in auto mode (#521)
- Keep test plans manual-only (#520)

### Fixed

- Harden safety hooks without jq (#542)
- Validate empty field allowlist (#537)

## [0.63.0] - 2026-06-14

### Added

- Add accepted findings policy (#517)
- Add GitHub PR reviewer skill (#508)
- Add next issue selector skill (#507)

### Changed

- Add Codex support metadata (#516)
- Document SkillSpector scanning (#513)
- Remove wrap-up skill docs (#511)
- Move review posting to reply skill (#510)
- Clarify handoff planning flow (#509)
- Require discovery evidence coverage (#506)
- Default Linear links to Closes (#505)
- Document Linear transfer safeguards (#504)

## [0.62.0] - 2026-06-12

### Added

- Add autoreview skill (#498)
- Add demo reel evidence capture (#477)
- Add work-from-plan adapter (#476)
- Add spec-audit apply mode (#474)
- Add document review skill (#475)
- Add release communication workflows (#473)
- Add measured optimization workflow (#469)
- Add setup and git maintenance helpers (#468)
- Add shared auto URL detection (#467)
- Add safe prior-session search (#466)
- Add product strategy feedback loops (#465)

### Changed

- Clarify Linear transfer retry rules (#502)
- Clarify workflow skill guidance (#501)
- Extract shared base and diff helpers (#493)
- Trim oversized skills into references (#492)
- Centralize direct-update logic in auto-fix (#490)
- Clarify platform-aware instructions (#489)
- Trim oversized PR and QA workflows (#488)
- Normalize ported code skill epilogues (#487)
- Add source reference snapshots (#486)
- Clarify skill namespaces and diff-review scope (#485)
- Harden invocation safety (#483)
- Harden review contracts (#482)
- Make audit retries idempotent (#480)
- Harden PR creation flow (#481)
- Sync shared workflow contracts (#479)
- Tighten deletion safety (#478)
- Add solution note workflows (#472)
- Tighten phase generation gates (#471)
- Add structured review handoffs (#470)
- Codify external adaptation guardrails (#464)

### Fixed

- Harden hook error handling (#499)
- Harden helper script fallbacks (#500)
- Harden destructive workflow safeguards (#484)

- Rename `/kramme:pr:design-pipeline` to `/kramme:ci:design-pipeline` so CI/CD pipeline design no longer appears in PR review namespaces.
- Rename `/kramme:verify-understanding` to `/kramme:learn:verify-understanding` to separate human comprehension checks from code verification skills.
- Clarify that `/kramme:visual:diff-review` produces a visual diff artifact, not an actionable PR/code review workflow.

## [0.61.0] - 2026-06-06

### Added

- Add verify-understanding workflow (#462)
- Add GitHub review reply workflow (#461)
- Add Linear transfer skill (#460)
- Add quick issue creation mode (#459)

### Changed

- Add auto modes to workflow skills (#458)

## [0.60.0] - 2026-06-05

### Added

- Default issue Mode to AUTO and add Mode column to schema (#454)

### Changed

- Tighten PR body guidance (#456)
- Add prompt footprint rubric (#455)
- Delegate plan-split artifacts to breakdown-findings (#453)

- pr:plan-split now delegates `PR_PLAN_*.md` artifact generation to code:breakdown-findings, handing over its slices as pre-clustered themes plus a worktree-based implementation setup that extracts each slice's changes from the branch the skill is run in
- code:breakdown-findings now accepts a pre-clustered handoff (themes mapped one-to-one to plans, no re-clustering) and an optional shared implementation-setup block rendered verbatim into every plan

### Removed

## [0.59.0] - 2026-05-28

### Added

- Add pr:verify-description for body/diff drift checks (#371)

### Changed

- Resolve review findings on kramme:visual:diff-review (#451)
- Resolve review findings on kramme:visual:diagram (#447)
- Resolve review findings on kramme:visual:generate-image (#450)
- Resolve review findings on kramme:visual:project-recap (#449)
- Resolve review findings on kramme:visual:plan-review (#448)
- Resolve review findings on kramme:visual:onboarding (#446)
- Resolve review findings on kramme:product:review (#445)
- Resolve review findings on kramme:browse (#441)
- Resolve review findings on kramme:product:design-critic (#443)
- Resolve review findings on kramme:nx:setup-portless (#442)
- Resolve review findings on kramme:linear:issue-implement (#444)
- Resolve review findings on kramme:linear:issue-define (#440)
- Guard workflow-artifacts:cleanup deletions (#439)
- Resolve review findings on kramme:hooks:toggle (#437)
- Resolve review findings on kramme:docs:adr (#426)
- Resolve review findings on kramme:git:recreate-commits (#436)
- Resolve review findings on kramme:hooks:configure-links (#433)
- Resolve review findings on kramme:launch:rollout (#435)
- Resolve review findings on kramme:changelog:generate (#434)
- Resolve review findings on kramme:git:commit-message (#432)
- Resolve review findings on kramme:git:fixup (#431)
- Resolve review findings on kramme:session:automate-repeats (#430)
- Resolve review findings on kramme:session:context-setup (#429)
- Resolve review findings on kramme:session:wrap-up (#428)
- Resolve review findings on kramme:docs:ubiquitous-language (#427)
- Resolve review findings on kramme:discovery:interview (#425)
- Resolve review findings on kramme:docs:feature-spec (#424)
- Resolve review findings on kramme:docs:update-agents-md (#423)
- Resolve review findings on kramme:text:humanize (#422)
- Resolve review findings on kramme:docs:out-of-scope (#421)
- Resolve review findings on kramme:docs:add-greenfield-policy (#419)
- Resolve review findings on kramme:qa:intake (#418)
- Resolve review findings on kramme:qa (#416)
- Resolve review findings on kramme:verify:before-completion (#415)
- Resolve review findings on kramme:verify:run (#414)
- Resolve review findings on kramme:test:tdd (#417)
- Resolve review findings on kramme:test:generate (#413)
- Resolve review findings on kramme:debug:triage-to-issue (#412)
- Resolve review findings on kramme:debug:investigate (#411)
- Resolve review findings on kramme:code:api-design (#409)
- Resolve review findings on kramme:code:performance (#410)
- Resolve review findings on kramme:code:harden-security (#408)
- Resolve review findings on kramme:code:migrate (#404)
- Resolve review findings on kramme:deps:audit (#405)
- Resolve review findings on kramme:code:agent-readiness (#406)
- Resolve review findings on kramme:code:deprecate (#407)
- Resolve review findings on kramme:code:source-driven (#403)
- Remove kramme:code:frontend-authoring (#402)
- Resolve review findings on kramme:code:cleanup-ai (#401)
- Resolve review findings on kramme:code:refactor-opportunities (#400)
- Resolve review findings on kramme:code:breakdown-findings (#398)
- Resolve review findings on kramme:code:refactor-pass (#399)
- Resolve review findings on kramme:code:rewrite-clean (#397)
- Resolve review findings on kramme:code:incremental (#396)
- Resolve review findings on kramme:pr:resolve-review (#394)
- Resolve review findings on kramme:pr:generate-description (#388)
- Resolve review findings on kramme:pr:design-pipeline (#392)
- Resolve review findings on kramme:pr:code-review (#393)
- Resolve review findings on kramme:pr:ux-review (#389)
- Resolve review findings on kramme:pr:copy-review (#391)
- Resolve review findings on kramme:pr:product-review (#390)
- Resolve review findings on kramme:pr:fix-ci (#385)
- Resolve review findings on kramme:pr:create (#386)
- Resolve review findings on kramme:pr:finalize (#387)
- Resolve review findings on kramme:pr:rebase (#384)
- Resolve review findings on kramme:pr:plan-split (#383)
- Resolve review findings on kramme:siw:implementation-audit (#379)
- Resolve review findings on kramme:siw:product-audit (#381)
- Resolve review findings on siw:spec-audit:auto-fix (#380)
- Resolve review findings on kramme:siw:spec-audit (#382)
- Resolve review findings on kramme:siw:issue-define (#375)
- Resolve review findings on siw:issue-implement (#374)
- Harden siw:generate-phases against review findings (#376)
- Resolve review findings on kramme:siw:breakdown-findings (#373)
- Resolve review findings on kramme:siw:discovery (#372)
- Tighten siw:close and add verify-before-delete gate (#370)
- Harden siw:remove with safety checks and consistent cleanup (#367)
- Resolve review findings on kramme:siw:reset (#365)
- Tighten skill:create interview and add error handling (#364)
- Tighten skill:review resolution and N/A rubric handling (#363)

### Fixed

- Resolve review findings on kramme:docs:to-markdown (#420)
- Resolve review findings on kramme:siw:resolve-audit (#377)
- Harden kramme:siw:init destructive paths (#369)
- Repair siw:continue template paths and clarify role (#368)
- Correct rename order and harden delete in issue-reindex (#366)

- Remove kramme:code:zoom-out orientation skill
- Breaking: Removed `/kramme:code:frontend-authoring` skill.

## [0.58.0] - 2026-05-27

### Fixed

- Restore skill review workflow (#361)

## [0.57.0] - 2026-05-27

### Added

- Add skill usage stats (#355)
- Install converted hook plugin bundle (#353)
- Add repeat automation skill (#352)
- Add skill review workflow (#351)

### Changed

- Make root README canonical (#359)
- Support implementation audit breakdowns (#358)
- Require manual test plans in descriptions (#357)
- Discourage implementation-restating tests (#356)
- Remove OpenCode support (#354)

## [0.56.0] - 2026-05-19

### Added

- Calibrate codebase findings (#349)

### Changed

- Fold team modes into base skills (#344)
- Extract workflow detail references (#340)
- Document data URI option (#341)
- Add argument hints (#339)
- Add context pointer guidance (#338)
- Trim progressive-disclosure docs (#336)
- Avoid GitHub UI duplication (#337)

### Fixed

- Rewrite agent markdown references (#343)

- Breaking: Removed separate team-mode skills (`kramme:pr:code-review:team`, `kramme:pr:resolve-review:team`, `kramme:pr:ux-review:team`, `kramme:siw:issue-implement:team`, `kramme:siw:spec-audit:team`, and `kramme:siw:implementation-audit:team`). Use the base skill with `--team` instead.

## [0.55.0] - 2026-05-15

### Added

- Audit Pocock arch sources, absorb 4-category taxonomy (#332)
- Add research pre-pass (#333)

### Changed

- Gate PR-scoped findings (#334)

## [0.54.0] - 2026-05-02

### Added

- Add auto mode to rebase skill (#330)
- Include PR description as review context and target (#327)
- Add wave/lane labels to breakdown-findings plans (#326)

### Changed

- Scope refactor opportunity scans (#328)
- Reduce file inventory guidance (#325)

## [0.53.0] - 2026-04-28

### Added

- Add plan-split skill, drop reviewer size gate (#315)
- Add source manifests and harden HITL gate (#316)
- Add kramme:docs:out-of-scope rejection KB (#314)
- Add --decision-tree mode for coupled decisions (#313)
- Add conversational QA intake skill (#312)
- Add Design It Twice, Refactor mode, ADR-aware scans (#311)
- Uplift workflow skills with HITL/AUTO + Pocock patterns (#307)
- Add inline-offer pattern and multiline question support (#310)
- Add kramme:debug:triage-to-issue skill (#309)
- Add kramme:code:zoom-out orientation map (#308)
- Add kramme:docs:ubiquitous-language for DDD glossaries (#306)
- Add source audit workflow (#305)
- Adapt Claude tool idioms in Codex skill output (#303)

### Changed

- Extract document creation reference (#321)
- Split implementation audit output steps (#322)
- Split reverse-engineer spec skill references (#323)
- Regularize command names (#319)
- Split issues-reindex skill references (#320)
- Split issue-implement SKILL.md into references (#317)

- Drop GitLab support; plugin is GitHub-only. Removes the GitLab MR detection branch from the `context-links` hook, the `glab` CLI permissions, the `mcp__gitlab__*` MCP permissions, and the `CONTEXT_LINKS_GITLAB_REMOTE_REGEX` config var. Skills, agents, and references now assume GitHub. Downstream users on GitLab installs should clean up their `settings.json` and any local `hooks/context-links.config` entries that referenced these.

## [0.52.0] - 2026-04-23

### Added

- Add deprecate and ADR authoring workflows (#300)
- Add rollout workflow and harden git hooks (#299)
- Add kramme:code:deprecate skill, harden kramme:code:migrate (#298)
- Port Addy rigor into debug:investigate and harden git hook parsing (#297)
- Add kramme:docs:adr skill for authoring ADRs (#296)
- Add design-pipeline skill and harden fix-ci quality gates (#295)
- Add kramme:code:performance skill (#294)
- Port Addy Osmani git/PR rigor into kramme git and pr skills (#293)
- Port Addy rigor into refactor and rewrite skills (#292)
- Add task sizing and parallelization to phase planning (#291)
- Port Addy Osmani code-review conventions into PR skills (#290)
- Add kramme:code:harden-security skill (#289)
- Add kramme:session:context-setup skill (#288)
- Port browse and qa to Addy conventions (#287)
- Add kramme:code:frontend-authoring skill (#286)
- Add kramme:code:api-design skill (#284)
- Add kramme:code:source-driven skill (#285)
- Add kramme:code:incremental skill (#283)
- Add kramme:docs:feature-spec skill (#282)
- Port idea-refine divergent pre-stage to interview skill (#281)
- Add kramme:test:tdd skill (#280)

## [0.51.0] - 2026-04-19

### Added

- Broaden breakdown-findings sources and harden opencode hooks (#277)

### Changed

- Generalize instruction-file guidance (#276)
- Inline shared refs so each skill is self-contained (#274)

### Fixed

- Harden hooks and dedupe skill keyword docs (#275)

## [0.50.0] - 2026-04-18

### Added

- Make draft PRs opt-in via --draft flag (#272)
- Add breakdown-findings skill for decision-ready spec triage (#271)

## [0.49.0] - 2026-04-17

### Added

- Add --after flag to recreate-commits and harden hook parsing (#268)
- Add code:breakdown-findings skill with guarded plan artifacts (#269)
- Add --emphasize flag and fix env unset/clear in hooks (#265)

### Changed

- Add missing flags to skill documentation (#267)
- Constrain code-simplifier to behavior-preserving changes (#264)

### Fixed

- Handle env unset and clear in command parsing (#266)
- Support compound commands and shell wrappers in git commit parsing (#261)

## [0.48.0] - 2026-04-09

### Added

- Harden recreate-commits base branch resolution (#262)

## [0.47.0] - 2026-03-31

### Added

- Add discovery-first workflow handoff (#258)
- Add spec-audit auto-fix skill for mechanical findings (#259)
- Add copy review skills for UI text redundancy analysis (#253)

### Changed

- Strengthen product framing guidance (#255)

### Fixed

- Allow model invocation for skills called from other skills (#256)

## [0.46.0] - 2026-03-22

### Added

- Add --fix, --granular, and --severity flags to PR review skills (#251)

## [0.45.0] - 2026-03-22

### Fixed

- Fetch remote base branch before diff comparison (#249)

## [0.44.0] - 2026-03-19

### Added

- Add --granular flag for atomic decomposition (#244)

### Changed

- Add inline report output options (#246)
- Rename product skills to clarify audit vs review (#245)

### Fixed

- Harden PR base branch resolution (#247)

## [0.43.0] - 2026-03-17

### Added

- Add product design critic skill (#242)
- Add auto-mode workflow support (#241)

## [0.42.0] - 2026-03-15

### Added

- Add kramme:pr:product-review skill — deep product review of branch and local changes
- Add kramme:siw:product-review skill — product critique of SIW specs/plans before implementation
- Add kramme:browse skill — browser operator for live product inspection via MCP
- Add kramme:qa skill — structured QA testing with evidence capture and reports
- Add kramme:product:audit skill — whole-product review across flows and surfaces
- Add kramme:pr:finalize skill — final PR readiness orchestration with ready/not-ready verdict
- Expand kramme:product-reviewer agent with PR/spec modes, 6 new review dimensions, and threshold philosophy

### Changed

- Improve kramme:browse with explicit MCP detection probes and before/after state comparison pattern
- Improve kramme:qa with health score rubric, framework-specific hints, regression baseline mode
- Improve kramme:product:audit with previous-audit deduplication
- Enrich QA report template with metadata, health score breakdown, and category tracking
- Update kramme:workflow-artifacts:cleanup to include new review artifacts
- Update kramme:pr:resolve-review to recognize PRODUCT_REVIEW_OVERVIEW.md
- Update kramme:siw:continue with product-review entry point
- Add new artifact names to confirm-review-artifacts hook

## [0.41.0] - 2026-03-08

### Added

- Add kramme:docs:add-greenfield-policy skill (#233)

## [0.40.0] - 2026-03-05

### Changed

- Make README alert more welcoming (#231)

## [0.39.0] - 2026-03-05

### Added

- Improve `migrate-store-ngrx` skill with patterns from UFA `certificationStore` migration (#224)

### Changed

- Correct installation instructions for plugins (#220)
- Align supporting file dirs with Agent Skills spec (#229)
- Simplify argument names (#228)
- Add skills-best-practices inspiration (#226)
- Clarify personal workflow scope (#225)

### Fixed

- Align review scope with PR target branch (#227)

## [0.38.0] - 2026-03-04

### Added

- Support review-source and reply flags (#219)

### Changed

- Clarify skill policy and release docs (#221)
- Add Getting Started guide and fix skill count (#218)

### Fixed

- Preserve skill resources in conversion (#222)

[1.7.0]: https://github.com/trackbed/skills/compare/v1.6.1...v1.7.0
[1.6.1]: https://github.com/trackbed/skills/compare/v1.6.0...v1.6.1
[1.6.0]: https://github.com/trackbed/skills/compare/v1.5.0...v1.6.0
[1.5.0]: https://github.com/trackbed/skills/compare/v1.4.0...v1.5.0
[1.4.0]: https://github.com/trackbed/skills/compare/v1.3.0...v1.4.0
[1.3.0]: https://github.com/trackbed/skills/compare/v1.2.2...v1.3.0
[1.2.2]: https://github.com/trackbed/skills/compare/v1.2.1...v1.2.2
[1.2.1]: https://github.com/trackbed/skills/compare/v1.2.0...v1.2.1
[1.2.0]: https://github.com/trackbed/skills/compare/v1.1.1...v1.2.0
[1.1.1]: https://github.com/trackbed/skills/compare/v1.1.0...v1.1.1
[1.1.0]: https://github.com/trackbed/skills/compare/v1.0.1...v1.1.0
[1.0.1]: https://github.com/trackbed/skills/compare/v1.0.0...v1.0.1
[1.0.0]: https://github.com/trackbed/skills/compare/v0.91.0...v1.0.0
[0.91.0]: https://github.com/Abildtoft/kramme-cc-workflow/compare/v0.90.0...v0.91.0
[0.90.0]: https://github.com/Abildtoft/kramme-cc-workflow/compare/v0.89.0...v0.90.0
[0.89.0]: https://github.com/Abildtoft/kramme-cc-workflow/compare/v0.88.0...v0.89.0
[0.88.0]: https://github.com/Abildtoft/kramme-cc-workflow/compare/v0.87.0...v0.88.0
[0.87.0]: https://github.com/Abildtoft/kramme-cc-workflow/compare/v0.86.0...v0.87.0
[0.86.0]: https://github.com/Abildtoft/kramme-cc-workflow/compare/v0.85.0...v0.86.0
[0.85.0]: https://github.com/Abildtoft/kramme-cc-workflow/compare/v0.84.0...v0.85.0
[0.84.0]: https://github.com/Abildtoft/kramme-cc-workflow/compare/v0.83.0...v0.84.0
[0.83.0]: https://github.com/Abildtoft/kramme-cc-workflow/compare/v0.82.0...v0.83.0
[0.82.0]: https://github.com/Abildtoft/kramme-cc-workflow/compare/v0.80.0...v0.82.0
[0.80.0]: https://github.com/Abildtoft/kramme-cc-workflow/compare/v0.79.0...v0.80.0
[0.79.0]: https://github.com/Abildtoft/kramme-cc-workflow/compare/v0.78.0...v0.79.0
[0.78.0]: https://github.com/Abildtoft/kramme-cc-workflow/compare/v0.77.0...v0.78.0
[0.77.0]: https://github.com/Abildtoft/kramme-cc-workflow/compare/v0.76.0...v0.77.0
[0.76.0]: https://github.com/Abildtoft/kramme-cc-workflow/compare/v0.75.0...v0.76.0
[0.75.0]: https://github.com/Abildtoft/kramme-cc-workflow/compare/v0.74.0...v0.75.0
[0.74.0]: https://github.com/Abildtoft/kramme-cc-workflow/compare/v0.73.0...v0.74.0
[0.73.0]: https://github.com/Abildtoft/kramme-cc-workflow/compare/v0.72.0...v0.73.0
[0.72.0]: https://github.com/Abildtoft/kramme-cc-workflow/compare/v0.71.0...v0.72.0
[0.71.0]: https://github.com/Abildtoft/kramme-cc-workflow/compare/v0.70.0...v0.71.0
[0.70.0]: https://github.com/Abildtoft/kramme-cc-workflow/compare/v0.69.0...v0.70.0
[0.69.0]: https://github.com/Abildtoft/kramme-cc-workflow/compare/v0.68.0...v0.69.0
[0.68.0]: https://github.com/Abildtoft/kramme-cc-workflow/compare/v0.67.0...v0.68.0
[0.67.0]: https://github.com/Abildtoft/kramme-cc-workflow/compare/v0.66.0...v0.67.0
[0.66.0]: https://github.com/Abildtoft/kramme-cc-workflow/compare/v0.65.0...v0.66.0
[0.65.0]: https://github.com/Abildtoft/kramme-cc-workflow/compare/v0.64.0...v0.65.0
[0.64.0]: https://github.com/Abildtoft/kramme-cc-workflow/compare/v0.63.0...v0.64.0
[0.63.0]: https://github.com/Abildtoft/kramme-cc-workflow/compare/v0.62.0...v0.63.0
[0.62.0]: https://github.com/Abildtoft/kramme-cc-workflow/compare/v0.61.0...v0.62.0
[0.61.0]: https://github.com/Abildtoft/kramme-cc-workflow/compare/v0.60.0...v0.61.0
[0.60.0]: https://github.com/Abildtoft/kramme-cc-workflow/compare/v0.59.0...v0.60.0
[0.59.0]: https://github.com/Abildtoft/kramme-cc-workflow/compare/v0.58.0...v0.59.0
[0.58.0]: https://github.com/Abildtoft/kramme-cc-workflow/compare/v0.57.0...v0.58.0
[0.57.0]: https://github.com/Abildtoft/kramme-cc-workflow/compare/v0.56.0...v0.57.0
[0.56.0]: https://github.com/Abildtoft/kramme-cc-workflow/compare/v0.55.0...v0.56.0
[0.55.0]: https://github.com/Abildtoft/kramme-cc-workflow/compare/v0.54.0...v0.55.0
[0.54.0]: https://github.com/Abildtoft/kramme-cc-workflow/compare/v0.53.0...v0.54.0
[0.53.0]: https://github.com/Abildtoft/kramme-cc-workflow/compare/v0.52.0...v0.53.0
[0.52.0]: https://github.com/Abildtoft/kramme-cc-workflow/compare/v0.51.0...v0.52.0
[0.51.0]: https://github.com/Abildtoft/kramme-cc-workflow/compare/v0.50.0...v0.51.0
[0.50.0]: https://github.com/Abildtoft/kramme-cc-workflow/compare/v0.49.0...v0.50.0
[0.49.0]: https://github.com/Abildtoft/kramme-cc-workflow/compare/v0.48.0...v0.49.0
[0.48.0]: https://github.com/Abildtoft/kramme-cc-workflow/compare/v0.47.0...v0.48.0
[0.47.0]: https://github.com/Abildtoft/kramme-cc-workflow/compare/v0.46.0...v0.47.0
[0.46.0]: https://github.com/Abildtoft/kramme-cc-workflow/compare/v0.45.0...v0.46.0
[0.45.0]: https://github.com/Abildtoft/kramme-cc-workflow/compare/v0.44.0...v0.45.0
[0.44.0]: https://github.com/Abildtoft/kramme-cc-workflow/compare/v0.43.0...v0.44.0
[0.43.0]: https://github.com/Abildtoft/kramme-cc-workflow/compare/v0.42.0...v0.43.0
[0.42.0]: https://github.com/Abildtoft/kramme-cc-workflow/compare/v0.41.0...v0.42.0
[0.41.0]: https://github.com/Abildtoft/kramme-cc-workflow/compare/v0.40.0...v0.41.0
[0.40.0]: https://github.com/Abildtoft/kramme-cc-workflow/compare/v0.39.0...v0.40.0
[0.39.0]: https://github.com/Abildtoft/kramme-cc-workflow/compare/v0.38.0...v0.39.0
[0.38.0]: https://github.com/Abildtoft/kramme-cc-workflow/compare/v0.37.0...v0.38.0
