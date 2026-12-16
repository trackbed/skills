# code:harden-security

Apply secure defaults while writing code that handles untrusted input, authentication, dependencies, personal data, or integrations. To review existing code, use `trackbed:code:audit-security`.

**What this changes:** Changes code within your task, asks before risky changes, and flags unrelated problems without fixing them. No separate report.

## Examples

```text
# Apply the security rules to the work already under way in this conversation
/trackbed:code:harden-security

# Start a task with the rules applied from the first line of code
/trackbed:code:harden-security add an endpoint that accepts profile picture uploads
```

## What you get

- The code for your task, written with the rules applied: input validated once where it enters the system, parameterized queries, hashed passwords, explicit cookie attributes, rate limits on authentication endpoints, and no secrets or personal data in logs or in the repository.
- A `SIMPLICITY CHECK` line for each piece of work, naming the smallest safeguard that covers the threat.
- An `ASK FIRST` line with a plan, and a pause for your answer, before changes such as a new authentication flow, a CORS or CSP change, a session cookie change, a file upload endpoint, a rate-limit change, or a new third-party integration.
- An `UNVERIFIED` line for each safety assumption it could not confirm, and a `NOTICED BUT NOT TOUCHING` line for insecure code nearby that it left alone.
- For a dependency change, package install scripts stay blocked by default, and the manifest and lockfile diff is reviewed and the dependencies scanned before the change is accepted.

The authoring checklist applies on every host. In [Conductor Cloud](../review.md#conductor-cloud-coverage), a completed check of documented requirements and test evidence satisfies the downstream review step without a security assessment. Elsewhere the downstream reviewer is `trackbed:security-reviewer`.
