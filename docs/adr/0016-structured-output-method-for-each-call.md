---
status: accepted
date: 2026-12-23
---

# Use json_schema for the question call and function_calling for the check call

## Context

ADR 0004 sets `function_calling` for all calls. This method forces a tool call. The question call now uses Claude Sonnet 5.5, which does not support a forced tool call. The model can then answer with no tool call, and the question fails.

## Decision

Each call still sets its method explicitly. The question call uses `json_schema`. The check call keeps `function_calling`.

## Consequences

The provider makes the question follow the schema. A model for the question call must support `json_schema`. A change of the check model to one with no forced tool call needs a change of its method.

## Alternatives considered

- **`function_calling` for all calls:** it depends on a tool call that Sonnet 5.5 can leave out.
- **`json_schema` for all calls:** the check call works now, and this change does not need it.
