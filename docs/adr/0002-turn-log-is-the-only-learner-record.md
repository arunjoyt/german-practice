# The turn log is the only record of a learner

`create_agent` runs on LangGraph, but the app uses no checkpointer and no store. Each AI call gets its context from the turn log in Postgres, so no call keeps state between turns. A checkpointer would keep a second copy of the learner's data, and the account deletion (SPEC §9) would have to delete that copy too. See `DESIGN-M1.md` §2.

## Consequences

The LangSmith traces are also a copy of learner data outside the database. Each trace has `thread_id` in its metadata, so that the account deletion can find and delete the traces of a learner (issue #22).
