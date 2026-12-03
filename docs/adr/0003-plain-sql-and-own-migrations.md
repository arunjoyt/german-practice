---
status: accepted
date: 2026-12-01
---

# Plain SQL with our own migration runner

## Context

The schema is small: three tables in M1. The turn log queries (mistake topics, topic list, safe questions) need specific indexes and are easier to tune when the SQL is visible.

## Decision

The app uses `psycopg` 3 and plain SQL, with no ORM. The SQL is in `db.py`. The migrations are plain SQL files in `migrations/`, applied in order at start. A `schema_migrations` table records the files that are applied. See `DESIGN-M1.md` §2 and §5.

## Consequences

The migration runner has no "down" migrations. To undo a migration, write a new migration.

## Alternatives considered

- **SQLAlchemy with Alembic:** more code and concepts than a three-table schema needs. The SQL of the turn log is less easy to read.
- **SQLAlchemy Core with plain migrations:** gives query composition that the app does not need.
