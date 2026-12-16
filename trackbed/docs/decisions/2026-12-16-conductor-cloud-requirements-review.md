# Verify documented requirements in Conductor Cloud

- Status: PROPOSED
- Date: 2026-12-16
- Deciders: Mikkel Abildtoft (requested the Cloud policy)

## Context

The [merged reviewer decision](2026-09-19-merge-review-agents.md) assigns the security aspect to one reviewer. In a Conductor Cloud session the host prohibited vulnerability discovery. The reviewer could not run, so the [completion check](2026-09-08-review-execution-evidence.md) blocked shipping even though implementation tests passed. The workspace owner chose to accept a narrower check in Cloud.

## Decision

When the security aspect applies and `CONDUCTOR_IS_LOCAL=0`, require one read-only requirements reviewer. It compares documented behavior with the implementation and test evidence. Accept its result in full and disclose the scope in the report. Keep the existing reviewer everywhere else.

## Consequences

Cloud workflows can ship without a security assessment. The ledger records the selected reviewer and rejects reuse across different reviewer selections. The environment signal and execution evidence remain self-attested.

## Alternative considered

Keeping the original requirement on every host would preserve uniform coverage but leave those Cloud sessions unable to finish. Skipping the job would provide no evidence about the requirements.
