# Plain SQL with our own migration runner

The app uses `psycopg` 3 and plain SQL, with no ORM. The SQL is in `db.py`. The migrations are plain SQL files in `migrations/`, applied in order at start. A `schema_migrations` table records the files that are applied. The schema is small, and the SQL of the turn log is easier to read and to tune as plain SQL. See `DESIGN-M1.md` §2 and §5.

## Consequences

The migration runner has no "down" migrations. To undo a migration, write a new migration.
