---
status: proposed
date: 2026-12-13
---

# The app runs as one container and Postgres on any host

## Context

M4b puts the app on a server. Anybody can take this repository and run the app. Each operator has different hosts, costs, and rules for data.

## Decision

The repository gives one container image and a list of what a host must give: a way to run the container, PostgreSQL, HTTPS, a safe place for secrets, and backups. The repository names no host and holds no file for one provider. See `DESIGN-M4b.md` §2.1.

## Consequences

An operator can choose any host that gives the list. The repository has no tested deploy for a host, so each operator writes and tests their own. The repository gives only an example for one server.

## Alternatives considered

- **One named host, with its files in the repository:** an easier first deploy, but it ties all operators to one provider.
- **No container, an install on the server:** fewer parts, but each host needs its own install steps.
