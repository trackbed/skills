# code:api-design

Settle the interface for an endpoint, public module, or SDK before writing its implementation. This experimental skill follows your project's conventions. For input validation rules, see `trackbed:code:harden-security`.

**What this changes:** Records the interface as a type, OpenAPI stub, or similar contract in the form your project uses. No separate report.

## Options

| Option | Effect |
| --- | --- |
| `--design-twice` | Draft at least three different shapes for the same problem, compare them, and recommend one before the design rules are applied. Saying "design it twice" or "show me alternatives" does the same. |

## Examples

```text
# Settle the interface you are working on before writing the handler
/trackbed:code:api-design

# Compare several different shapes before settling on one
/trackbed:code:api-design --design-twice
```

## What you get

- A `SIMPLICITY CHECK` line that names the smallest interface that meets the requirement, then the interface written down in the form your project reads, such as a type, an OpenAPI stub, or a comment block.
- The design covers input and output types, one error shape with its HTTP status mapping, naming, pagination for list endpoints, and, for each operation that changes state, whether repeating the call is safe.
- `NOTICED BUT NOT TOUCHING` notes for adjacent endpoints with an inconsistent shape. They are left as they are.
- With `--design-twice`: a note on how the designs were drafted, the problem framing, each design in full, a comparison, one recommendation (a design, a hybrid, or a redesign), and a walk through the hardest realistic scenario with every assumption marked `confirmed` or `assumed`.
