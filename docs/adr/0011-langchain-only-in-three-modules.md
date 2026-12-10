---
status: proposed
date: 2026-12-10
---

# LangChain code is only in `llm.py`, `tools.py`, and `usage.py`

## Context

ADR 0001 says that all LangChain code is in `llm.py`. The code does not follow this rule. `DESIGN-M1.md` §3 puts two LangChain features in other modules:

- `tools.py` defines the tutor tools with `@tool` and `ToolRuntime` (`DESIGN-M1.md` §6). The docstrings of the tools are the tool descriptions that the model sees.
- `usage.py` defines the usage recorder as a `BaseCallbackHandler` (`DESIGN-M1.md` §3.4).

The design review in issue #69 (item 5) found this difference.

## Decision

LangChain code is only in `src/german_practice/llm.py`, `tools.py`, and `usage.py`. The other modules of the app do not import LangChain. They call the functions of `llm.py` and get our own Pydantic schemas back.

The evals and the tests are not part of the app. They can import LangChain.

## Consequences

If we remove LangChain or change to a different framework, three modules change. The core modules (`practice.py`, `tutor.py`, `db.py`, `app.py`, and the others) do not change.

No test checks the rule. A reviewer checks the imports of a new module.

## Alternatives considered

- **Move the LangChain code of `tools.py` and `usage.py` into `llm.py`, as ADR 0001 says:** the tool schemas and descriptions that the model sees must not change, and `llm.py` becomes larger. The three modules together are a small boundary, so the move gives little.
- **Put the three modules in an `llm/` subpackage:** the folder then shows the boundary, but many imports change.
