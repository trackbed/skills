# Inline-offer pattern

Skills that resolve decisions during their own workflow can read this reference when evaluating an ADR offer. Use the eligibility test and handoff rule with the offer format selected by the calling workflow.

## When to offer

The decision must meet **all three** criteria. If any one is missing, no offer:

- **Hard to reverse** — undoing it later would be costly or destructive.
- **Surprising without context** — a future maintainer would reasonably ask "why this?" and not be able to infer the answer from the code alone.
- **Result of a real tradeoff** — a credible alternative was rejected for a stated reason.

For either discovery interview profile, a real tradeoff driving the decision satisfies the third criterion. A default choice alone does not count as a tradeoff.

## Three-option offer

If the calling workflow uses the three-option offer, use this `AskUserQuestion` payload. Fill each evidence placeholder with a concrete one-line reason so the user can check how you applied the criteria.

```yaml
AskUserQuestion
header: "ADR offer"
question: |
  This decision looks ADR-worthy:
  - Hard to reverse: {hard_to_reverse_evidence}
  - Surprising without context: {surprising_without_context_evidence}
  - Result of a real tradeoff: {real_tradeoff_evidence}

  Record as an ADR?
options:
  - label: "Author ADR"
    description: "Invoke /trackbed:docs:adr now"
  - label: "Skip"
    description: "Don't author, and don't ask again about this decision"
  - label: "Defer"
    description: "Don't author now; allow re-offer if the decision recurs"
multiSelect: false
```

## Handoff rule

When the user accepts the offer, invoke `trackbed:docs:adr` with a decision title and short context summary as its arguments. If the skill emits an `ADR WRITTEN` callout, repeat it unchanged at the top of your final message.

## De-duplication

For the three-option offer, track decisions already offered in the current session by title or stable identifier. Offer each decision once unless the user picks `Defer` and the same decision resurfaces in a later workflow step. `Skip` suppresses re-offers for the rest of the session.
