---
status: accepted
date: 2026-12-03
---

# Prompts are in git only, with no prompt hub

## Context

A prompt and the code that it needs (schemas, tool names) must change together. `DESIGN-M1.md` §18.1 planned a copy of the prompts in the LangSmith prompt hub for M2.

## Decision

The files in `prompts/` are the only source of the prompts. The app reads them from disk at start and never reads prompts from LangSmith. Each prompt file has a version line, and each trace and each `ai_calls` row records it.

## Consequences

A prompt change and the code that it needs are in the same commit and the same review. To change a prompt in the Playground, open a trace of the call in the Playground. This does not need the hub.

## Alternatives considered

- **The LangSmith prompt hub as the source:** a prompt can then change with no review and no code change.
- **A copy in the hub, with git as the source:** the copy can become different from git.
