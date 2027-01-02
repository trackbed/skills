# Review-ready status

```text
Linear issue: {issue-id}
Issue title: {issue-title}
Linear transition: {transition-outcome}
Conductor workspace: {conductor-rename-outcome}
Implementation: complete
Owner review: {none | accepted — source | pending — merge waits for {owner or role}}
Gut check: {count} items — removed {count}, routed {count}, rejected {count}, blocked {count}
Review profile: {light|balanced|full} ({floor and reasons from the handoff})
Quality gates: complete ({standard|strict}; {active gates})
Skipped gates: {gate + evidence-based reason | none}
Remediation: {cycles used}/{cycle budget}; extra cycle={ran|not run}; stop={converged|diminishing returns}
Findings: 0 blocking unresolved; fixed={count}, rejected={count}, deferred optional={count}, blocked=0
Independent review: {line from references/cross-provider-review.md | not requested}
Verification: passed
Pull Request: not created (--ship was not supplied)
Next: $trackbed:workflow:cleanup-artifacts --auto
Then: $trackbed:pr:create --linear-issue {issue-id} --require-generated-description
Then: $trackbed:pr:fix-ci --no-consolidate
```
