# Shipped status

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
Verification: initial tree {verified-tree} passed; final tree {final-tree} {unchanged|passed CI on final head|passed fresh verification}
CI: {green|none configured}; review feedback addressed; final tree {final-tree}
CI coverage: {complete mapped CI evidence | local full sweep | incomplete}
Base drift: {fix-ci's Base drift value: in sync | kept — {N} commits behind origin/{base}; {reason} | rebased onto origin/{base} — {--rebase | user's answer}}
Pull Request: {url}
History: narrative rewrite completed before PR creation; {no rebase after publication | one guarded rebase after publication}; CI fix commits retained separately; final remote head matches the clean local tree
```
