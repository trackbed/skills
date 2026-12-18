# Skill Naming Conventions

## Name Format

```
{domain}:{action}
```

This is the frontmatter `name` and the skill directory name. Both hosts add the plugin name when loading the skill. Invoke it as `/trackbed:{domain}:{action}` in Claude Code or `$trackbed:{domain}:{action}` in Codex. Never write the `trackbed:` prefix into the frontmatter name.

- **domain** — category grouping related skills
- **action** — what the skill does, following word-order patterns below

For a shipped Trackbed skill, use exactly these two segments unless an accepted ADR grants an exception for that name. Use flags such as `--team` for execution modes. When scaffolding for another plugin, a qualifier may identify a distinct concept if that plugin's naming policy allows it.

## Existing Domain Namespaces

| Domain | Purpose | Examples |
| --- | --- | --- |
| `code` | Code quality, refactoring | `code:refactor-pass`, `code:agent-readiness` |
| `pr` | Pull request workflows | `pr:fix-ci`, `pr:create`, `pr:code-review` |
| `siw` | Structured Implementation Workflow | `siw:init`, `siw:spec-audit`, `siw:generate-phases` |
| `git` | Git operations | `git:commit-message` |
| `visual` | Visual output, diagrams | `visual:explain` |
| `docs` | Documentation | `docs:adr`, `docs:review` |
| `text` | Text processing | `text:clarify` |
| `discovery` | Requirements gathering | `discovery:interview` |
| `hooks` | Plugin hook management | `hooks:toggle` |
| `verify` | Verification, testing | `verify:run` |
| `workflow` | Workflow procedures and artifact management | `workflow:suggest-next`, `workflow:cleanup-artifacts` |
| `session` | Session lifecycle | `session:search` |
| `skill` | Plugin skill tooling | `skill:create` |

## Word-Order Patterns

### 1. Verb-first (default for actions)

Use when the skill performs a single action.

- `refactor-pass`, `fix-ci`, `generate-phases`, `resolve-review`

### 2. Object-first (shared prefix)

Use only when 2+ skills share a prefix object.

- `issue-define`, `issue-implement` (both operate on issues)
- `code-review --team` rather than a separate team-named skill when the difference is only execution mode

### 3. Noun compound (names a thing)

Use when the skill name describes what it is, not what it does.

- `commit-message`, `spec-audit`, `code-review`

## Validation Rules

1. Name must be 1-55 characters, so the invoked `trackbed:` name stays within 64
2. Segment-based validation: each segment (split by `:`) uses lowercase letters, numbers, and hyphens only
3. No consecutive hyphens (`--`) in any segment
4. Name must match the parent directory name exactly
5. Domain should be an existing namespace unless a new category is clearly needed
6. When creating a new domain, confirm it doesn't overlap with existing ones
