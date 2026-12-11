---
status: proposed
date: 2026-12-11
---

# The sign-in session is a signed cookie

## Context

M4 adds Google sign-in. After sign-in, each request must name its learner. The app runs on the developer's computer only, and M4 has one person who signs in.

## Decision

After sign-in, the app puts the learner ID in a cookie that the server signs with a secret key. The server keeps no session record. A cookie whose learner does not exist counts as a visitor. See `DESIGN-M4.md` §2.

## Consequences

There is no session table and no cleanup of old sessions. The server cannot end one session before the cookie expires. Before real learners use the app, check if this is enough.

## Alternatives considered

- **A session table on the server:** the server can end a session, but it adds a table and a cleanup that M4 does not need.
