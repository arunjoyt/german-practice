# Architecture decision records

An ADR records one decision that is hard to reverse, surprising, and the result of a real trade-off. Each ADR is one short file, numbered in order.

## Status values

| Status | Meaning |
|---|---|
| `proposed` | In review in a pull request. |
| `accepted` | In use. |
| `superseded by NNNN` | A later ADR replaces it. Keep the file and do not change its text. |
| `deprecated` | No longer in use, with no replacement. |

An `accepted` ADR can have a `review` line that tells when to look at the decision again.

## Template

```markdown
---
status: proposed
date: YYYY-MM-DD
---

# <The decision, as a statement>

## Context

<The problem and the facts that make the decision necessary.>

## Decision

<What we do.>

## Consequences

<What becomes easier, what becomes harder, and what we must do now.>

## Alternatives considered

- **<Option>:** <why we do not use it.>
```

## Rules

1. Do not change the decision of an `accepted` ADR. To change it, write a new ADR and set the old status to `superseded by NNNN`.
2. You can fix typos and links, and add a result to a `review` line.
3. `date` is the date of the decision, not the date of the file.
