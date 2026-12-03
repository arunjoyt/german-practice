---
status: accepted
date: 2026-12-01
---

# The turn log is the only record of a learner

## Context

`create_agent` runs on LangGraph. LangGraph can keep the state of a conversation in a checkpointer or a store. The account deletion (SPEC §9) must delete all data of a learner.

## Decision

The app uses no checkpointer and no store. Each AI call gets its context from the turn log in Postgres, so no call keeps state between turns. See `DESIGN-M1.md` §2.

## Consequences

The account deletion deletes the rows of one learner, and no other copy exists in the app.

The LangSmith traces are also a copy of learner data outside the database. Each trace has `thread_id` in its metadata, so that the account deletion can find and delete the traces of a learner (issue #22).

## Alternatives considered

- **A LangGraph checkpointer:** it keeps a second copy of the learner's data. The account deletion must then delete that copy too.
- **A topic table or a score table next to the turn log:** this is also a second copy, and it can become different from the turn log. The topic list is a query on the turn log (`DESIGN-M1.md` §5).
