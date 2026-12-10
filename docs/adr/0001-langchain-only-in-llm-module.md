---
status: superseded by 0011
date: 2026-12-01
---

# All LangChain code is in `llm.py`

## Context

The app uses LangChain to change the model provider and to run the tool loop of the question call. LangChain changes often, and its features do not behave the same way on each provider.

## Decision

All LangChain code is in `src/german_practice/llm.py`. The other modules call only the functions of `llm.py` and get our own Pydantic schemas back. The app uses only the small set of LangChain features in `DESIGN-M1.md` §3.

## Consequences

If we remove LangChain or change to a different framework, only `llm.py` changes. A new LangChain feature needs a change to the feature list in `DESIGN-M1.md` §3 first.

## Alternatives considered

- **The provider SDKs directly:** each provider then needs its own code for tool calls and structured output. The provider switch (SPEC §13, M2a) becomes more work.
- **LangChain in all modules:** each module then depends on LangChain types, and a framework change touches all of the app.
