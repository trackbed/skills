# Requirements and Decision Ledgers

A rebuild question goes wrong when what the product must do and how it happens to do it are mixed. Implementation details get carried into the new design as if someone had asked for them, and real obligations get dropped because they were written down only in code. The two ledgers keep them apart.

## Requirements Ledger

A requirement is something a person or system outside the product depends on. Collect them from evidence, strongest first:

1. **Contracts with the outside.** Public API routes and schemas, command-line commands and flags, file formats, webhooks and events, published SDKs, documented behavior in the README, docs, and help text, plan and pricing gates, and stated service levels.
2. **Visible behavior.** Screens and routes, flows covered by end-to-end tests, emails and notifications, imports and exports.
3. **Obligations.** Compliance, security, and privacy commitments such as audit logging, retention, and data residency; supported platforms, browsers, and versions; accessibility commitments; uptime.
4. **Data people own.** Stored entities that must survive any redesign, with volume where the repository shows it.
5. **Integrations.** Third-party systems the product must keep talking to.
6. **Stated floors.** Performance budgets, load tests, and rate limits that the repository records.

### The technology test

Restate each candidate requirement without naming a technology. If nothing is left, it was an implementation decision and belongs in the other ledger. If something is left, that is the requirement.

- "Uses Redis for sessions" leaves nothing. It is a decision.
- "Sessions survive a deploy" is the requirement behind it.

Keep a technology in a requirement only when the technology is the contract, such as a wire protocol or file format that outside systems speak.

### Row format

| Field       | Content                                                    |
| ----------- | ---------------------------------------------------------- |
| ID          | `REQ-NNN`, numbered in the order of the list above         |
| Requirement | One sentence in the outside party's terms                  |
| Evidence    | `path:line`, document name, or test name                   |
| Status      | `evidenced`, `inferred`, `incidental`, or `unverified use` |

- **`evidenced`**: a contract, document, or test states it.
- **`inferred`**: the code implies it and nothing states it. Say what it was inferred from.
- **`incidental`**: behavior that exists only as a side effect of the implementation and that outsiders may have come to rely on, such as result ordering, identifier formats, error message text, or timing. List each one found and decide `treat as a requirement` or `free to change`, with the reason. When the repository cannot tell, carry it as an open question in the report.
- **`unverified use`**: a feature with no sign that anyone uses it: no tests, no documentation, no recent change, no visible analytics. It is a candidate to drop, but dropping a product feature needs usage data that the repository rarely holds. Write the question and the data that would settle it. Do not give the feature a `remove` verdict on absence of evidence alone.

## Decision Ledger

An implementation decision is a choice that could have been made differently while meeting the same requirements.

### Layers

Walk every layer and record each decision found there, or `not present`, so that an empty layer is visible instead of skipped. Split a layer into several decisions when its parts could be changed independently: a custom authentication layer is separate decisions for sessions, credential storage, and permissions. When a layer is `not present` and a requirement or obligation depends on it, record the absence as a decision, such as "no request tracing", so that it is researched and judged like any other.

1. **Language and runtime**, with the versions in use.
2. **Application frameworks.**
3. **Architecture shape**: one deployable or several, module boundaries, synchronous or event-driven, the tenancy model.
4. **Data**: stores, the data model, the migration approach, caching, search, queues.
5. **API and integration style**: the protocol, versioning, events.
6. **Client**: rendering model, state management, design system, mobile approach.
7. **Identity and access**: authentication, the authorization model, sessions, secret handling.
8. **Infrastructure and delivery**: hosting model, packaging, infrastructure definitions, CI and release flow, environments.
9. **Build and developer tooling**: package manager, bundler, workspace tooling, code generation, lint, format, and type checks.
10. **Testing**: levels, tools, test data.
11. **Operations**: logging, metrics, tracing, error tracking, feature flags, background jobs and schedulers.
12. **Custom-built subsystems**: anything the team wrote that a platform, a standard library, a managed service, or a maintained library may provide today. Common cases are authentication, queues, data-access layers, form and validation layers, design systems, sync engines, workflow engines, search, and internationalization.
13. **Heavily used dependencies**: each third-party dependency that a large share of the code touches.
14. **AI and automation**: features built by hand that current models or tools now provide, and model-backed features whose design assumed older model limits.

### Row format

| Field | Content |
| --- | --- |
| ID | `DEC-NNN` |
| Decision | What was chosen, with its version |
| Layer | One of the layers above |
| Serves | The `REQ` IDs it exists for, `the team`, or `none found` |
| Governs | Modules, files, or lines that depend on it |
| Weight | `load-bearing` or `local` |
| Origin | When and why it was chosen |
| Constraints | Each constraint behind it, marked `still holds`, `no longer holds`, or `unknown` |

Decisions in the build, tooling, testing, delivery, and operations layers usually serve the team or an obligation rather than a product feature; write `the team` or the obligation's `REQ` ID for them. A decision that still serves `none found` is a strong lead for `remove`. Confirm it by searching for callers, configuration, and contracts before treating it as one.

### Weight

A decision is `load-bearing` when reversing it means touching most modules, migrating stored data, or changing a contract with the outside. Everything else is `local`.

### Origin

Look for why the decision was made, in this order:

1. Decision records and architecture documents.
2. The commit that introduced it and the text of its Pull Request. `git log --diff-filter=A -- <path>` finds when a file arrived, and `git log -S '<identifier>'` finds when a name first appeared.
3. Comments and documentation near the code.

Record when it was introduced, the stated reason, and the constraints of the time: the team's size and skills, the scale, what the platform supported, a deadline, or something that did not exist yet. Write `origin unknown` when nothing is found. Never supply a plausible reason.

Then mark each constraint `still holds`, `no longer holds`, or `unknown`. A constraint that no longer holds is where a from-scratch design may fairly differ. A constraint that still holds argues for the incumbent, however dated the choice looks.

### Leads from earlier reports

When the working tree holds earlier audit or review reports, such as a weakness, dependency, or security audit, read them as leads and note their dates. Their findings are not verdicts here and need the same evidence as anything else.
