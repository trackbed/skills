# Catch a known defect earlier

Work within the calling workflow's approved scope, file ownership and verification rules. Use its existing repair and reporting steps. This procedure grants no additional permissions.

## Choose a check

State the rule the defect broke, the inputs that expose it and one nearby valid case. Find the earliest stage that can reliably distinguish the two. Prefer a check that covers future instances of the same mistake when the rule holds across them.

- If an existing check would catch it, inspect whether the normal command skips the affected path, swallows the failure or only runs later. Reuse it and close the gap within scope. Avoid a duplicate.
- For a design error, an existing executable model may expose an invalid transition before implementation. For a structural mistake, try a required type, schema or lint rule. For runtime behavior, use the smallest test that exercises the real failure mechanism. Keep an integration test when a mock would hide the defect. Make the diagnostic identify the offending case and expected behavior.
- For example, if review found a missing permission policy, a route registry test can reject any new protected route without a policy while accepting explicitly public routes. If the problem was that middleware ignored the policy, exercise an unauthorized request through the router instead.

## Prove the check

1. **Already fixed?** Use an isolated copy or fixture with only the fix removed and the new check intact. Never reset, stash or overwrite the user's working tree for a replay. If safe replay is impossible, skip the red run and report the missing evidence.
2. **Red.** Before the fix, run the check through the earlier verification command. Confirm a failing exit and a diagnostic tied to the defect. An unrelated error, broken fixture or missing dependency proves nothing. If it passes, inspect discovery and the assertion before proceeding.
3. **Green.** Apply or retain the minimal fix. Run the same command with the same check and confirm it now passes. Exercise the valid case to rule out blanket rejection. Confirm the normal entry point actually selects the check and propagates its failure.
4. Record the command, failure excerpt and passing result. If the runner skips the case, either run is missing, the check passes on broken code, or only prose describes the rule, mark prevention unverified. Never weaken a check to obtain a pass.
