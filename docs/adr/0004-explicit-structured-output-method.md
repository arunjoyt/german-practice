---
status: superseded by 0016
date: 2026-12-01
review: after the first M2a provider comparison (`DESIGN-M2a.md` §16, item 1). Result (2026-12-08): SPEC v1.21 removed the comparison, so there is no result. Review when a second provider is added (issue #45).
---

# Set the structured output method on each call

## Context

If a call gives only the schema type, LangChain selects the structured output method itself. The default is different for each provider, so the same call does not behave the same way on two providers.

## Decision

Each call sets the method explicitly. The check and why calls use `method="function_calling"`, and the question agent uses `ToolStrategy`. See `DESIGN-M1.md` §3.1 rule 4 and §3.2 rule 6.

## Consequences

The calls behave the same way on all providers. The app does not get the possible reliability gain of `ProviderStrategy`.

## Alternatives considered

- **The LangChain default:** different behavior on each provider.
- **`ProviderStrategy`:** can be more reliable, but not all providers support it. M2a compares it with `ToolStrategy` on two providers. Write the result here.
